import { useCallback, useEffect, useState } from 'react'
import { Edit2, RefreshCw, ShieldCheck, Trash2, UserPlus, Users } from 'lucide-react'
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
import { useWorkspace } from '@/contexts/WorkspaceContext'
import { ApiError } from '@/services/api/client'
import { demoUsersApi, type DemoUser } from '@/services/api/demoUsers'
import type { WorkspaceId } from '@/types/workspace'
import { WORKSPACES } from '@/utils/modules'

function formatApiError(err: unknown): string {
  if (err instanceof ApiError) {
    return typeof err.detail === 'string' && err.detail ? err.detail : err.message
  }
  return err instanceof Error ? err.message : 'Demo user operation failed.'
}

// SYS-01 Demo User Management (Store Manager only): lists, creates, activates/deactivates,
// and edits demo user profiles backed by /api/v1/demo-users (not real password auth).
export function UserManagementPage() {
  const { activeWorkspace } = useWorkspace()
  const isStoreManager = activeWorkspace === 'store_manager'

  const [users, setUsers] = useState<DemoUser[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [busyId, setBusyId] = useState<number | null>(null)

  const [modalOpen, setModalOpen] = useState(false)
  const [editingUser, setEditingUser] = useState<DemoUser | null>(null)
  const [displayName, setDisplayName] = useState('')
  const [accessLevel, setAccessLevel] = useState<WorkspaceId>('inventory_staff')
  const [assignedWorkspace, setAssignedWorkspace] = useState<WorkspaceId>('inventory_staff')
  const [saving, setSaving] = useState(false)

  const loadUsers = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await demoUsersApi.list(false)
      setUsers(res.items)
    } catch (err) {
      setError(formatApiError(err))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void loadUsers()
  }, [loadUsers])

  const openCreateModal = () => {
    setEditingUser(null)
    setDisplayName('')
    setAccessLevel('inventory_staff')
    setAssignedWorkspace('inventory_staff')
    setModalOpen(true)
  }

  const openEditModal = (user: DemoUser) => {
    setEditingUser(user)
    setDisplayName(user.display_name)
    setAccessLevel(user.access_level)
    setAssignedWorkspace(user.assigned_workspace)
    setModalOpen(true)
  }

  const handleSave = async () => {
    if (!displayName.trim()) {
      setError('Display name is required.')
      return
    }
    setSaving(true)
    setError(null)
    try {
      if (editingUser) {
        await demoUsersApi.update(
          editingUser.id,
          {
            display_name: displayName.trim(),
            access_level: accessLevel,
            assigned_workspace: assignedWorkspace,
          },
          activeWorkspace,
        )
      } else {
        await demoUsersApi.create(
          {
            display_name: displayName.trim(),
            access_level: accessLevel,
            assigned_workspace: assignedWorkspace,
          },
          activeWorkspace,
        )
      }
      setModalOpen(false)
      await loadUsers()
    } catch (err) {
      setError(formatApiError(err))
    } finally {
      setSaving(false)
    }
  }

  const handleToggleStatus = async (user: DemoUser) => {
    setBusyId(user.id)
    setError(null)
    try {
      await demoUsersApi.updateStatus(user.id, !user.is_active, activeWorkspace)
      await loadUsers()
    } catch (err) {
      setError(formatApiError(err))
    } finally {
      setBusyId(null)
    }
  }

  const handleRemove = async (user: DemoUser) => {
    setBusyId(user.id)
    setError(null)
    try {
      await demoUsersApi.remove(user.id, activeWorkspace)
      await loadUsers()
    } catch (err) {
      setError(formatApiError(err))
    } finally {
      setBusyId(null)
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="User Management"
        description="Persistent demonstration user directory and workspace authorization (Store Manager workspace only)."
        breadcrumbs={[
          { label: 'Dashboard', to: '/dashboard' },
          { label: 'System', to: '/dashboard' },
          { label: 'User Management' },
        ]}
        actions={
          <div className="flex items-center gap-2">
            <StatusBadge variant="info">Demo Authorization</StatusBadge>
            <Button size="sm" variant="outline" onClick={() => void loadUsers()} disabled={loading}>
              <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} />
              Refresh
            </Button>
            {isStoreManager && (
              <Button size="sm" onClick={openCreateModal}>
                <UserPlus className="h-4 w-4" />
                Create User
              </Button>
            )}
          </div>
        }
      />

      {error && (
        <div className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">
          {error}
        </div>
      )}

      <Card>
        <CardHeader>
          <CardTitle>Demo User Directory ({users.length})</CardTitle>
          <CardDescription>
            Demonstration-level authorization only (not real passwords or cryptographic authentication). All mutations are audited in SYS-02.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {loading && users.length === 0 ? (
            <p className="text-sm text-slate-500">Loading demo users...</p>
          ) : users.length === 0 ? (
            <EmptyState
              icon={<Users className="h-5 w-5" />}
              title="No demo users found"
              description="Create a demonstration user to assign workspace access."
            />
          ) : (
            <div className="overflow-x-auto rounded-md border border-slate-200">
              <table className="min-w-full divide-y divide-slate-200 text-xs">
                <thead className="bg-slate-50 text-left font-semibold text-slate-600">
                  <tr>
                    <th className="px-3 py-2">Display Name</th>
                    <th className="px-3 py-2">User Key</th>
                    <th className="px-3 py-2">Access Level</th>
                    <th className="px-3 py-2">Assigned Workspace</th>
                    <th className="px-3 py-2">Status</th>
                    {isStoreManager && <th className="px-3 py-2 text-right">Actions</th>}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 bg-white text-slate-700">
                  {users.map((u) => (
                    <tr key={u.id}>
                      <td className="px-3 py-2 font-medium text-slate-900">{u.display_name}</td>
                      <td className="px-3 py-2 font-mono text-slate-500">{u.user_key}</td>
                      <td className="px-3 py-2">{u.access_level}</td>
                      <td className="px-3 py-2">{u.assigned_workspace}</td>
                      <td className="px-3 py-2">
                        <StatusBadge variant={u.is_active ? 'success' : 'neutral'}>
                          {u.is_active ? 'Active' : 'Inactive'}
                        </StatusBadge>
                      </td>
                      {isStoreManager && (
                        <td className="px-3 py-2 text-right">
                          <div className="inline-flex items-center gap-1.5">
                            <Button
                              type="button"
                              size="sm"
                              variant="outline"
                              disabled={busyId === u.id}
                              onClick={() => openEditModal(u)}
                            >
                              <Edit2 className="h-3.5 w-3.5" />
                              Edit
                            </Button>
                            <Button
                              type="button"
                              size="sm"
                              variant="outline"
                              disabled={busyId === u.id}
                              onClick={() => void handleToggleStatus(u)}
                            >
                              {u.is_active ? 'Deactivate' : 'Reactivate'}
                            </Button>
                            <Button
                              type="button"
                              size="sm"
                              variant="outline"
                              disabled={busyId === u.id}
                              onClick={() => void handleRemove(u)}
                            >
                              <Trash2 className="h-3.5 w-3.5 text-red-600" />
                              Remove
                            </Button>
                          </div>
                        </td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-sm">
            <ShieldCheck className="h-4 w-4 text-emerald-600" />
            Demonstration Authorization Notes
          </CardTitle>
        </CardHeader>
        <CardContent>
          <ul className="list-disc space-y-1.5 pl-5 text-xs text-slate-600">
            <li>This module provides demonstration-level workspace authorization without passwords, JWTs, or real-world identity verification.</li>
            <li>Backend routes validate `X-NEXORA-Demo-User` against active `demo_users` and reject mismatched/inactive selections with HTTP 403.</li>
            <li>The last active Store Manager cannot be deactivated, downgraded, or removed.</li>
          </ul>
        </CardContent>
      </Card>

      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editingUser ? `Edit Demo User: ${editingUser.display_name}` : 'Create Demo User'}
        description="Assign display name, access level, and workspace (demonstration authorization only)."
        footer={
          <>
            <Button variant="secondary" onClick={() => setModalOpen(false)} disabled={saving}>
              Cancel
            </Button>
            <Button onClick={() => void handleSave()} disabled={saving}>
              {saving ? 'Saving...' : editingUser ? 'Save Changes' : 'Create User'}
            </Button>
          </>
        }
      >
        <div className="space-y-3">
          <Input
            label="Display Name"
            placeholder="e.g. Regional Warehouse Lead"
            value={displayName}
            onChange={(e) => setDisplayName(e.target.value)}
          />
          <div>
            <label htmlFor="demo-access-level" className="block text-xs font-medium text-slate-700">
              Access Level
            </label>
            <select
              id="demo-access-level"
              value={accessLevel}
              onChange={(e) => {
                const next = e.target.value as WorkspaceId
                setAccessLevel(next)
                setAssignedWorkspace(next)
              }}
              className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-sm"
            >
              {WORKSPACES.map((w) => (
                <option key={w.id} value={w.id}>
                  {w.label}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="demo-assigned-ws" className="block text-xs font-medium text-slate-700">
              Assigned Workspace
            </label>
            <select
              id="demo-assigned-ws"
              value={assignedWorkspace}
              onChange={(e) => setAssignedWorkspace(e.target.value as WorkspaceId)}
              className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-sm"
            >
              {WORKSPACES.map((w) => (
                <option key={w.id} value={w.id}>
                  {w.label}
                </option>
              ))}
            </select>
          </div>
        </div>
      </Modal>
    </div>
  )
}
