import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useAuthStore } from './auth-store'
import { LoginPage } from './LoginPage'

const login = vi.fn()

describe('LoginPage', () => {
  beforeEach(() => {
    login.mockReset()
    useAuthStore.setState({
      status: 'anonymous',
      user: null,
      login,
    })
  })

  it('submits validated credentials through the auth store', async () => {
    const router = createMemoryRouter([{ path: '/login', element: <LoginPage /> }], {
      initialEntries: ['/login'],
    })
    render(<RouterProvider router={router} />)

    fireEvent.change(screen.getByLabelText('Work email'), {
      target: { value: 'ada@example.com' },
    })
    fireEvent.change(screen.getByLabelText('Password'), {
      target: { value: 'Secure!Password1' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Sign in securely' }))

    await waitFor(() => {
      expect(login).toHaveBeenCalledWith('ada@example.com', 'Secure!Password1')
    })
  })
})
