import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useRef, useState, type FormEvent } from 'react'
import ReactMarkdown from 'react-markdown'
import { useNavigate, useParams } from 'react-router-dom'

import { Icon } from '../../components/common/Icon'
import {
  archiveConversation,
  cancelResponse,
  createConversation,
  deleteConversation,
  getConversation,
  listConversations,
  renameConversation,
  restoreConversation,
  retryMessage,
  streamMessage,
  type StreamEvent,
} from './chat-service'

export function ChatPage() {
  const { conversationId } = useParams()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const abortController = useRef<AbortController | null>(null)
  const [search, setSearch] = useState('')
  const [showArchived, setShowArchived] = useState(false)
  const [input, setInput] = useState('')
  const [draftUser, setDraftUser] = useState<string | null>(null)
  const [streamedContent, setStreamedContent] = useState('')
  const [streamingMessageId, setStreamingMessageId] = useState<string | null>(null)
  const [streamError, setStreamError] = useState<string | null>(null)
  const [isStreaming, setIsStreaming] = useState(false)

  const conversations = useQuery({
    queryKey: ['chat', 'conversations', search, showArchived],
    queryFn: () => listConversations(search, showArchived),
  })
  const conversation = useQuery({
    queryKey: ['chat', 'conversation', conversationId],
    queryFn: () => getConversation(conversationId ?? ''),
    enabled: Boolean(conversationId),
  })
  const create = useMutation({
    mutationFn: createConversation,
    onSuccess: async (created) => {
      await queryClient.invalidateQueries({ queryKey: ['chat', 'conversations'] })
      navigate(`/chat/${created.id}`)
    },
  })

  const refreshChat = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ['chat', 'conversation', conversationId] }),
      queryClient.invalidateQueries({ queryKey: ['chat', 'conversations'] }),
    ])
  }

  const handleEvent = (event: StreamEvent) => {
    if (event.type === 'start') {
      setStreamingMessageId(event.data.message_id ?? null)
    } else if (event.type === 'delta') {
      setStreamedContent((current) => current + (event.data.delta ?? ''))
    } else if (event.type === 'error') {
      setStreamError(event.data.detail ?? 'The assistant response failed.')
    }
  }

  const runStream = async (operation: (signal: AbortSignal) => Promise<void>) => {
    const controller = new AbortController()
    abortController.current = controller
    setIsStreaming(true)
    setStreamError(null)
    setStreamedContent('')
    try {
      await operation(controller.signal)
    } catch (error) {
      if (!controller.signal.aborted) {
        setStreamError(error instanceof Error ? error.message : 'The assistant request failed.')
      }
    } finally {
      abortController.current = null
      setIsStreaming(false)
      setDraftUser(null)
      setStreamingMessageId(null)
      setStreamedContent('')
      await refreshChat()
    }
  }

  const submit = (event: FormEvent) => {
    event.preventDefault()
    const content = input.trim()
    if (!conversationId || !content || isStreaming) return
    setInput('')
    setDraftUser(content)
    void runStream((signal) =>
      streamMessage(conversationId, content, crypto.randomUUID(), signal, handleEvent),
    )
  }

  const retry = (messageId: string) => {
    if (!conversationId || isStreaming) return
    void runStream((signal) =>
      retryMessage(conversationId, messageId, signal, handleEvent),
    )
  }

  const archive = async () => {
    if (!conversationId) return
    if (conversation.data?.status === 'archived') {
      await restoreConversation(conversationId)
      setShowArchived(false)
    } else {
      await archiveConversation(conversationId)
      setShowArchived(true)
    }
    await refreshChat()
  }

  const rename = async () => {
    if (!conversationId || !conversation.data) return
    const title = window.prompt('Rename conversation', conversation.data.title)?.trim()
    if (!title) return
    await renameConversation(conversationId, title)
    await refreshChat()
  }

  const remove = async () => {
    if (!conversationId || !window.confirm('Delete this conversation?')) return
    await deleteConversation(conversationId)
    await queryClient.invalidateQueries({ queryKey: ['chat', 'conversations'] })
    navigate('/chat')
  }

  return (
    <div className="chat-workspace">
      <aside className="conversation-sidebar">
        <button className="accent-button" type="button" onClick={() => create.mutate()}>
          + New conversation
        </button>
        <input
          className="conversation-search"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
          placeholder="Search conversations"
          aria-label="Search conversations"
        />
        <div className="conversation-tabs">
          <button
            type="button"
            className={!showArchived ? 'active' : ''}
            onClick={() => setShowArchived(false)}
          >
            Recent
          </button>
          <button
            type="button"
            className={showArchived ? 'active' : ''}
            onClick={() => setShowArchived(true)}
          >
            Archived
          </button>
        </div>
        <nav aria-label="Conversations">
          {conversations.data?.items.map((item) => (
            <button
              className={item.id === conversationId ? 'conversation-link active' : 'conversation-link'}
              type="button"
              key={item.id}
              onClick={() => navigate(`/chat/${item.id}`)}
            >
              <strong>{item.title}</strong>
              <small>{new Date(item.updated_at).toLocaleString()}</small>
            </button>
          ))}
          {conversations.data?.items.length === 0 ? (
            <p className="empty-copy">No conversations found.</p>
          ) : null}
        </nav>
      </aside>

      <section className="chat-surface">
        {conversationId && conversation.data ? (
          <>
            <header className="chat-header">
              <div>
                <strong>{conversation.data.title}</strong>
                <small>{conversation.data.status} · EnterpriseMind model platform</small>
              </div>
              <div>
                <span className="grounded-chip"><Icon name="shield" /> Model response</span>
                <button type="button" onClick={rename}>Rename</button>
                <button type="button" onClick={() => void archive()}>
                  {conversation.data.status === 'archived' ? 'Restore' : 'Archive'}
                </button>
                <button type="button" className="danger-action" onClick={() => void remove()}>
                  Delete
                </button>
              </div>
            </header>
            <div className="message-list" aria-live="polite">
              {conversation.data.messages.map((message) => (
                <article className={`chat-message ${message.role}`} key={message.id}>
                  <span>{message.role === 'user' ? 'You' : 'EM'}</span>
                  <div>
                    <ReactMarkdown
                      components={{
                        a: ({ href, children }) => (
                          <a
                            href={href}
                            target={href?.startsWith('http') ? '_blank' : undefined}
                            rel={href?.startsWith('http') ? 'noopener noreferrer' : undefined}
                          >
                            {children}
                          </a>
                        ),
                      }}
                    >
                      {message.content || `Response ${message.status}`}
                    </ReactMarkdown>
                    <small>
                      {message.status} · {new Date(message.created_at).toLocaleTimeString()}
                    </small>
                    {message.role === 'assistant' &&
                    (message.status === 'failed' || message.status === 'cancelled') ? (
                      <button type="button" onClick={() => retry(message.id)}>
                        Retry response
                      </button>
                    ) : null}
                  </div>
                </article>
              ))}
              {draftUser ? (
                <article className="chat-message user pending-message">
                  <span>You</span>
                  <div><p>{draftUser}</p></div>
                </article>
              ) : null}
              {isStreaming || streamError ? (
                <article className="chat-message assistant">
                  <span>EM</span>
                  <div>
                    <ReactMarkdown>{streamedContent || 'Thinking…'}</ReactMarkdown>
                    {streamError ? <small className="stream-error">{streamError}</small> : null}
                  </div>
                </article>
              ) : null}
            </div>
            <form className="chat-composer" onSubmit={submit}>
              <div className="composer-box">
                <textarea
                  value={input}
                  onChange={(event) => setInput(event.target.value)}
                  placeholder={
                    conversation.data.status === 'archived'
                      ? 'Restore this conversation to continue'
                      : 'Ask a follow-up or start a task…'
                  }
                  disabled={conversation.data.status === 'archived' || isStreaming}
                  onKeyDown={(event) => {
                    if (event.key === 'Enter' && !event.shiftKey) {
                      event.preventDefault()
                      event.currentTarget.form?.requestSubmit()
                    }
                  }}
                />
                <div className="composer-actions">
                  <span className="knowledge-chip"><Icon name="knowledge" /> Enterprise knowledge</span>
                  {isStreaming ? (
                    <button
                      type="button"
                      className="secondary-button"
                      onClick={() => {
                        if (conversationId && streamingMessageId) {
                          void cancelResponse(conversationId, streamingMessageId)
                        } else {
                          abortController.current?.abort()
                        }
                      }}
                    >
                      Stop
                    </button>
                  ) : (
                    <button className="accent-button send-button" type="submit" disabled={!input.trim()}>
                      Send
                    </button>
                  )}
                </div>
              </div>
            </form>
          </>
        ) : (
          <div className="chat-empty">
            <span>Enterprise AI assistant</span>
            <h1>Start a grounded conversation</h1>
            <p>Ask questions, investigate operations, and return to your work at any time.</p>
            <button className="accent-button" type="button" onClick={() => create.mutate()}>
              Create conversation
            </button>
          </div>
        )}
      </section>
      <aside className="chat-evidence-panel">
        <header>
          <h2>Sources & evidence</h2>
          <p>Authorized passages used by grounded responses</p>
        </header>
        <div className="chat-evidence-empty">
          <Icon name="documents" />
          <strong>No evidence retrieved yet</strong>
          <p>Document citations will appear here when knowledge retrieval is enabled.</p>
        </div>
        <div className="document-notice">
          <Icon name="shield" />
          <span>Answers are restricted to sources you are authorized to access.</span>
        </div>
      </aside>
    </div>
  )
}
