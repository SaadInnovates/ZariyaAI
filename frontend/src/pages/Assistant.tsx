import { Link } from 'react-router'
import { Card, PageHeader } from '../components/ui'

/** Sprint 6 builds the AI Market Analyst. Until then this page says so plainly — no fake chat, no sample answers. */
export function Assistant() {
  return (
    <div>
      <PageHeader title="AI market analyst" intro="Ask about prices, trends and forecasts in English or Urdu." />
      <Card>
        <p className="font-medium">Coming in the next sprint</p>
        <p className="mt-1 max-w-2xl text-sm text-muted">
          The assistant will answer only from Zariya's own data: every number it gives will come from the price, analytics and forecast
          services you see on the other pages, with the date and source, and it will say when data is old. It is not switched on yet.
        </p>
        <p className="mt-3 text-sm">Meanwhile: <Link to="/dashboard" className="font-medium text-primary hover:underline">today's prices</Link> · <Link to="/forecasting" className="font-medium text-primary hover:underline">forecasts</Link></p>
      </Card>
    </div>
  )
}
