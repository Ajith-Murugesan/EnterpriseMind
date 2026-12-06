import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useAuthStore } from '../features/auth/auth-store'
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

const authenticatedUser = {
      id: 'test-user',
      full_name: 'Ajith Murugesan',
      email: 'ajith@example.com',
      is_active: true,
  role: 'MANAGER' as const,
      permissions: ['document:read', 'analytics:read'],
      created_at: '2026-12-07T00:00:00Z',
}

describe('App', () => {
  beforeEach(() => {
    window.history.pushState({}, '', '/dashboard')
    useAuthStore.setState({
      status: 'authenticated',
      user: authenticatedUser,
      bootstrap: vi.fn().mockResolvedValue(undefined),
    })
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

