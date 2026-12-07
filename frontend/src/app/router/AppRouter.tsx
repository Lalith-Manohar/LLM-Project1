import { useEffect, useState } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import { SetupWizardPage } from '@/features/SetupWizard/SetupWizardPage'
import { setupApi } from '@/features/SetupWizard/setupApi'
import { DashboardPage } from '@/pages/Dashboard/DashboardPage'
import { WorkspaceSelectionPage } from '@/pages/WorkspaceSelection/WorkspaceSelectionPage'

/**
 * Strictly two primary application pages: "/" and "/dashboard" (plus consolidated tabs `/dashboard/tab/:tabId`),
 * along with the local "/setup" wizard when MySQL initialization is required.
 */
export function AppRouter() {
  const [needsSetup, setNeedsSetup] = useState(false)

  useEffect(() => {
    let active = true
    setupApi
      .getStatus()
      .then((res) => {
        if (active && res && res.needs_setup === true) {
          setNeedsSetup(true)
        }
      })
      .catch(() => {
        // Ignore offline/test mock errors so unit tests and health checks remain unaffected.
      })
    return () => {
      active = false
    }
  }, [])

  if (needsSetup) {
    return (
      <Routes>
        <Route path="/setup" element={<SetupWizardPage onSetupComplete={() => setNeedsSetup(false)} />} />
        <Route path="*" element={<SetupWizardPage onSetupComplete={() => setNeedsSetup(false)} />} />
      </Routes>
    )
  }

  return (
    <Routes>
      <Route path="/setup" element={<SetupWizardPage onSetupComplete={() => setNeedsSetup(false)} />} />
      <Route path="/" element={<WorkspaceSelectionPage />} />
      <Route path="/dashboard" element={<DashboardPage />} />
      <Route path="/dashboard/tab/:tabId" element={<DashboardPage />} />
      <Route path="/dashboard/:moduleId" element={<DashboardPage />} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
