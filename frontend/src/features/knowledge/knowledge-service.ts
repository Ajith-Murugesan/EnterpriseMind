import { apiClient } from '../../services/api-client'

export interface KnowledgeSearchResult {
  chunk_id: string
  document_id: string
  filename: string
  collection_id: string | null
  content: string
  score: number
  page_number: number | null
  section: string | null
  chunk_index: number
  metadata: Record<string, unknown>
}

export interface KnowledgeSearchResponse {
  query: string
  mode: 'semantic' | 'hybrid'
  model: string
  model_version: string
  dimension: number
  results: KnowledgeSearchResult[]
}

export async function searchKnowledge(input: {
  query: string
  collectionIds: string[]
  mode: 'semantic' | 'hybrid'
}): Promise<KnowledgeSearchResponse> {
  const { data } = await apiClient.post<KnowledgeSearchResponse>('/rag/search', {
    query: input.query,
    collection_ids: input.collectionIds,
    mode: input.mode,
  })
  return data
}
