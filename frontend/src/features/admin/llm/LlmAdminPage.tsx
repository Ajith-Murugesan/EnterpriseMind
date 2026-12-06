import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'

import {
  activatePromptVersion,
  createPromptVersion,
  getModelConfiguration,
  getPromptVersions,
  updateModelConfiguration,
  type ModelConfigurationInput,
  type PromptVersion,
} from './llm-service'

const emptyConfiguration: ModelConfigurationInput = {
  provider: 'fake',
  default_model: 'fake-enterprise-model',
  allowed_models: ['fake-enterprise-model'],
  temperature: 0.1,
  max_tokens: 2048,
  timeout_seconds: 30,
  max_retries: 2,
}

export function LlmAdminPage() {
  const queryClient = useQueryClient()
  const configurationQuery = useQuery({
    queryKey: ['llm', 'configuration'],
    queryFn: getModelConfiguration,
  })
  const promptsQuery = useQuery({
    queryKey: ['llm', 'prompts'],
    queryFn: getPromptVersions,
  })
  const [configuration, setConfiguration] =
    useState<ModelConfigurationInput>(emptyConfiguration)
  const [allowedModels, setAllowedModels] = useState('fake-enterprise-model')
  const [loadedConfigurationId, setLoadedConfigurationId] = useState<string | null>(null)
  const [promptName, setPromptName] = useState('')
  const [template, setTemplate] = useState('')
  const [variables, setVariables] = useState('')

  if (
    configurationQuery.data &&
    loadedConfigurationId !== configurationQuery.data.id
  ) {
      const { id, is_active, created_at, updated_at, ...editable } = configurationQuery.data
      void id
      void is_active
      void created_at
      void updated_at
      setConfiguration(editable)
      setAllowedModels(editable.allowed_models.join(', '))
    setLoadedConfigurationId(configurationQuery.data.id)
  }

  const saveConfiguration = useMutation({
    mutationFn: updateModelConfiguration,
    onSuccess: (data) => {
      queryClient.setQueryData(['llm', 'configuration'], data)
    },
  })
  const addPrompt = useMutation({
    mutationFn: () =>
      createPromptVersion(promptName.trim(), {
        template,
        required_variables: variables
          .split(',')
          .map((item) => item.trim())
          .filter(Boolean),
        environment: 'development',
        activate: true,
      }),
    onSuccess: async () => {
      setPromptName('')
      setTemplate('')
      setVariables('')
      await queryClient.invalidateQueries({ queryKey: ['llm', 'prompts'] })
    },
  })
  const activatePrompt = useMutation({
    mutationFn: activatePromptVersion,
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['llm', 'prompts'] })
    },
  })

  const submitConfiguration = (event: FormEvent) => {
    event.preventDefault()
    const models = allowedModels
      .split(',')
      .map((item) => item.trim())
      .filter(Boolean)
    saveConfiguration.mutate({ ...configuration, allowed_models: models })
  }

  const groupedPrompts = (promptsQuery.data ?? []).reduce(
    (groups, prompt) => {
      const key = `${prompt.name}:${prompt.environment}`
      groups.set(key, [...(groups.get(key) ?? []), prompt])
      return groups
    },
    new Map<string, PromptVersion[]>(),
  )

  return (
    <div className="page">
      <header className="page-header">
        <div>
          <div className="page-kicker">AI platform control plane</div>
          <h1>Models & prompts</h1>
          <p>Control approved models, generation limits, and immutable prompt versions.</p>
        </div>
      </header>

      <section className="admin-grid">
        <form className="settings-card" onSubmit={submitConfiguration}>
          <header>
            <div>
              <h2>Model configuration</h2>
              <p>Changes create a new active configuration and preserve prior settings.</p>
            </div>
            <span className="status-pill">Active</span>
          </header>
          <div className="settings-form-grid">
            <label>
              Provider
              <select
                value={configuration.provider}
                onChange={(event) =>
                  setConfiguration({
                    ...configuration,
                    provider: event.target.value as 'fake' | 'groq',
                  })
                }
              >
                <option value="fake">Deterministic fake</option>
                <option value="groq">Groq</option>
              </select>
            </label>
            <label>
              Default model
              <input
                value={configuration.default_model}
                onChange={(event) =>
                  setConfiguration({ ...configuration, default_model: event.target.value })
                }
              />
            </label>
            <label className="wide-field">
              Allowed models
              <input
                value={allowedModels}
                onChange={(event) => setAllowedModels(event.target.value)}
                placeholder="model-a, model-b"
              />
            </label>
            <label>
              Temperature
              <input
                type="number"
                min="0"
                max="2"
                step="0.1"
                value={configuration.temperature}
                onChange={(event) =>
                  setConfiguration({
                    ...configuration,
                    temperature: Number(event.target.value),
                  })
                }
              />
            </label>
            <label>
              Maximum tokens
              <input
                type="number"
                min="1"
                value={configuration.max_tokens}
                onChange={(event) =>
                  setConfiguration({
                    ...configuration,
                    max_tokens: Number(event.target.value),
                  })
                }
              />
            </label>
            <label>
              Timeout seconds
              <input
                type="number"
                min="1"
                value={configuration.timeout_seconds}
                onChange={(event) =>
                  setConfiguration({
                    ...configuration,
                    timeout_seconds: Number(event.target.value),
                  })
                }
              />
            </label>
            <label>
              Retry limit
              <input
                type="number"
                min="0"
                max="5"
                value={configuration.max_retries}
                onChange={(event) =>
                  setConfiguration({
                    ...configuration,
                    max_retries: Number(event.target.value),
                  })
                }
              />
            </label>
          </div>
          {saveConfiguration.isError ? (
            <div className="form-error">The model configuration could not be saved.</div>
          ) : null}
          <button className="primary-button" type="submit" disabled={saveConfiguration.isPending}>
            {saveConfiguration.isPending ? 'Saving…' : 'Save configuration'}
          </button>
        </form>

        <form
          className="settings-card"
          onSubmit={(event) => {
            event.preventDefault()
            addPrompt.mutate()
          }}
        >
          <header>
            <div>
              <h2>New prompt version</h2>
              <p>Placeholders must match the declared comma-separated variables.</p>
            </div>
          </header>
          <div className="settings-form-grid">
            <label>
              Prompt name
              <input
                required
                value={promptName}
                onChange={(event) => setPromptName(event.target.value)}
                placeholder="chat"
              />
            </label>
            <label>
              Required variables
              <input
                value={variables}
                onChange={(event) => setVariables(event.target.value)}
                placeholder="user_input, context"
              />
            </label>
            <label className="wide-field">
              Template
              <textarea
                required
                rows={7}
                value={template}
                onChange={(event) => setTemplate(event.target.value)}
                placeholder="Respond to: {user_input}"
              />
            </label>
          </div>
          {addPrompt.isError ? (
            <div className="form-error">
              The prompt was rejected. Check its placeholders and variables.
            </div>
          ) : null}
          <button className="primary-button" type="submit" disabled={addPrompt.isPending}>
            {addPrompt.isPending ? 'Creating…' : 'Create and activate version'}
          </button>
        </form>
      </section>

      <div className="section-heading">
        <h2>Prompt registry</h2>
        <span>{promptsQuery.data?.length ?? 0} immutable versions</span>
      </div>
      <section className="prompt-grid">
        {[...groupedPrompts.entries()].map(([key, prompts]) => (
          <article className="prompt-card" key={key}>
            <header>
              <div>
                <strong>{prompts[0].name}</strong>
                <small>{prompts[0].environment}</small>
              </div>
              <span>{prompts.length} versions</span>
            </header>
            {prompts.map((prompt) => (
              <div className="prompt-version" key={prompt.id}>
                <span>
                  <strong>v{prompt.version}</strong>
                  <small>{prompt.required_variables.join(', ') || 'No variables'}</small>
                </span>
                {prompt.is_active ? (
                  <b>Active</b>
                ) : (
                  <button type="button" onClick={() => activatePrompt.mutate(prompt)}>
                    Activate
                  </button>
                )}
              </div>
            ))}
          </article>
        ))}
      </section>
    </div>
  )
}
