import { useCallback, useEffect, useState, type FormEvent } from 'react'
import {
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  ErrorState,
  Input,
  LoadingSpinner,
} from '@/components/shared'
import type { WorkspaceId } from '@/types/workspace'
import {
  formatM11ApiError,
  getProcurementSettings,
  updateProcurementSettings,
} from '../services/m11Api'

interface ProcurementSettingsPanelProps {
  workspace: WorkspaceId
}

export function ProcurementSettingsPanel({ workspace }: ProcurementSettingsPanelProps) {
  const isStoreManager = workspace === 'store_manager'

  const [tier1Limit, setTier1Limit] = useState('')
  const [splitWindowDays, setSplitWindowDays] = useState('')
  const [splitCountThreshold, setSplitCountThreshold] = useState('')
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [saveError, setSaveError] = useState<string | null>(null)
  const [saveSuccess, setSaveSuccess] = useState<string | null>(null)

  const loadSettings = useCallback(async () => {
    setLoading(true)
    setLoadError(null)
    try {
      const cfg = await getProcurementSettings(workspace)
      setTier1Limit(cfg.po_tier1_approval_limit)
      setSplitWindowDays(String(cfg.po_split_window_days))
      setSplitCountThreshold(String(cfg.po_split_count_threshold))
    } catch (err) {
      setLoadError(formatM11ApiError(err).message)
    } finally {
      setLoading(false)
    }
  }, [workspace])

  useEffect(() => {
    void loadSettings()
  }, [loadSettings])

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    setSaveError(null)
    setSaveSuccess(null)

    const limitNum = Number(tier1Limit)
    const windowNum = Number(splitWindowDays)
    const thresholdNum = Number(splitCountThreshold)

    if (!Number.isFinite(limitNum) || limitNum <= 0) {
      setSaveError('Tier 1 Approval Limit must be greater than 0.')
      return
    }
    if (!Number.isInteger(windowNum) || windowNum < 1 || windowNum > 90) {
      setSaveError('Split Window Days must be an integer between 1 and 90.')
      return
    }
    if (!Number.isInteger(thresholdNum) || thresholdNum < 2 || thresholdNum > 100) {
      setSaveError('Split Count Threshold must be an integer between 2 and 100.')
      return
    }

    setSaving(true)
    try {
      const updated = await updateProcurementSettings(
        {
          po_tier1_approval_limit: tier1Limit.trim(),
          po_split_window_days: windowNum,
          po_split_count_threshold: thresholdNum,
        },
        workspace
      )
      setTier1Limit(updated.po_tier1_approval_limit)
      setSplitWindowDays(String(updated.po_split_window_days))
      setSplitCountThreshold(String(updated.po_split_count_threshold))
      setSaveSuccess('Procurement governance settings updated.')
    } catch (err) {
      setSaveError(formatM11ApiError(err).message)
    } finally {
      setSaving(false)
    }
  }

  if (loading) {
    return (
      <div className="flex justify-center py-10">
        <LoadingSpinner label="Loading procurement governance settings..." />
      </div>
    )
  }

  if (loadError) {
    return <ErrorState message={loadError} onRetry={() => void loadSettings()} />
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>DDR-09 Procurement Governance Settings</CardTitle>
        <CardDescription>
          Configure Tier 1 Purchase Manager spending threshold and rolling split-PO escalation rules.
          Only Store Manager (Admin) may modify these settings.
        </CardDescription>
      </CardHeader>
      <CardContent>
        {!isStoreManager && (
          <div className="mb-4 rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-800 dark:bg-amber-950/30 dark:text-amber-200">
            Read-only view: switch to <strong>Store Manager (Admin)</strong> to update procurement
            governance settings.
          </div>
        )}

        {saveError && (
          <div className="mb-4 rounded-lg border border-red-300 bg-red-50 p-3 text-sm text-red-800 dark:border-red-800 dark:bg-red-950/30 dark:text-red-200">
            {saveError}
          </div>
        )}

        {saveSuccess && (
          <div className="mb-4 rounded-lg border border-emerald-300 bg-emerald-50 p-3 text-sm text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950/30 dark:text-emerald-200">
            {saveSuccess}
          </div>
        )}

        <form onSubmit={handleSubmit} className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <Input
            label="Tier 1 Approval Limit (INR)"
            aria-label="Tier 1 Approval Limit (INR)"
            value={tier1Limit}
            onChange={(e) => setTier1Limit(e.target.value)}
            disabled={!isStoreManager || saving}
          />
          <Input
            label="Split Window Days (1-90)"
            aria-label="Split Window Days (1-90)"
            type="number"
            min={1}
            max={90}
            value={splitWindowDays}
            onChange={(e) => setSplitWindowDays(e.target.value)}
            disabled={!isStoreManager || saving}
          />
          <Input
            label="Split Count Threshold (>= 2)"
            aria-label="Split Count Threshold (>= 2)"
            type="number"
            min={2}
            max={100}
            value={splitCountThreshold}
            onChange={(e) => setSplitCountThreshold(e.target.value)}
            disabled={!isStoreManager || saving}
          />
          <div className="sm:col-span-3 flex justify-end">
            <Button type="submit" disabled={!isStoreManager || saving}>
              {saving ? 'Saving...' : 'Save Settings'}
            </Button>
          </div>
        </form>
      </CardContent>
    </Card>
  )
}
