import { zodResolver } from '@hookform/resolvers/zod'
import axios from 'axios'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { Link } from 'react-router-dom'
import { z } from 'zod'

import { BrandMark } from '../../components/common/BrandMark'
import { register as registerAccount } from './auth-service'
import type { ApiProblem } from './auth-types'

const registrationSchema = z.object({
  first_name: z.string().trim().min(1, 'Enter your first name.').max(60),
  last_name: z.string().trim().min(1, 'Enter your last name.').max(60),
  email: z.email('Enter a valid work email.'),
  password: z
    .string()
    .min(12, 'Use at least 12 characters.')
    .regex(/[a-z]/, 'Include a lowercase letter.')
    .regex(/[A-Z]/, 'Include an uppercase letter.')
    .regex(/\d/, 'Include a number.')
    .regex(/[^A-Za-z0-9]/, 'Include a special character.'),
})

type RegistrationValues = z.infer<typeof registrationSchema>

export function RegisterPage() {
  const [created, setCreated] = useState(false)
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<RegistrationValues>({ resolver: zodResolver(registrationSchema) })

  const submit = handleSubmit(async (values) => {
    try {
      await registerAccount({
        full_name: `${values.first_name} ${values.last_name}`,
        email: values.email,
        password: values.password,
      })
      setCreated(true)
    } catch (error) {
      const detail = axios.isAxiosError<ApiProblem>(error)
        ? error.response?.data.detail
        : undefined
      setError('root', { message: detail ?? 'Unable to create the account.' })
    }
  })

  return (
    <main className="login-page">
      <section className="login-panel">
        <Link className="login-brand" to="/login">
          <BrandMark />
          <strong>EnterpriseMind</strong>
        </Link>
        <div className="page-kicker">Start intelligently</div>
        <h1>Create your account</h1>
        <p>Join your organization's secure AI operations workspace.</p>
        {created ? (
          <div className="account-created">
            <strong>Account created</strong>
            <p>Your account is active and ready to use.</p>
            <Link className="primary-button" to="/login">
              Continue to sign in
            </Link>
          </div>
        ) : (
          <form onSubmit={submit}>
            <div className="auth-name-row">
              <label>
                First name
                <input autoComplete="given-name" {...register('first_name')} />
                {errors.first_name ? (
                  <small className="field-error">{errors.first_name.message}</small>
                ) : null}
              </label>
              <label>
                Last name
                <input autoComplete="family-name" {...register('last_name')} />
                {errors.last_name ? (
                  <small className="field-error">{errors.last_name.message}</small>
                ) : null}
              </label>
            </div>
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
                autoComplete="new-password"
                placeholder="Minimum 12 characters"
                {...register('password')}
              />
              <small className="field-help">
                Use 12+ characters with uppercase, number, and symbol.
              </small>
              {errors.password ? (
                <small className="field-error">{errors.password.message}</small>
              ) : null}
            </label>
            {errors.root ? <div className="form-error">{errors.root.message}</div> : null}
            <button className="primary-button" type="submit" disabled={isSubmitting}>
              {isSubmitting ? 'Creating account…' : 'Create secure account'}
            </button>
            <p className="auth-alternate">
              Already registered? <Link to="/login">Sign in</Link>
            </p>
          </form>
        )}
      </section>
      <aside className="login-art">
        <div>
          <span>Secure by design</span>
          <h2>
            Your enterprise context stays <em>under control.</em>
          </h2>
          <p>Least-privilege access, traceable operations, and human-controlled decisions.</p>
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
