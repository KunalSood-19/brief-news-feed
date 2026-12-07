import { api } from './client'
import type {
  AccountInfo,
  AuthResponse,
  RegisterResult,
  SessionInfo,
} from '@/types'

export interface RegisterPayload {
  email: string
  username: string
  display_name: string
  password: string
}

export const authApi = {
  async register(payload: RegisterPayload): Promise<RegisterResult> {
    const { data } = await api.post<RegisterResult>('/auth/register', payload)
    return data
  },

  async login(identifier: string, password: string): Promise<AuthResponse> {
    const { data } = await api.post<AuthResponse>('/auth/login', { identifier, password })
    return data
  },

  async verifyEmail(token: string): Promise<AuthResponse> {
    const { data } = await api.post<AuthResponse>('/auth/verify-email', { token })
    return data
  },

  async resendVerification(email: string): Promise<void> {
    await api.post('/auth/resend-verification', { email })
  },

  async forgotPassword(email: string): Promise<void> {
    await api.post('/auth/forgot-password', { email })
  },

  async resetPassword(token: string, password: string): Promise<void> {
    await api.post('/auth/reset-password', { token, password })
  },

  async logout(): Promise<void> {
    await api.post('/auth/logout', null, { headers: { 'X-Requested-With': 'brief' } })
  },

  async logoutAll(): Promise<void> {
    await api.post('/auth/logout-all')
  },

  async me(): Promise<AccountInfo> {
    const { data } = await api.get<AccountInfo>('/auth/me')
    return data
  },

  async sessions(): Promise<SessionInfo[]> {
    const { data } = await api.get<SessionInfo[]>('/auth/sessions')
    return data
  },

  async revokeSession(tokenId: number): Promise<void> {
    await api.delete(`/auth/sessions/${tokenId}`)
  },
}
