import { Layers } from 'lucide-react'
import {
  Card,
  CardContent,
  EmptyState,
  PageHeader,
  StatusBadge,
} from '@/components/shared'

export interface ModulePlaceholderProps {
  moduleId: string
  name: string
  description: string
  group?: string
  featureFolder?: string
}

export function ModulePlaceholder({
  moduleId,
  name,
  description,
  group,
  featureFolder,
}: ModulePlaceholderProps) {
  return (
    <div className="space-y-6">
      <PageHeader
        title={`${moduleId} — ${name}`}
        description={description}
        breadcrumbs={[
          { label: 'Dashboard', to: '/dashboard' },
          ...(group ? [{ label: group }] : []),
          { label: name },
        ]}
        actions={<StatusBadge variant="warning">Pending Implementation</StatusBadge>}
      />

      <Card>
        <CardContent className="space-y-4">
          <EmptyState
            icon={<Layers className="h-5 w-5" />}
            title={`Module implementation will be provided by the ${moduleId} development team.`}
            description={`No module-specific UI, tables, forms, or business logic are included in the shared skeleton.${featureFolder ? ` Development ownership: ${featureFolder}.` : ''}`}
          />
        </CardContent>
      </Card>
    </div>
  )
}
