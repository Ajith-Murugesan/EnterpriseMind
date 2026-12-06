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
  full_name: z.string().trim().min(2, 'Enter your full name.').max(120),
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
      await registerAccount(values)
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
        <div className="page-kicker">Join your workspace</div>
        <h1>Create your account</h1>
        <p>Use your work identity and a strong password to get started.</p>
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
            <label>
              Full name
              <input autoComplete="name" {...register('full_name')} />
              {errors.full_name ? (
                <small className="field-error">{errors.full_name.message}</small>
              ) : null}
            </label>
            <label>
              Work email
              <input type="email" autoComplete="email" {...register('email')} />
              {errors.email ? <small className="field-error">{errors.email.message}</small> : null}
            </label>
            <label>
              Password
              <input type="password" autoComplete="new-password" {...register('password')} />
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
        </div>
      </aside>
    </main>
  )
}
