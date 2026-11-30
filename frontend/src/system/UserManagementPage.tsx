import { useState } from 'react'
import { ShieldCheck, UserPlus, Users } from 'lucide-react'
import {
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  EmptyState,
  Input,
  Modal,
  PageHeader,
  StatusBadge,
} from '@/components/shared'
import { WORKSPACES } from '@/utils/modules'

const GOVERNANCE_RULES = [
  'Only Store Managers manage user accounts and workspace assignments.',
  'User-management actions must be audited through SYS-02 (audit_logs / audit_outbox).',
  'Deactivation is preferred over permanent deletion so historical records and audit trails remain intact.',
  'The last active Store Manager must be protected from accidental deactivation or deletion.',
  'Backend authorization must enforce all restrictions; frontend visibility is UI context only.',
]

export function UserManagementPage() {
  const [createOpen, setCreateOpen] = useState(false)

  return (
    <div className="space-y-6">
      <PageHeader
        title="User Management"
        description="Skeletal user directory and workspace-assignment scaffold (Store Manager workspace only)."
        breadcrumbs={[
          { label: 'Dashboard', to: '/dashboard' },
          { label: 'System', to: '/dashboard' },
          { label: 'User Management' },
        ]}
        actions={
          <div className="flex items-center gap-2">
            <StatusBadge variant="warning">Scaffolding Only</StatusBadge>
            <Button size="sm" onClick={() => setCreateOpen(true)}>
              <UserPlus className="h-4 w-4" />
              Create User
            </Button>
          </div>
        }
      />

      <Card>
        <CardHeader>
          <CardTitle>User Directory</CardTitle>
          <CardDescription>
            Intended entry points: View details, Edit profile, Assign multiple workspaces, Activate / Deactivate, and Safe deletion.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-slate-200 bg-slate-50 px-3 py-2 dark:border-slate-800 dark:bg-slate-900/60">
            <span className="text-xs font-medium text-slate-600 dark:text-slate-300">
              Row Action Placeholders (Backend Pending):
            </span>
            <div className="flex flex-wrap items-center gap-2">
              <Button variant="outline" size="sm" disabled>
                View User
              </Button>
              <Button variant="outline" size="sm" disabled>
                Edit User
              </Button>
              <Button variant="outline" size="sm" disabled>
                Activate / Deactivate
              </Button>
              <Button variant="outline" size="sm" disabled>
                Safe Deletion
              </Button>
            </div>
          </div>

          <EmptyState
            icon={<Users className="h-5 w-5" />}
            title="No user records loaded"
            description="Backend User Management APIs and database persistence are not implemented yet. No fake user records or password workflows are generated."
          />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-teal-600 dark:text-teal-400" />
            <CardTitle>Planned Governance &amp; Security Rules</CardTitle>
          </div>
        </CardHeader>
        <CardContent>
          <ul className="list-disc space-y-1.5 pl-5 text-sm text-slate-600 dark:text-slate-300">
            {GOVERNANCE_RULES.map((rule) => (
              <li key={rule}>{rule}</li>
            ))}
          </ul>
        </CardContent>
      </Card>

      <Modal
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        title="Create User (Scaffold)"
        description="Structural form preview for future Store Manager user provisioning. No passwords or persistence are active."
        footer={
          <>
            <Button variant="outline" onClick={() => setCreateOpen(false)}>
              Close
            </Button>
            <Button disabled>Save (Backend Pending)</Button>
          </>
        }
      >
        <div className="space-y-4">
          <Input label="Display Name" placeholder="e.g., Priya Nair" disabled />
          <Input label="Operator Reference" placeholder="e.g., OP-104" disabled />
          <div className="space-y-2">
            <span className="block text-sm font-medium text-slate-700 dark:text-slate-200">
              Assigned Workspaces (Multi-select)
            </span>
            <div className="grid gap-2 sm:grid-cols-2">
              {WORKSPACES.map((ws) => (
                <label
                  key={ws.id}
                  className="flex items-center gap-2 rounded-md border border-slate-200 px-3 py-2 text-xs text-slate-600 dark:border-slate-700 dark:text-slate-300"
                >
                  <input type="checkbox" disabled className="rounded border-slate-300" />
                  <span>{ws.label}</span>
                </label>
              ))}
            </div>
          </div>
        </div>
      </Modal>
    </div>
  )
}
