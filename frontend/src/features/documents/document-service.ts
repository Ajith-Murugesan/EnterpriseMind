import { apiClient } from '../../services/api-client'

export interface DocumentRecord {
  id: string
  owner_id: string
  collection_id: string | null
  filename: string
  extension: string
  detected_mime_type: string
  size_bytes: number
  checksum_sha256: string
  status: 'UPLOADED' | 'PROCESSING' | 'COMPLETED' | 'FAILED' | 'DELETED'
  active_attempt_id: string | null
  replaces_document_id: string | null
  version: number
  created_at: string
  updated_at: string
}

export interface ProcessingAttempt {
  id: string
  attempt_number: number
  status: 'PROCESSING' | 'COMPLETED' | 'FAILED'
  extraction_metadata: Record<string, unknown>
  chunk_count: number
  error_code: string | null
  error_detail: string | null
  started_at: string
  completed_at: string | null
}

export interface DocumentDetail extends DocumentRecord {
  attempts: ProcessingAttempt[]
}

export interface DocumentCollection {
  id: string
  owner_id: string
  name: string
  description: string
  created_at: string
  updated_at: string
}

export interface UploadResult {
  filename: string
  accepted: boolean
  document: DocumentRecord | null
  error_code: string | null
  detail: string | null
}

export async function listDocuments(search = '', status = '', collectionId = '') {
  const { data } = await apiClient.get<{
    items: DocumentRecord[]
    total: number
    page: number
    page_size: number
  }>('/documents', {
    params: {
      search: search || undefined,
      status: status || undefined,
      collection_id: collectionId || undefined,
    },
  })
  return data
}

export async function getDocument(id: string) {
  const { data } = await apiClient.get<DocumentDetail>(`/documents/${id}`)
  return data
}

export async function getDocumentPreview(id: string) {
  const { data } = await apiClient.get<{
    document_id: string
    attempt_id: string
    text: string
    truncated: boolean
  }>(`/documents/${id}/preview`)
  return data
}

export async function uploadDocuments(files: File[], collectionId?: string) {
  const body = new FormData()
  files.forEach((file) => body.append('files', file))
  if (collectionId) body.append('collection_id', collectionId)
  const { data } = await apiClient.post<{
    results: UploadResult[]
    accepted_count: number
    rejected_count: number
  }>('/documents/upload', body)
  return data
}

export async function processDocument(id: string) {
  const { data } = await apiClient.post<ProcessingAttempt>(`/documents/${id}/process`)
  return data
}

export async function replaceDocument(id: string, file: File) {
  const body = new FormData()
  body.append('file', file)
  const { data } = await apiClient.post<DocumentDetail>(`/documents/${id}/replace`, body)
  return data
}

export async function deleteDocument(id: string) {
  await apiClient.delete(`/documents/${id}`)
}

export async function listCollections() {
  const { data } = await apiClient.get<DocumentCollection[]>('/documents/collections/all')
  return data
}

export async function createCollection(input: { name: string; description: string }) {
  const { data } = await apiClient.post<DocumentCollection>('/documents/collections', input)
  return data
}
