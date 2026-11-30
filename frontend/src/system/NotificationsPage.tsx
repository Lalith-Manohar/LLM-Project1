import { Bell } from 'lucide-react'
import { Card, CardContent, EmptyState, PageHeader, StatusBadge } from '@/components/shared'

export function NotificationsPage() {
  return (
    <div className="space-y-6">
      <PageHeader
        title="SYS-03 — Smart Alerts & Notifications"
        description="Actionable deduplicated operational notifications across modules."
        breadcrumbs={[
          { label: 'Dashboard', to: '/dashboard' },
          { label: 'System Capabilities' },
          { label: 'Notifications' },
        ]}
        actions={<StatusBadge variant="warning">Pending Integration</StatusBadge>}
      />
      <Card>
        <CardContent>
          <EmptyState
            icon={<Bell className="h-5 w-5" />}
            title="No notifications"
            description="Smart alert generation and notification feeds (SYS-03) are not connected yet."
          />
        </CardContent>
      </Card>
    </div>
  )
}
