import { apiClient } from '@/services/api/client'
import type { WorkspaceId } from '@/types/workspace'

export interface DemoUser {
  id: number
  user_key: string
  display_name: string
  access_level: WorkspaceId
  assigned_workspace: WorkspaceId
  is_active: boolean
  created_at: string
  updated_at: string
}

export interface DemoUserListResponse {
  items: DemoUser[]
  total: number
}

export interface DemoUserCreatePayload {
  display_name: string
  access_level: WorkspaceId
  assigned_workspace?: WorkspaceId
  user_key?: string
}

export interface DemoUserUpdatePayload {
  display_name?: string
  access_level?: WorkspaceId
  assigned_workspace?: WorkspaceId
}

function wsHeaders(workspace: WorkspaceId) {
  return { 'X-NEXORA-Workspace': workspace }
}

export const demoUsersApi = {
  list(activeOnly = false): Promise<DemoUserListResponse> {
    const qs = activeOnly ? '?active_only=true' : ''
    return apiClient.get<DemoUserListResponse>(`/api/v1/demo-users${qs}`)
  },
  create(payload: DemoUserCreatePayload, workspace: WorkspaceId): Promise<DemoUser> {
    return apiClient.post<DemoUser>('/api/v1/demo-users', payload, {
      headers: wsHeaders(workspace),
    })
  },
  update(userId: number, payload: DemoUserUpdatePayload, workspace: WorkspaceId): Promise<DemoUser> {
    return apiClient.patch<DemoUser>(`/api/v1/demo-users/${userId}`, payload, {
      headers: wsHeaders(workspace),
    })
  },
  updateStatus(userId: number, isActive: boolean, workspace: WorkspaceId): Promise<DemoUser> {
    return apiClient.patch<DemoUser>(
      `/api/v1/demo-users/${userId}/status`,
      { is_active: isActive },
      { headers: wsHeaders(workspace) }
    )
  },
  remove(userId: number, workspace: WorkspaceId): Promise<void> {
    return apiClient.delete<void>(`/api/v1/demo-users/${userId}`, {
      headers: wsHeaders(workspace),
    })
  },
}
