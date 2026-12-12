import { Link } from 'react-router'

export function NotFound() {
  return (
    <section className="mx-auto max-w-lg py-16 text-center">
      <title>Page not found | Zariya</title>
      <p className="figure text-6xl font-semibold text-border-strong">404</p>
      <h1 className="display mt-4 text-[1.75rem] font-semibold">This page does not exist</h1>
      <p className="mt-2 text-muted">The address may be mistyped, or the page has moved. Today’s prices are one click away.</p>
      <Link to="/dashboard" className="btn btn-primary mt-6">Go to today’s prices</Link>
    </section>
  )
}
