import type { ReactNode } from 'react'
import { BrowserRouter } from 'react-router-dom'
import { ThemeProvider } from '@/contexts/ThemeContext'
import { WorkspaceProvider } from '@/contexts/WorkspaceContext'

interface AppProvidersProps {
  children: ReactNode
}

/**
 * Root React provider composition: Theme (light/dark) -> Workspace/Demo-User provenance -> Router.
 */
export function AppProviders({ children }: AppProvidersProps) {
  return (
    <ThemeProvider>
      <WorkspaceProvider>
        <BrowserRouter>{children}</BrowserRouter>
      </WorkspaceProvider>
    </ThemeProvider>
  )
}
