import { Link } from 'react-router-dom'

import { BrandMark } from '../../components/common/BrandMark'

export function LoginPage() {
  return (
    <main className="login-page">
      <section className="login-panel">
        <Link className="login-brand" to="/dashboard">
          <BrandMark />
          <strong>EnterpriseMind</strong>
        </Link>
        <div className="page-kicker">Welcome back</div>
        <h1>Sign in to your workspace</h1>
        <p>Access enterprise knowledge and orchestrate work with confidence.</p>
        <form>
          <label>
            Work email
            <input type="email" defaultValue="ajith@enterprisemind.ai" autoComplete="email" />
          </label>
          <label>
            Password
            <input type="password" defaultValue="wireframe" autoComplete="current-password" />
          </label>
          <Link className="primary-button" to="/dashboard">
            Sign in securely
          </Link>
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
        </div>
      </aside>
    </main>
  )
}

