import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { Plus } from 'lucide-react'
import {
  Button,
  Card,
  CardContent,
  ConfirmDialog,
  ErrorState,
  Input,
  Modal,
  Select,
  StatusBadge,
  Table,
  type TableColumn,
} from '@/components/shared'
import type { WorkspaceId } from '@/types/workspace'
import {
  createCategory,
  formatM01ApiError,
  listCategories,
  updateCategory,
  updateCategoryStatus,
} from '../services/m01Api'
import type { Category } from '../types'

interface CategorySectionProps {
  workspace: WorkspaceId
  canManage: boolean
  onCategoriesChanged: () => void
}

export function CategorySection({
  workspace,
  canManage,
  onCategoriesChanged,
}: CategorySectionProps) {
  const [items, setItems] = useState<Category[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [totalPages, setTotalPages] = useState(1)
  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const [formOpen, setFormOpen] = useState(false)
  const [editing, setEditing] = useState<Category | null>(null)
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [saving, setSaving] = useState(false)
  const [formError, setFormError] = useState<string | null>(null)

  const [statusTarget, setStatusTarget] = useState<Category | null>(null)
  const [statusSaving, setStatusSaving] = useState(false)
  const [actionError, setActionError] = useState<string | null>(null)

  const loadCategories = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await listCategories(
        {
          page,
          page_size: 15,
          search: search || undefined,
          is_active:
            statusFilter === 'active'
              ? true
              : statusFilter === 'inactive'
                ? false
                : undefined,
        },
        workspace
      )
      setItems(res.items)
      setTotal(res.total)
      setTotalPages(res.total_pages)
    } catch (err) {
      setError(formatM01ApiError(err).message)
    } finally {
      setLoading(false)
    }
  }, [page, search, statusFilter, workspace])

  useEffect(() => {
    void loadCategories()
  }, [loadCategories])

  const openCreate = () => {
    setEditing(null)
    setName('')
    setDescription('')
    setFormError(null)
    setFormOpen(true)
  }

  const openEdit = (cat: Category) => {
    setEditing(cat)
    setName(cat.name)
    setDescription(cat.description ?? '')
    setFormError(null)
    setFormOpen(true)
  }

  const handleSave = async (e: FormEvent) => {
    e.preventDefault()
    if (!name.trim()) {
      setFormError('Category name is required.')
      return
    }
    setSaving(true)
    setFormError(null)
    try {
      if (editing) {
        await updateCategory(
          editing.id,
          {
            name: name.trim(),
            description: description.trim() || null,
            selected_workspace: workspace,
            action_source: 'UI',
          },
          workspace
        )
      } else {
        await createCategory(
          {
            name: name.trim(),
            description: description.trim() || null,
            selected_workspace: workspace,
            action_source: 'UI',
          },
          workspace
        )
      }
      setFormOpen(false)
      onCategoriesChanged()
      await loadCategories()
    } catch (err) {
      setFormError(formatM01ApiError(err).message)
    } finally {
      setSaving(false)
    }
  }

  const handleToggleStatus = async () => {
    if (!statusTarget) return
    setStatusSaving(true)
    setActionError(null)
    try {
      await updateCategoryStatus(
        statusTarget.id,
        {
          is_active: !statusTarget.is_active,
          selected_workspace: workspace,
          action_source: 'UI',
        },
        workspace
      )
      setStatusTarget(null)
      onCategoriesChanged()
      await loadCategories()
    } catch (err) {
      setActionError(formatM01ApiError(err).message)
      setStatusTarget(null)
    } finally {
      setStatusSaving(false)
    }
  }

  const columns: TableColumn<Category>[] = [
    { key: 'name', header: 'Name', render: (c) => <span className="font-medium">{c.name}</span> },
    { key: 'description', header: 'Description', render: (c) => c.description || '—' },
    {
      key: 'status',
      header: 'Status',
      render: (c) => (
        <StatusBadge variant={c.is_active ? 'success' : 'neutral'}>
          {c.is_active ? 'Active' : 'Inactive'}
        </StatusBadge>
      ),
    },
    ...(canManage
      ? [
          {
            key: 'actions',
            header: 'Actions',
            render: (c: Category) => (
              <div className="flex items-center gap-2">
                <Button variant="outline" size="sm" onClick={() => openEdit(c)}>
                  Edit
                </Button>
                <Button variant="outline" size="sm" onClick={() => setStatusTarget(c)}>
                  {c.is_active ? 'Deactivate' : 'Activate'}
                </Button>
              </div>
            ),
          },
        ]
      : []),
  ]

  return (
    <div className="space-y-4">
      <Card>
        <CardContent className="flex flex-wrap items-end justify-between gap-3">
          <div className="flex flex-wrap items-end gap-3">
            <Input
              label="Search Categories"
              placeholder="Category name..."
              value={search}
              onChange={(e) => {
                setSearch(e.target.value)
                setPage(1)
              }}
            />
            <Select
              label="Status"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value)
                setPage(1)
              }}
              placeholder="All Statuses"
              options={[
                { value: 'active', label: 'Active' },
                { value: 'inactive', label: 'Inactive' },
              ]}
            />
          </div>
          {canManage && (
            <Button size="sm" onClick={openCreate}>
              <Plus className="h-4 w-4" />
              Create Category
            </Button>
          )}
        </CardContent>
      </Card>

      {actionError && <ErrorState message={actionError} />}

      {error ? (
        <ErrorState message={error} onRetry={loadCategories} />
      ) : (
        <Table
          columns={columns}
          data={items}
          getRowKey={(c) => c.id}
          loading={loading}
          emptyTitle="No categories found"
          emptyDescription="No product categories match your current filter."
        />
      )}

      <div className="flex items-center justify-between text-xs text-slate-500 dark:text-slate-400">
        <span>
          Total: {total} categories (Page {page} of {Math.max(1, totalPages)})
        </span>
        <div className="flex items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            disabled={page <= 1 || loading}
            onClick={() => setPage((p) => p - 1)}
          >
            Previous
          </Button>
          <Button
            variant="outline"
            size="sm"
            disabled={page >= totalPages || loading}
            onClick={() => setPage((p) => p + 1)}
          >
            Next
          </Button>
        </div>
      </div>

      <Modal
        open={formOpen}
        onClose={() => setFormOpen(false)}
        title={editing ? `Edit Category — ${editing.name}` : 'Create Category'}
        footer={
          <>
            <Button variant="outline" onClick={() => setFormOpen(false)} disabled={saving}>
              Cancel
            </Button>
            <Button type="submit" form="m01-category-form" loading={saving}>
              {editing ? 'Save Changes' : 'Create Category'}
            </Button>
          </>
        }
      >
        <form id="m01-category-form" onSubmit={handleSave} className="space-y-4">
          {formError && (
            <div
              role="alert"
              className="rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700 dark:border-rose-900/60 dark:bg-rose-950/40 dark:text-rose-300"
            >
              {formError}
            </div>
          )}
          <Input
            label="Category Name *"
            value={name}
            onChange={(e) => setName(e.target.value)}
            maxLength={100}
            disabled={saving}
          />
          <Input
            label="Description"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            maxLength={255}
            disabled={saving}
          />
        </form>
      </Modal>

      <ConfirmDialog
        open={statusTarget !== null}
        onClose={() => setStatusTarget(null)}
        onConfirm={handleToggleStatus}
        title={statusTarget?.is_active ? 'Deactivate Category?' : 'Activate Category?'}
        message={`Confirm ${statusTarget?.is_active ? 'deactivating' : 'activating'} category "${statusTarget?.name}".`}
        confirmLabel={statusTarget?.is_active ? 'Deactivate' : 'Activate'}
        danger={Boolean(statusTarget?.is_active)}
        loading={statusSaving}
      />
    </div>
  )
}
