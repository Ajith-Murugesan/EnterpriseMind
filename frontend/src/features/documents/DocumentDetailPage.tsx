import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'

import { Icon } from '../../components/common/Icon'
import { useAuthStore } from '../auth/auth-store'
import {
  deleteDocument,
  getDocument,
  getDocumentPreview,
  processDocument,
  replaceDocument,
} from './document-service'

type DetailTab = 'preview' | 'metadata' | 'chunks' | 'history' | 'access'

export function DocumentDetailPage() {
  const { documentId = '' } = useParams()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const canManage = useAuthStore((state) => state.hasPermission('document:manage'))
  const replacementInput = useRef<HTMLInputElement>(null)
  const [tab, setTab] = useState<DetailTab>('preview')
  const document = useQuery({
    queryKey: ['document', documentId],
    queryFn: () => getDocument(documentId),
    enabled: Boolean(documentId),
  })
  const preview = useQuery({
    queryKey: ['document-preview', documentId, document.data?.active_attempt_id],
    queryFn: () => getDocumentPreview(documentId),
    enabled: Boolean(document.data?.active_attempt_id),
  })
  const process = useMutation({
    mutationFn: () => processDocument(documentId),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['document', documentId] })
    },
  })
  const replace = useMutation({
    mutationFn: (file: File) => replaceDocument(documentId, file),
    onSuccess: (replacement) => navigate(`/documents/${replacement.id}`, { replace: true }),
  })
  const remove = useMutation({
    mutationFn: () => deleteDocument(documentId),
    onSuccess: () => navigate('/documents', { replace: true }),
  })

  if (document.isLoading) return <main className="session-loading">Loading document…</main>
  if (!document.data || document.isError) {
    return <div className="page"><div className="form-error">This document could not be loaded or is not accessible.</div></div>
  }

  const item = document.data
  const activeAttempt = item.attempts.find((attempt) => attempt.id === item.active_attempt_id)
  const tabs: Array<[DetailTab, string]> = [
    ['preview', 'Preview'],
    ['metadata', 'Metadata'],
    ['chunks', 'Indexed chunks'],
    ['history', 'Processing history'],
    ['access', 'Access'],
  ]

  return (
    <div className="page document-page">
      <header className="page-header">
        <div>
          <div className="page-kicker">Document details</div>
          <h1>{item.filename}</h1>
          <p>
            Version {item.version} · {item.collection_id ? 'Authorized collection' : 'Private'} ·
            Updated {new Date(item.updated_at).toLocaleString()}
          </p>
        </div>
        <div className="page-actions">
          {canManage ? (
            <button
              className="secondary-button"
              disabled={process.isPending || item.status === 'PROCESSING'}
              onClick={() => process.mutate()}
            >
              <Icon name="refresh" />
              {process.isPending ? 'Processing…' : 'Reprocess'}
            </button>
          ) : null}
          <Link className="secondary-button" to="/documents">Back to documents</Link>
        </div>
      </header>

      <div className="document-tabs" role="tablist">
        {tabs.map(([value, label]) => (
          <button
            type="button"
            role="tab"
            aria-selected={tab === value}
            className={tab === value ? 'active' : ''}
            key={value}
            onClick={() => setTab(value)}
          >
            {label}
          </button>
        ))}
      </div>

      <section className="document-detail-layout">
        <div className="document-preview-card">
          {tab === 'preview' ? (
            preview.data ? (
              <article className="document-paper">
                <div className="page-kicker">EnterpriseMind knowledge source</div>
                <h2>{item.filename.replace(/\.[^.]+$/, '')}</h2>
                <p><strong>Version {item.version} · Extracted content</strong></p>
                <div className="extracted-copy">{preview.data.text}</div>
                {preview.data.truncated ? <small>Preview truncated at 20,000 characters.</small> : null}
              </article>
            ) : (
              <div className="empty-copy">Process this document to create a preview.</div>
            )
          ) : null}
          {tab === 'metadata' ? (
            <div className="detail-panel-grid">
              {[
                ['Document ID', item.id],
                ['Version', String(item.version)],
                ['MIME type', item.detected_mime_type],
                ['Size', `${(item.size_bytes / 1024).toFixed(1)} KB`],
                ['Checksum', item.checksum_sha256],
                ['Created', new Date(item.created_at).toLocaleString()],
              ].map(([label, value]) => (
                <div key={label}><span>{label}</span><strong>{value}</strong></div>
              ))}
            </div>
          ) : null}
          {tab === 'chunks' ? (
            <div className="detail-empty-state">
              <Icon name="database" />
              <h2>{activeAttempt?.chunk_count ?? 0} indexed chunks</h2>
              <p>Chunks from the active extraction are ready for the embedding module.</p>
            </div>
          ) : null}
          {tab === 'history' ? (
            <div className="attempt-history">
              {item.attempts.map((attempt) => (
                <article key={attempt.id}>
                  <span>Attempt {attempt.attempt_number}</span>
                  <strong>{attempt.status.toLowerCase()}</strong>
                  <small>
                    {attempt.status === 'COMPLETED'
                      ? `${attempt.chunk_count} chunks created`
                      : attempt.error_detail ?? 'Processing in progress'}
                  </small>
                </article>
              ))}
              {!item.attempts.length ? <p className="empty-copy">No processing attempts yet.</p> : null}
            </div>
          ) : null}
          {tab === 'access' ? (
            <div className="access-settings">
              <div><span><strong>Document owner</strong><small>Full lifecycle access</small></span><b>Allowed</b></div>
              <div><span><strong>Collection members</strong><small>Can search, preview, and cite this document</small></span><b>Allowed</b></div>
              <div><span><strong>Document managers</strong><small>Can replace, reprocess, or delete this document</small></span><b>Manage</b></div>
              {canManage ? (
                <button
                  className="danger-button"
                  disabled={remove.isPending}
                  onClick={() => {
                    if (window.confirm('Delete the original file and all extracted content?')) remove.mutate()
                  }}
                >
                  Delete document
                </button>
              ) : null}
            </div>
          ) : null}
        </div>

        <aside className="document-detail-aside">
          <section className="document-side-card">
            <header><h2>Processing</h2><span className={`document-status ${item.status.toLowerCase()}`}>{item.status.toLowerCase()}</span></header>
            <ul>
              <li><Icon name="documents" /><span><strong>Text extracted</strong><small>{activeAttempt ? 'Extraction completed' : 'Waiting to process'}</small></span></li>
              <li><Icon name="database" /><span><strong>Content chunked</strong><small>{activeAttempt?.chunk_count ?? 0} chunks</small></span></li>
              <li><Icon name="brain" /><span><strong>Embeddings</strong><small>{activeAttempt ? 'Vector index ready' : 'Waiting to process'}</small></span></li>
            </ul>
          </section>
          <section className="document-side-card">
            <h3>Document metadata</h3>
            <ul>
              <li><Icon name="folder" /><span><strong>Collection</strong><small>{item.collection_id ? 'Authorized collection' : 'Private'}</small></span></li>
              <li><Icon name="users" /><span><strong>Access</strong><small>Policy enforced</small></span></li>
              <li><Icon name="documents" /><span><strong>Format</strong><small>{item.extension.slice(1).toUpperCase()}</small></span></li>
            </ul>
          </section>
          {canManage ? (
            <>
              <button className="secondary-button replace-button" onClick={() => replacementInput.current?.click()}>
                Replace with new version
              </button>
              <input
                ref={replacementInput}
                hidden
                type="file"
                accept=".pdf,.docx,.txt,.md,.markdown"
                onChange={(event) => {
                  const file = event.target.files?.[0]
                  if (file) replace.mutate(file)
                }}
              />
            </>
          ) : null}
          <div className="document-notice warning">
            <Icon name="warning" />
            <span>Replacing this document creates a new version. Existing history remains auditable.</span>
          </div>
          {process.isError || replace.isError || remove.isError ? (
            <div className="form-error">The requested document action failed.</div>
          ) : null}
        </aside>
      </section>
    </div>
  )
}
