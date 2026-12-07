import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, render, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import type { AuthUser } from './auth-types'
import { AuthSessionProvider } from './AuthSessionProvider'
import { useAuthStore } from './auth-store'

function user(id: string): AuthUser {
  return {
    id,
    full_name: `User ${id}`,
    email: `${id}@example.com`,
    is_active: true,
    role: 'EMPLOYEE',
    permissions: [],
    created_at: '2026-12-07T00:00:00Z',
  }
}

describe('AuthSessionProvider', () => {
  it('clears private query data when the authenticated identity changes', async () => {
    const queryClient = new QueryClient()
    useAuthStore.setState({
      status: 'authenticated',
      user: user('first'),
      bootstrap: vi.fn().mockResolvedValue(undefined),
    })
    render(
      <QueryClientProvider client={queryClient}>
        <AuthSessionProvider>
          <div>Session content</div>
        </AuthSessionProvider>
      </QueryClientProvider>,
    )
    await waitFor(() => expect(queryClient.getQueryCache().getAll()).toHaveLength(0))
    queryClient.setQueryData(['private-report'], { title: 'First user report' })

    act(() => {
      useAuthStore.setState({ user: user('second') })
    })

    await waitFor(() => expect(queryClient.getQueryData(['private-report'])).toBeUndefined())
  })
})
