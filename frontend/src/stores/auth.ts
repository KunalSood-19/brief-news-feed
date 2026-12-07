import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { authApi, type RegisterPayload } from '@/api/auth'
import { mediaApi } from '@/api/media'
import { refreshSession } from '@/api/client'
import { usersApi, type UpdateProfilePayload } from '@/api/users'
import { getAccessToken, setAccessToken } from '@/api/token'
import type {
  AccountInfo,
  AuthResponse,
  ProfileMeta,
  RegisterResult,
  SessionInfo,
  UserSummary,
} from '@/types'

export const useAuthStore = defineStore('auth', () => {
  const user = ref<UserSummary | null>(null)
  const account = ref<AccountInfo | null>(null)
  const profile = ref<ProfileMeta | null>(null)
  const sessions = ref<SessionInfo[]>([])
  const tokenPresent = ref(Boolean(getAccessToken()))
  const bootstrapped = ref(false)
  const loading = ref(false)
  const error = ref<string | null>(null)

  const isAuthenticated = computed(() => tokenPresent.value && Boolean(user.value))
  const isModerator = computed(
    () => user.value?.role === 'MODERATOR' || user.value?.role === 'ADMIN',
  )

  function applyAuth(data: AuthResponse) {
    setAccessToken(data.access_token)
    tokenPresent.value = true
    user.value = data.user
  }

  async function loadAccount() {
    try {
      account.value = await authApi.me()
    } catch {
      account.value = null
    }
  }

  async function loadProfile() {
    try {
      profile.value = await usersApi.me()
    } catch {
      profile.value = null
    }
  }

  async function bootstrap() {
    if (bootstrapped.value) return
    if (!getAccessToken()) {
      const refreshed = await refreshSession()
      if (refreshed) {
        applyAuth(refreshed)
        await Promise.all([loadAccount(), loadProfile()])
      }
    } else {
      tokenPresent.value = true
    }
    bootstrapped.value = true
  }

  async function login(identifier: string, password: string) {
    loading.value = true
    error.value = null
    try {
      const data = await authApi.login(identifier, password)
      applyAuth(data)
      await Promise.all([loadAccount(), loadProfile()])
      return true
    } catch (err) {
      error.value = (err as Error).message
      throw err
    } finally {
      loading.value = false
    }
  }

  async function register(payload: RegisterPayload): Promise<RegisterResult> {
    loading.value = true
    error.value = null
    try {
      const data = await authApi.register(payload)
      if (data.status === 'authenticated' && data.access_token && data.user) {
        applyAuth({
          access_token: data.access_token,
          token_type: data.token_type,
          expires_in: data.expires_in ?? 0,
          user: data.user,
        })
        await Promise.all([loadAccount(), loadProfile()])
      } else {
        clearLocal()
      }
      return data
    } catch (err) {
      error.value = (err as Error).message
      throw err
    } finally {
      loading.value = false
    }
  }

  async function verifyEmail(token: string) {
    loading.value = true
    error.value = null
    try {
      const data = await authApi.verifyEmail(token)
      applyAuth(data)
      await Promise.all([loadAccount(), loadProfile()])
      return true
    } catch (err) {
      error.value = (err as Error).message
      throw err
    } finally {
      loading.value = false
    }
  }

  async function resendVerification(email: string) {
    await authApi.resendVerification(email)
  }

  async function forgotPassword(email: string) {
    await authApi.forgotPassword(email)
  }

  async function resetPassword(token: string, password: string) {
    await authApi.resetPassword(token, password)
  }

  function clearLocal() {
    setAccessToken(null)
    tokenPresent.value = false
    user.value = null
    account.value = null
    profile.value = null
    sessions.value = []
  }

  async function logout() {
    try {
      await authApi.logout()
    } catch {
      // The local session is cleared even if the server is unreachable.
    }
    clearLocal()
  }

  async function logoutAll() {
    try {
      await authApi.logoutAll()
    } finally {
      clearLocal()
    }
  }

  async function loadSessions() {
    sessions.value = await authApi.sessions()
    return sessions.value
  }

  async function revokeSession(tokenId: number) {
    await authApi.revokeSession(tokenId)
    await loadSessions()
  }

  async function updateProfile(payload: UpdateProfilePayload) {
    profile.value = await usersApi.updateMe(payload)
    return profile.value
  }

  async function uploadAvatar(file: File) {
    const media = await mediaApi.upload(file, 'AVATAR')
    return updateProfile({ profile_image_id: media.media_id })
  }

  return {
    user,
    account,
    profile,
    sessions,
    tokenPresent,
    bootstrapped,
    loading,
    error,
    isAuthenticated,
    isModerator,
    bootstrap,
    login,
    register,
    verifyEmail,
    resendVerification,
    forgotPassword,
    resetPassword,
    logout,
    logoutAll,
    clearLocal,
    loadAccount,
    loadProfile,
    loadSessions,
    revokeSession,
    updateProfile,
    uploadAvatar,
  }
})
