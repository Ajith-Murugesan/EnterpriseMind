import { useAuthStore } from '../auth/auth-store'
import { apiClient, getAccessToken } from '../../services/api-client'

export interface Conversation {
  id: string
  title: string
  status: 'active' | 'archived'
  created_at: string
  updated_at: string
}

export interface ChatMessage {
  id: string
  conversation_id: string
  sequence: number
  role: 'user' | 'assistant'
  content: string
  status: 'pending' | 'streaming' | 'completed' | 'failed' | 'cancelled'
  client_request_id: string | null
  parent_message_id: string | null
  model_name: string | null
  prompt_name: string | null
  prompt_version: number | null
  token_usage: Record<string, unknown> | null
  error_code: string | null
  created_at: string
  completed_at: string | null
  citations: RagCitation[]
  citation_status: 'none' | 'available' | 'unavailable'
  rag_outcome: RagOutcome | null
}

export type RagOutcome =
  | 'answered'
  | 'no_evidence'
  | 'below_threshold'
  | 'unsupported_scope'
  | 'unanswerable'
  | 'retrieval_failed'
  | 'generation_failed'
  | 'citation_invalid'

export interface RagCitation {
  evidence_id: string
  document_id: string
  chunk_id: string
  filename: string
  page_number: number | null
  section: string | null
  chunk_index: number
  score: number
  excerpt: string
  document_url: string
  source_url: string | null
}

export interface ConversationDetail extends Conversation {
  messages: ChatMessage[]
}

export interface ConversationList {
  items: Conversation[]
  page: number
  page_size: number
  total: number
}

export interface ConversationMemory {
  conversation_id: string
  inherited_from_other_conversations: boolean
  summaries: Array<{
    id: string
    source_start_sequence: number
    source_end_sequence: number
    content: string
    token_estimate: number
    prompt_name: string
    prompt_version: number
    created_at: string
  }>
  recent_message_limit: number
  recent_message_ttl_seconds: number
}

export interface StreamEvent {
  id: string
  type: 'start' | 'delta' | 'metadata' | 'complete' | 'cancelled' | 'error' | 'heartbeat'
  data: {
    message_id?: string
    delta?: string
    code?: string
    detail?: string
    [key: string]: unknown
  }
}

export async function listConversations(
  search: string,
  archived: boolean,
): Promise<ConversationList> {
  const { data } = await apiClient.get<ConversationList>('/chat/conversations', {
    params: { search: search || undefined, archived },
  })
  return data
}

export async function getConversation(id: string): Promise<ConversationDetail> {
  const { data } = await apiClient.get<ConversationDetail>(`/chat/conversations/${id}`)
  return data
}

export async function createConversation(): Promise<Conversation> {
  const { data } = await apiClient.post<Conversation>('/chat/conversations', {
    title: 'New conversation',
  })
  return data
}

export async function renameConversation(id: string, title: string): Promise<Conversation> {
  const { data } = await apiClient.patch<Conversation>(`/chat/conversations/${id}`, { title })
  return data
}

export async function archiveConversation(id: string): Promise<Conversation> {
  const { data } = await apiClient.post<Conversation>(`/chat/conversations/${id}/archive`)
  return data
}

export async function restoreConversation(id: string): Promise<Conversation> {
  const { data } = await apiClient.post<Conversation>(`/chat/conversations/${id}/restore`)
  return data
}

export async function deleteConversation(id: string): Promise<void> {
  await apiClient.delete(`/chat/conversations/${id}`)
}

export async function getConversationMemory(id: string): Promise<ConversationMemory> {
  const { data } = await apiClient.get<ConversationMemory>(`/memory/conversations/${id}`)
  return data
}

export async function regenerateConversationMemory(id: string): Promise<ConversationMemory> {
  const { data } = await apiClient.post<ConversationMemory>(
    `/memory/conversations/${id}/regenerate`,
  )
  return data
}

export async function cancelResponse(conversationId: string, messageId: string): Promise<void> {
  await apiClient.post(`/chat/conversations/${conversationId}/messages/${messageId}/cancel`)
}

async function openStream(
  path: string,
  body: object | undefined,
  signal: AbortSignal,
): Promise<Response> {
  const request = () =>
    fetch(`${apiClient.defaults.baseURL}${path}`, {
      method: 'POST',
      credentials: 'include',
      headers: {
        Accept: 'text/event-stream',
        ...(body ? { 'Content-Type': 'application/json' } : {}),
        ...(getAccessToken() ? { Authorization: `Bearer ${getAccessToken()}` } : {}),
      },
      body: body ? JSON.stringify(body) : undefined,
      signal,
    })
  let response = await request()
  if (response.status === 401) {
    await useAuthStore.getState().bootstrap()
    response = await request()
  }
  if (!response.ok) {
    const problem = await response.json().catch(() => null)
    throw new Error(problem?.detail ?? 'The assistant request failed.')
  }
  return response
}

async function consumeSse(
  response: Response,
  onEvent: (event: StreamEvent) => void,
): Promise<void> {
  if (!response.body) {
    throw new Error('The streaming response did not contain a body.')
  }
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  const seen = new Set<string>()
  let buffer = ''
  while (true) {
    const { done, value } = await reader.read()
    buffer += decoder.decode(value, { stream: !done })
    const blocks = buffer.split('\n\n')
    buffer = blocks.pop() ?? ''
    for (const block of blocks) {
      let id = ''
      let type = ''
      const dataLines: string[] = []
      for (const line of block.split('\n')) {
        if (line.startsWith('id:')) id = line.slice(3).trim()
        if (line.startsWith('event:')) type = line.slice(6).trim()
        if (line.startsWith('data:')) dataLines.push(line.slice(5).trim())
      }
      if (!id || seen.has(id) || !type) continue
      seen.add(id)
      onEvent({
        id,
        type: type as StreamEvent['type'],
        data: JSON.parse(dataLines.join('\n')),
      })
    }
    if (done) break
  }
}

export async function streamMessage(
  conversationId: string,
  content: string,
  clientRequestId: string,
  webSearch: boolean,
  signal: AbortSignal,
  onEvent: (event: StreamEvent) => void,
): Promise<void> {
  const response = await openStream(
    `/chat/conversations/${conversationId}/messages/stream`,
    { content, client_request_id: clientRequestId, web_search: webSearch },
    signal,
  )
  await consumeSse(response, onEvent)
}

export async function retryMessage(
  conversationId: string,
  messageId: string,
  signal: AbortSignal,
  onEvent: (event: StreamEvent) => void,
): Promise<void> {
  const response = await openStream(
    `/chat/conversations/${conversationId}/messages/${messageId}/retry/stream`,
    undefined,
    signal,
  )
  await consumeSse(response, onEvent)
}

export async function sendGroundedMessage(
  conversationId: string,
  content: string,
  clientRequestId: string,
): Promise<ChatMessage> {
  const { data } = await apiClient.post<ChatMessage>(
    `/chat/conversations/${conversationId}/messages/grounded`,
    {
      content,
      client_request_id: clientRequestId,
    },
  )
  return data
}
