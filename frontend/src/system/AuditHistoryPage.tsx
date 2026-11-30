import { History } from 'lucide-react'
import { Card, CardContent, EmptyState, PageHeader, StatusBadge } from '@/components/shared'

export function AuditHistoryPage() {
  return (
    <div className="space-y-6">
      <PageHeader
        title="SYS-02 — Centralized History & Audit"
        description="Cross-module immutable audit timeline and Tier 2 outbox diagnostics."
        breadcrumbs={[
          { label: 'Dashboard', to: '/dashboard' },
          { label: 'System Capabilities' },
          { label: 'History & Audit' },
        ]}
        actions={<StatusBadge variant="warning">Pending Integration</StatusBadge>}
      />
      <Card>
        <CardContent>
          <EmptyState
            icon={<History className="h-5 w-5" />}
            title="Audit & History entry point"
            description="SYS-02 audit log queries and outbox inspection will connect here once the backend audit endpoints are available."
          />
        </CardContent>
      </Card>
    </div>
  )
}
