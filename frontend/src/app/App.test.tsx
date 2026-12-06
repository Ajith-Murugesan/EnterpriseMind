import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { App } from './App'

vi.mock('../services/health-service', () => ({
  getLiveness: vi.fn().mockResolvedValue({
    status: 'ok',
    service: 'EnterpriseMind API',
    version: '0.1.0',
    request_id: 'test',
    components: { api: { status: 'ok', detail: null } },
  }),
}))

describe('App', () => {
  beforeEach(() => {
    window.history.pushState({}, '', '/dashboard')
  })

  it('renders the approved dashboard shell', async () => {
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    })

    render(
      <QueryClientProvider client={queryClient}>
        <App />
      </QueryClientProvider>,
    )

    expect(await screen.findByRole('heading', { name: 'Good morning, Ajith' })).toBeVisible()
    expect(screen.getByRole('navigation', { name: 'Primary navigation' })).toBeVisible()
    expect(await screen.findByText('API online')).toBeVisible()
  })
})

