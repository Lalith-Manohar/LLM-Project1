/**
 * Application bootstrap entrypoint.
 * Mounts ThemeProvider, WorkspaceProvider, BrowserRouter, and AppRouter inside React.StrictMode.
 */
import React from 'react'
import ReactDOM from 'react-dom/client'
import { AppProviders } from '@/app/providers/AppProviders'
import { AppRouter } from '@/app/router/AppRouter'
import '@/styles/globals.css'

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <AppProviders>
      <AppRouter />
    </AppProviders>
  </React.StrictMode>
)
