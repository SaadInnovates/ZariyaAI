import { Link } from 'react-router'
import { EmptyState } from '../components/ui'

export function NotFound() {
  return (
    <EmptyState title="This page does not exist">
      <Link to="/dashboard" className="font-medium text-primary hover:underline">Go to today's prices</Link>
    </EmptyState>
  )
}
