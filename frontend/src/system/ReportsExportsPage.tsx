import { FileSpreadsheet } from 'lucide-react'
import { Card, CardContent, EmptyState, PageHeader, StatusBadge } from '@/components/shared'

export function ReportsExportsPage() {
  return (
    <div className="space-y-6">
      <PageHeader
        title="SYS-04 — Reports & Exports"
        description="Paginated data previews, printable views, and formula-safe CSV/JSON exports."
        breadcrumbs={[
          { label: 'Dashboard', to: '/dashboard' },
          { label: 'System Capabilities' },
          { label: 'Reports & Exports' },
        ]}
        actions={<StatusBadge variant="warning">Pending Integration</StatusBadge>}
      />
      <Card>
        <CardContent>
          <EmptyState
            icon={<FileSpreadsheet className="h-5 w-5" />}
            title="Reports & Exports entry point"
            description="SYS-04 report previews and export workflows will be connected here."
          />
        </CardContent>
      </Card>
    </div>
  )
}
