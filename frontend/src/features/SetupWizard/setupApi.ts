import { apiClient } from '@/services/api/client'

export interface SetupStatusResponse {
  configured: boolean
  db_reachable: boolean
  database_exists: boolean
  schema_ready: boolean
  needs_setup: boolean
  host: string
  port: number
  user: string
  database_name: string
  current_revision: string | null
  head_revision: string | null
  table_count: number
  message: string
}

export interface MySQLCredentialsPayload {
  host: string
  port: number
  user: string
  password: string
  database_name: string
}

export interface TestConnectionResponse {
  reachable: boolean
  server_version: string | null
  meets_min_version: boolean
  database_exists: boolean
  message: string
}

export interface CreateDatabaseResponse {
  created: boolean
  already_existed: boolean
  database_name: string
  message: string
}

export interface MigrateDatabaseResponse {
  migrated: boolean
  current_revision: string | null
  head_revision: string | null
  table_count: number
  message: string
}

export interface VerifyDatabaseResponse {
  verified: boolean
  table_count: number
  current_revision: string | null
  head_revision: string | null
  missing_core_tables: string[]
  message: string
}

export const setupApi = {
  getStatus() {
    return apiClient.get<SetupStatusResponse>('/api/v1/setup/status')
  },
  testConnection(payload: MySQLCredentialsPayload) {
    return apiClient.post<TestConnectionResponse>('/api/v1/setup/test-connection', payload)
  },
  createDatabase(payload: MySQLCredentialsPayload & { confirm_create: boolean }) {
    return apiClient.post<CreateDatabaseResponse>('/api/v1/setup/create-database', payload)
  },
  configure(payload: MySQLCredentialsPayload) {
    return apiClient.post<{ configured: boolean; database_name: string; message: string }>(
      '/api/v1/setup/configure',
      payload
    )
  },
  migrate() {
    return apiClient.post<MigrateDatabaseResponse>('/api/v1/setup/migrate', {})
  },
  verify() {
    return apiClient.post<VerifyDatabaseResponse>('/api/v1/setup/verify', {})
  },
}
