import { useMutation, useQuery } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'

import { Icon } from '../../components/common/Icon'
import { listCollections } from '../documents/document-service'
import { searchKnowledge } from './knowledge-service'

const suggestedQuestions = [
  'What approvals are needed for customer refunds over ₹50,000?',
  'Summarize the support escalation process for priority-one incidents.',
  'Which documents are required when onboarding a new enterprise customer?',
  'Compare domestic and international delayed-delivery policies.',
]

export function KnowledgePage() {
  const [query, setQuery] = useState('')
  const [collectionId, setCollectionId] = useState('')
  const [mode, setMode] = useState<'semantic' | 'hybrid'>('hybrid')
  const collections = useQuery({
    queryKey: ['document-collections'],
    queryFn: listCollections,
  })
  const search = useMutation({
    mutationFn: searchKnowledge,
  })
  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (query.trim()) {
      search.mutate({
        query: query.trim(),
        collectionIds: collectionId ? [collectionId] : [],
        mode,
      })
    }
  }

  return (
    <div className="page knowledge-page">
      <header className="page-header">
        <div>
          <div className="page-kicker">Enterprise knowledge</div>
          <h1>Find what your organization knows</h1>
          <p>Search policies, procedures, and operational documents with source-level evidence.</p>
        </div>
        <Link className="secondary-button" to="/documents">
          <Icon name="documents" /> Manage documents
        </Link>
      </header>

      <form className="knowledge-search-card" onSubmit={submit}>
        <div className="page-kicker">Semantic search</div>
        <h2>What do you need to know?</h2>
        <p>Ask a natural-language question or search for an exact policy, process, or business term.</p>
        <div className="knowledge-composer">
          <textarea
            aria-label="Knowledge question"
            placeholder="e.g. What is the approval process for high-value refunds?"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
          <div>
            <label>
              <Icon name="folder" />
              <select
                aria-label="Authorized collection"
                value={collectionId}
                onChange={(event) => setCollectionId(event.target.value)}
              >
                <option value="">All authorized collections</option>
                {collections.data?.map((collection) => (
                  <option value={collection.id} key={collection.id}>{collection.name}</option>
                ))}
              </select>
            </label>
            <label>
              <select
                aria-label="Search mode"
                value={mode}
                onChange={(event) => setMode(event.target.value as 'semantic' | 'hybrid')}
              >
                <option value="hybrid">Hybrid search</option>
                <option value="semantic">Semantic only</option>
              </select>
            </label>
            <button className="accent-button" disabled={!query.trim() || search.isPending}>
              <Icon name="search" />
              {search.isPending ? 'Searching…' : 'Search knowledge'}
            </button>
          </div>
        </div>
      </form>

      {search.isError ? (
        <div className="form-error knowledge-error">
          Enterprise search could not complete this request. Verify indexed documents are available.
        </div>
      ) : null}
      {search.data ? (
        <section className="knowledge-results">
          <div className="section-heading">
            <h2>Retrieved evidence</h2>
            <span>{search.data.results.length} authorized passages · {search.data.mode}</span>
          </div>
          {search.data.results.length ? (
            <div className="knowledge-result-grid">
              {search.data.results.map((result, index) => (
                <Link
                  className="knowledge-result-card"
                  to={`/documents/${result.document_id}`}
                  key={result.chunk_id}
                >
                  <div>
                    <span>{Math.round(result.score * 100)}% relevant</span>
                    <b>#{index + 1}</b>
                  </div>
                  <h3>{result.filename}</h3>
                  <p>{result.content}</p>
                  <small>
                    {result.page_number ? `Page ${result.page_number}` : 'Extracted text'}
                    {result.section ? ` · ${result.section}` : ''}
                    {' · '}Chunk {result.chunk_index + 1}
                  </small>
                </Link>
              ))}
            </div>
          ) : (
            <div className="knowledge-empty">
              <Icon name="search" />
              <h3>No authorized evidence found</h3>
              <p>Try broader terms, another collection, or a lower-specificity question.</p>
            </div>
          )}
        </section>
      ) : (
        <>
          <section className="knowledge-collections">
            {collections.data?.map((collection, index) => (
              <article key={collection.id}>
                <span className={`collection-symbol collection-symbol-${index % 3}`}>
                  <Icon name="folder" />
                </span>
                <div>
                  <h3>{collection.name}</h3>
                  <p>{collection.description || 'Authorized enterprise knowledge collection'}</p>
                </div>
                <i><b style={{ width: `${96 - (index % 3) * 4}%` }} /></i>
                <small>Available for authorized retrieval</small>
              </article>
            ))}
          </section>
          <div className="section-heading">
            <h2>Suggested questions</h2>
            <span>Based on your role and recent work</span>
          </div>
          <section className="knowledge-suggestions">
            {suggestedQuestions.map((question, index) => (
              <button
                type="button"
                key={question}
                onClick={() => {
                  setQuery(question)
                  search.mutate({
                    query: question,
                    collectionIds: collectionId ? [collectionId] : [],
                    mode,
                  })
                }}
              >
                <span><Icon name={index % 2 ? 'brain' : 'knowledge'} /></span>
                <div><h3>{question}</h3><p>Search authorized enterprise sources →</p></div>
              </button>
            ))}
          </section>
        </>
      )}
    </div>
  )
}
