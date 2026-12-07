import { zodResolver } from '@hookform/resolvers/zod'
import axios from 'axios'
import { useEffect, useState } from 'react'
import { useForm } from 'react-hook-form'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { z } from 'zod'

import { BrandMark } from '../../components/common/BrandMark'
import { Icon } from '../../components/common/Icon'
import { useAuthStore } from './auth-store'
import type { ApiProblem } from './auth-types'

const loginSchema = z.object({
  email: z.email('Enter a valid work email.'),
  password: z.string().min(1, 'Enter your password.'),
})

type LoginValues = z.infer<typeof loginSchema>

export function LoginPage() {
  const navigate = useNavigate()
  const location = useLocation()
  const login = useAuthStore((state) => state.login)
  const status = useAuthStore((state) => state.status)
  const [recoveryVisible, setRecoveryVisible] = useState(false)
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<LoginValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: '', password: '' },
  })

  useEffect(() => {
    if (status === 'authenticated') {
      const target = (location.state as { from?: string } | null)?.from ?? '/dashboard'
      navigate(target, { replace: true })
    }
  }, [location.state, navigate, status])

  const submit = handleSubmit(async (values) => {
    try {
      await login(values.email, values.password)
    } catch (error) {
      const detail = axios.isAxiosError<ApiProblem>(error)
        ? error.response?.data.detail
        : undefined
      setError('root', { message: detail ?? 'Unable to sign in. Try again.' })
    }
  })

  return (
    <main className="login-page">
      <section className="login-panel">
        <Link className="login-brand" to="/login">
          <BrandMark />
          <strong>EnterpriseMind</strong>
        </Link>
        <div className="page-kicker">Welcome back</div>
        <h1>Sign in to your workspace</h1>
        <p>Access enterprise knowledge and orchestrate work with confidence.</p>
        <form onSubmit={submit}>
          <label>
            Work email
            <input
              type="email"
              autoComplete="email"
              placeholder="you@company.com"
              {...register('email')}
            />
            {errors.email ? <small className="field-error">{errors.email.message}</small> : null}
          </label>
          <label>
            Password
            <input
              type="password"
              autoComplete="current-password"
              placeholder="Minimum 12 characters"
              {...register('password')}
            />
            {errors.password ? (
              <small className="field-error">{errors.password.message}</small>
            ) : null}
          </label>
          <div className="auth-options">
            <label>
              <input type="checkbox" defaultChecked /> Keep me signed in
            </label>
            <button type="button" onClick={() => setRecoveryVisible(true)}>
              Forgot password?
            </button>
          </div>
          {recoveryVisible ? (
            <div className="auth-recovery" role="status">
              Contact your workspace administrator to securely reset your password.
            </div>
          ) : null}
          {errors.root ? <div className="form-error">{errors.root.message}</div> : null}
          <button className="primary-button" type="submit" disabled={isSubmitting}>
            {isSubmitting ? 'Signing in…' : 'Sign in securely'}
            {!isSubmitting ? <Icon name="arrow" /> : null}
          </button>
          <p className="auth-alternate">
            New to EnterpriseMind? <Link to="/register">Create an account</Link>
          </p>
        </form>
      </section>
      <aside className="login-art">
        <div>
          <span>Knowledge, coordinated</span>
          <h2>
            Turn enterprise context into <em>clear action.</em>
          </h2>
          <p>
            One secure workspace for grounded answers, multi-agent operations, and human-controlled
            decisions.
          </p>
          <div className="auth-proof">
            <div><strong>99.2%</strong><small>Citation coverage</small></div>
            <div><strong>4.8×</strong><small>Faster resolution</small></div>
            <div><strong>100%</strong><small>Audited actions</small></div>
          </div>
        </div>
      </aside>
    </main>
  )
}

