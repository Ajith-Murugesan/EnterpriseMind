import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'

import { Icon, type IconName } from '../../components/common/Icon'
import { useAuthStore } from '../auth/auth-store'
import { createCollection, listCollections, listDocuments } from './document-service'

function formatBytes(bytes: number) {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

export function DocumentsPage() {
  const queryClient = useQueryClient()
  const canManage = useAuthStore((state) => state.hasPermission('document:manage'))
  const user = useAuthStore((state) => state.user)
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState('')
  const [collectionId, setCollectionId] = useState('')
  const [showCollectionForm, setShowCollectionForm] = useState(false)
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const documents = useQuery({
    queryKey: ['documents', search, status, collectionId],
    queryFn: () => listDocuments(search, status, collectionId),
  })
  const collections = useQuery({
    queryKey: ['document-collections'],
    queryFn: listCollections,
  })
  const addCollection = useMutation({
    mutationFn: createCollection,
    onSuccess: async () => {
      setName('')
      setDescription('')
      setShowCollectionForm(false)
      await queryClient.invalidateQueries({ queryKey: ['document-collections'] })
    },
  })
  const submitCollection = (event: FormEvent) => {
    event.preventDefault()
    addCollection.mutate({ name: name.trim(), description: description.trim() })
  }
  const collectionNames = new Map(
    (collections.data ?? []).map((collection) => [collection.id, collection.name]),
  )
  const items = documents.data?.items ?? []
  const completed = items.filter((document) => document.status === 'COMPLETED').length
  const processing = items.filter((document) => document.status === 'PROCESSING').length
  const failed = items.filter((document) => document.status === 'FAILED').length
  const metrics: Array<[IconName, string | number, string, string]> = [
    ['documents', documents.data?.total ?? 0, 'Total documents', 'cyan'],
    ['database', completed, 'Ready for retrieval', 'violet'],
    ['clock', processing, 'Processing', 'orange'],
    ['warning', failed, 'Needs attention', 'red'],
  ]

  return (
    <div className="page document-page">
      <header className="page-header">
        <div>
          <div className="page-kicker">Knowledge operations</div>
          <h1>Documents</h1>
          <p>Add, organize, and monitor the content that grounds EnterpriseMind.</p>
        </div>
        <div className="page-actions">
          <Link className="secondary-button" to="/knowledge">
            <Icon name="search" /> Search knowledge
          </Link>
          {canManage ? (
            <Link className="accent-button" to="/documents/upload">
              <Icon name="upload" /> Upload documents
            </Link>
          ) : null}
        </div>
      </header>

      <section className="metric-grid document-metrics">
        {metrics.map(([icon, value, label, tone]) => (
          <article className={`metric-card metric-card--${tone}`} key={label}>
            <Icon name={icon} />
            <strong>{value}</strong>
            <span>{label}</span>
          </article>
        ))}
      </section>

      <div className="document-toolbar">
        <label className="document-search">
          <Icon name="search" />
          <input
            aria-label="Search documents"
            placeholder="Search documents"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
        </label>
        <select
          aria-label="Collection"
          value={collectionId}
          onChange={(event) => setCollectionId(event.target.value)}
        >
          <option value="">All collections</option>
          {collections.data?.map((collection) => (
            <option value={collection.id} key={collection.id}>{collection.name}</option>
          ))}
        </select>
        <select
          aria-label="Status"
          value={status}
          onChange={(event) => setStatus(event.target.value)}
        >
          <option value="">All statuses</option>
          <option value="COMPLETED">Completed</option>
          <option value="PROCESSING">Processing</option>
          <option value="UPLOADED">Uploaded</option>
          <option value="FAILED">Failed</option>
        </select>
        {canManage ? (
          <button
            className="icon-button"
            type="button"
            aria-label="Create collection"
            title="Create collection"
            onClick={() => setShowCollectionForm((visible) => !visible)}
          >
            <Icon name="plus" />
          </button>
        ) : (
          <button className="icon-button" type="button" aria-label="Filters">
            <Icon name="filter" />
          </button>
        )}
      </div>

      {showCollectionForm ? (
        <form className="collection-create-bar" onSubmit={submitCollection}>
          <div>
            <strong>Create a collection</strong>
            <small>Collections control which teams can discover and use these sources.</small>
          </div>
          <input
            required
            maxLength={160}
            placeholder="Collection name"
            value={name}
            onChange={(event) => setName(event.target.value)}
          />
          <input
            maxLength={500}
            placeholder="Description"
            value={description}
            onChange={(event) => setDescription(event.target.value)}
          />
          <button className="primary-button" disabled={addCollection.isPending}>
            {addCollection.isPending ? 'Creating…' : 'Create'}
          </button>
        </form>
      ) : null}
      {addCollection.isError ? (
        <div className="form-error">The collection could not be created.</div>
      ) : null}

      <section className="document-table-card">
        {documents.isLoading ? <p className="empty-copy">Loading documents…</p> : null}
        {documents.isError ? (
          <p className="form-error">Documents could not be loaded.</p>
        ) : null}
        <div className="document-table-wrap">
          <table>
            <thead>
              <tr>
                <th>Document</th>
                <th>Collection</th>
                <th>Status</th>
                <th>Owner</th>
                <th>Updated</th>
                <th aria-label="Actions" />
              </tr>
            </thead>
            <tbody>
              {items.map((document) => (
                <tr key={document.id}>
                  <td>
                    <Link to={`/documents/${document.id}`} className="document-cell-title">
                      <span className={`file-type ${document.extension.slice(1)}`}>
                        {document.extension.slice(1).toUpperCase()}
                      </span>
                      <span>
                        <strong>{document.filename}</strong>
                        <small>{formatBytes(document.size_bytes)} · Version {document.version}</small>
                      </span>
                    </Link>
                  </td>
                  <td>{document.collection_id ? collectionNames.get(document.collection_id) : 'Private'}</td>
                  <td>
                    <span className={`document-status ${document.status.toLowerCase()}`}>
                      {document.status.toLowerCase()}
                    </span>
                  </td>
                  <td>
                    <span className="document-owner">
                      <span className="avatar">{
                        user?.full_name.split(' ').map((part) => part[0]).join('').slice(0, 2)
                      }</span>
                      {document.owner_id === user?.id ? 'You' : 'Shared owner'}
                    </span>
                  </td>
                  <td>{new Date(document.updated_at).toLocaleDateString()}</td>
                  <td><Link className="icon-button" to={`/documents/${document.id}`}>›</Link></td>
                </tr>
              ))}
            </tbody>
          </table>
          {!items.length && !documents.isLoading ? (
            <p className="empty-copy">No documents match this view.</p>
          ) : null}
        </div>
      </section>
    </div>
  )
}
