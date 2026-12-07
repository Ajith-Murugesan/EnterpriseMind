import { useMutation, useQuery } from '@tanstack/react-query'
import { useRef, useState, type DragEvent, type FormEvent } from 'react'
import { Link } from 'react-router-dom'

import { Icon } from '../../components/common/Icon'
import {
  listCollections,
  processDocument,
  uploadDocuments,
  type UploadResult,
} from './document-service'

export function DocumentUploadPage() {
  const inputRef = useRef<HTMLInputElement>(null)
  const [files, setFiles] = useState<File[]>([])
  const [collectionId, setCollectionId] = useState('')
  const [dragging, setDragging] = useState(false)
  const [results, setResults] = useState<UploadResult[]>([])
  const collections = useQuery({
    queryKey: ['document-collections'],
    queryFn: listCollections,
  })
  const upload = useMutation({
    mutationFn: () => uploadDocuments(files, collectionId || undefined),
    onSuccess: async (data) => {
      setResults(data.results)
      await Promise.all(
        data.results.flatMap((result) =>
          result.document ? [processDocument(result.document.id)] : [],
        ),
      )
      setFiles([])
    },
  })
  const addFiles = (selected: File[]) => {
    setFiles((current) => [...current, ...selected].slice(0, 10))
  }
  const drop = (event: DragEvent) => {
    event.preventDefault()
    setDragging(false)
    addFiles(Array.from(event.dataTransfer.files))
  }
  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (files.length) upload.mutate()
  }

  return (
    <div className="page narrow-page document-page">
      <header className="page-header">
        <div>
          <div className="page-kicker">Knowledge operations</div>
          <h1>Upload documents</h1>
          <p>Add secure source material to an authorized collection.</p>
        </div>
        <Link className="secondary-button" to="/documents">
          <Icon name="close" /> Cancel
        </Link>
      </header>

      <form onSubmit={submit}>
        <section className="upload-card">
          <div
            className={`upload-dropzone${dragging ? ' dragging' : ''}`}
            onDragOver={(event) => {
              event.preventDefault()
              setDragging(true)
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={drop}
          >
            <div className="upload-icon"><Icon name="upload" /></div>
            <h2>Drop documents here</h2>
            <p>PDF, DOCX, TXT, or Markdown · Up to 25 MB per file</p>
            <button
              className="secondary-button"
              type="button"
              onClick={() => inputRef.current?.click()}
            >
              Choose files
            </button>
            <input
              ref={inputRef}
              hidden
              type="file"
              multiple
              accept=".pdf,.docx,.txt,.md,.markdown"
              onChange={(event) => addFiles(Array.from(event.target.files ?? []))}
            />
          </div>
          <div className="upload-form-row">
            <label>
              Destination collection
              <select value={collectionId} onChange={(event) => setCollectionId(event.target.value)}>
                <option value="">Private documents</option>
                {collections.data?.map((collection) => (
                  <option value={collection.id} key={collection.id}>{collection.name}</option>
                ))}
              </select>
            </label>
            <label>
              Access
              <select disabled>
                <option>{collectionId ? 'Collection members' : 'Only me'}</option>
              </select>
            </label>
          </div>
          <div className="document-notice">
            <Icon name="shield" />
            <span>
              Uploaded content is treated as untrusted input. Access rules apply to search, chat,
              preview, and citations.
            </span>
          </div>
        </section>

        <div className="section-heading upload-queue-heading">
          <h2>Upload queue</h2>
          <span>{files.length} {files.length === 1 ? 'file' : 'files'} ready</span>
        </div>
        <section className="upload-queue">
          {files.map((file, index) => (
            <article className="file-card" key={`${file.name}:${file.lastModified}`}>
              <span className={`file-type ${file.name.split('.').pop()?.toLowerCase()}`}>
                {file.name.split('.').pop()?.toUpperCase()}
              </span>
              <span>
                <strong>{file.name}</strong>
                <small>{(file.size / 1024).toFixed(1)} KB · Ready to upload</small>
                <i><b /></i>
              </span>
              <button
                type="button"
                className="icon-button"
                aria-label={`Remove ${file.name}`}
                onClick={() => setFiles((current) => current.filter((_, item) => item !== index))}
              >
                <Icon name="close" />
              </button>
            </article>
          ))}
          {!files.length ? <p className="empty-copy">Choose or drop files to build the queue.</p> : null}
        </section>
        {upload.isError ? (
          <div className="form-error">The upload request could not be completed.</div>
        ) : null}
        <div className="upload-actions">
          <Link className="secondary-button" to="/documents">Save for later</Link>
          <button className="accent-button" disabled={!files.length || upload.isPending}>
            <Icon name="upload" />
            {upload.isPending ? 'Uploading and processing…' : `Upload & process ${files.length} files`}
          </button>
        </div>
      </form>

      {results.length ? (
        <section className="upload-results">
          <h2>Upload results</h2>
          {results.map((result) => (
            <article key={result.filename}>
              <span className={result.accepted ? 'result-success' : 'result-error'}>
                {result.accepted ? 'Accepted' : 'Rejected'}
              </span>
              <div>
                <strong>{result.filename}</strong>
                <small>{result.detail ?? 'Validation passed and processing completed.'}</small>
              </div>
              {result.document ? <Link to={`/documents/${result.document.id}`}>Open</Link> : null}
            </article>
          ))}
        </section>
      ) : null}
    </div>
  )
}
