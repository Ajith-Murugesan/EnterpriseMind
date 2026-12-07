import { afterEach, describe, expect, it, vi } from 'vitest'

import { streamMessage, type StreamEvent } from './chat-service'

describe('chat stream client', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('preserves event order and ignores duplicate event IDs', async () => {
    const body = [
      'id: message:1\nevent: start\ndata: {"message_id":"message"}\n\n',
      'id: message:2\nevent: delta\ndata: {"message_id":"message","delta":"Hello"}\n\n',
      'id: message:2\nevent: delta\ndata: {"message_id":"message","delta":"Hello"}\n\n',
      'id: message:3\nevent: complete\ndata: {"message_id":"message"}\n\n',
    ].join('')
    const stream = new ReadableStream({
      start(controller) {
        controller.enqueue(new TextEncoder().encode(body))
        controller.close()
      },
    })
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response(stream, {
          status: 200,
          headers: { 'Content-Type': 'text/event-stream' },
        }),
      ),
    )
    const events: StreamEvent[] = []

    await streamMessage(
      'conversation',
      'Hello',
      'request-12345678',
      true,
      new AbortController().signal,
      (event) => events.push(event),
    )

    expect(events.map((event) => event.type)).toEqual(['start', 'delta', 'complete'])
    expect(events[1].data.delta).toBe('Hello')
    expect(fetch).toHaveBeenCalledWith(
      '/api/v1/chat/conversations/conversation/messages/stream',
      expect.objectContaining({
        body: JSON.stringify({
          content: 'Hello',
          client_request_id: 'request-12345678',
          web_search: true,
        }),
      }),
    )
  })
})
