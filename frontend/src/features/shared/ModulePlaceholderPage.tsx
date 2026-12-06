interface ModulePlaceholderPageProps {
  title: string
  description: string
}

export function ModulePlaceholderPage({ title, description }: ModulePlaceholderPageProps) {
  return (
    <div className="page">
      <header className="page-header">
        <div>
          <div className="page-kicker">Module foundation</div>
          <h1>{title}</h1>
          <p>{description}</p>
        </div>
      </header>
      <section className="module-placeholder">
        <span>Next implementation increment</span>
        <h2>{title} module is ready for its vertical slice.</h2>
        <p>
          Routing and the protected application shell are in place. Domain APIs, persistence, and
          feature interactions will be implemented in backlog dependency order.
        </p>
      </section>
    </div>
  )
}

