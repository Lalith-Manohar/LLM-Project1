import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ApiError } from '@/services/api/client'
import { setupApi, type MySQLCredentialsPayload } from './setupApi'

interface SetupWizardPageProps {
  onSetupComplete?: () => void
}

function errMsg(err: unknown): string {
  if (err instanceof ApiError) {
    if (typeof err.detail === 'string' && err.detail) return err.detail
    return err.message
  }
  return err instanceof Error ? err.message : 'Unexpected setup error.'
}

export function SetupWizardPage({ onSetupComplete }: SetupWizardPageProps) {
  const navigate = useNavigate()
  const [host, setHost] = useState('localhost')
  const [port, setPort] = useState('3306')
  const [user, setUser] = useState('root')
  const [password, setPassword] = useState('')
  const [databaseName, setDatabaseName] = useState('nexora_db')
  const [showPassword, setShowPassword] = useState(false)
  const [confirmCreate, setConfirmCreate] = useState(false)

  const [busy, setBusy] = useState(false)
  const [statusMsg, setStatusMsg] = useState<string | null>(null)
  const [errorMsg, setErrorMsg] = useState<string | null>(null)
  const [connOk, setConnOk] = useState(false)
  const [dbExists, setDbExists] = useState(false)
  const [configuredOk, setConfiguredOk] = useState(false)
  const [migratedOk, setMigratedOk] = useState(false)
  const [verifiedOk, setVerifiedOk] = useState(false)

  const payload = (): MySQLCredentialsPayload => ({
    host: host.trim() || 'localhost',
    port: Number(port) || 3306,
    user: user.trim() || 'root',
    password,
    database_name: databaseName.trim() || 'nexora',
  })

  const runStep = async (fn: () => Promise<void>) => {
    setBusy(true)
    setErrorMsg(null)
    try {
      await fn()
    } catch (err) {
      setErrorMsg(errMsg(err))
    } finally {
      setBusy(false)
    }
  }

  const handleTest = () =>
    runStep(async () => {
      const res = await setupApi.testConnection(payload())
      if (!res.reachable || !res.meets_min_version) {
        setConnOk(false)
        setErrorMsg(res.message)
        return
      }
      setConnOk(true)
      setDbExists(res.database_exists)
      setStatusMsg(`${res.message} ${res.database_exists ? 'Database exists.' : 'Database does not exist yet.'}`)
    })

  const handleCreateDb = () =>
    runStep(async () => {
      const res = await setupApi.createDatabase({ ...payload(), confirm_create: confirmCreate })
      setDbExists(true)
      setStatusMsg(res.message)
    })

  const handleConfigure = () =>
    runStep(async () => {
      const res = await setupApi.configure(payload())
      setConfiguredOk(res.configured)
      setStatusMsg(res.message)
    })

  const handleMigrate = () =>
    runStep(async () => {
      const res = await setupApi.migrate()
      setMigratedOk(res.migrated)
      setVerifiedOk(res.migrated)
      setStatusMsg(res.message)
    })

  const handleVerify = () =>
    runStep(async () => {
      const res = await setupApi.verify()
      setVerifiedOk(res.verified)
      if (!res.verified) setErrorMsg(res.message)
      else setStatusMsg(res.message)
    })

  const handleLaunch = () => {
    onSetupComplete?.()
    navigate('/', { replace: true })
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4 py-10">
      <div className="w-full max-w-xl rounded-xl border border-slate-200 bg-white p-6 shadow-sm space-y-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h1 className="text-xl font-bold text-slate-900">NEXORA — First-Time MySQL Setup</h1>
            <p className="mt-1 text-sm text-slate-600">
              Configure your local MySQL 8.0.16+ connection, create the schema if needed, and run Alembic migrations.
            </p>
          </div>
          <button
            type="button"
            onClick={() => navigate('/dashboard')}
            className="rounded border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            Back to Dashboard
          </button>
        </div>

        {errorMsg && <div className="rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">{errorMsg}</div>}
        {statusMsg && <div className="rounded border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800">{statusMsg}</div>}

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <label className="text-xs font-medium text-slate-700">
            Host
            <input value={host} onChange={(e) => setHost(e.target.value)} className="mt-1 w-full rounded border px-2.5 py-1.5 text-sm" />
          </label>
          <label className="text-xs font-medium text-slate-700">
            Port
            <input type="number" value={port} onChange={(e) => setPort(e.target.value)} className="mt-1 w-full rounded border px-2.5 py-1.5 text-sm" />
          </label>
          <label className="text-xs font-medium text-slate-700">
            Username
            <input value={user} onChange={(e) => setUser(e.target.value)} className="mt-1 w-full rounded border px-2.5 py-1.5 text-sm" />
          </label>
          <label className="text-xs font-medium text-slate-700">
            Database Name
            <input value={databaseName} onChange={(e) => setDatabaseName(e.target.value)} className="mt-1 w-full rounded border px-2.5 py-1.5 text-sm" />
          </label>
          <label className="text-xs font-medium text-slate-700 sm:col-span-2">
            Password
            <div className="mt-1 flex gap-2">
              <input
                type={showPassword ? 'text' : 'password'}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                autoComplete="new-password"
                className="w-full rounded border px-2.5 py-1.5 text-sm"
              />
              <button
                type="button"
                onClick={() => setShowPassword((prev) => !prev)}
                className="rounded border px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                {showPassword ? 'Hide' : 'Show'}
              </button>
            </div>
          </label>
        </div>

        <label className="flex items-center gap-2 text-xs text-slate-700">
          <input type="checkbox" checked={confirmCreate} onChange={(e) => setConfirmCreate(e.target.checked)} />
          I confirm creating a new MySQL database if &ldquo;{databaseName || 'nexora_db'}&rdquo; does not exist.
        </label>

        <div className="flex flex-wrap gap-2">
          <button type="button" disabled={busy} onClick={() => void handleTest()} className="rounded bg-slate-900 px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50">
            1. Test Connection
          </button>
          <button type="button" disabled={busy || !connOk || dbExists || !confirmCreate} onClick={() => void handleCreateDb()} className="rounded border px-3 py-1.5 text-xs font-medium disabled:opacity-50">
            2. Create Database
          </button>
          <button type="button" disabled={busy || !connOk || !dbExists} onClick={() => void handleConfigure()} className="rounded border px-3 py-1.5 text-xs font-medium disabled:opacity-50">
            3. Configure Database
          </button>
          <button type="button" disabled={busy || !configuredOk} onClick={() => void handleMigrate()} className="rounded border px-3 py-1.5 text-xs font-medium disabled:opacity-50">
            4. Run Migrations
          </button>
          <button type="button" disabled={busy || !migratedOk} onClick={() => void handleVerify()} className="rounded border px-3 py-1.5 text-xs font-medium disabled:opacity-50">
            5. Verify Database
          </button>
          <button type="button" disabled={busy || !verifiedOk} onClick={handleLaunch} className="rounded bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50">
            Launch NEXORA
          </button>
        </div>
      </div>
    </div>
  )
}
