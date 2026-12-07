<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  Camera,
  Check,
  Loader2,
  LogOut,
  Monitor,
  Save,
  ShieldCheck,
  Trash2,
  UserCog,
} from 'lucide-vue-next'
import AppShell from '@/components/AppShell.vue'
import BaseModal from '@/components/BaseModal.vue'
import LoadingBlock from '@/components/LoadingBlock.vue'
import UserAvatar from '@/components/UserAvatar.vue'
import { useAuthStore } from '@/stores/auth'
import { useToastStore } from '@/stores/toast'
import { errorMessage, errorDetails } from '@/api/errors'
import { formatDate, timeAgo } from '@/utils/time'

const auth = useAuthStore()
const toast = useToastStore()
const router = useRouter()

const loading = ref(true)
const displayName = ref('')
const bio = ref('')
const savingProfile = ref(false)
const profileError = ref<string | null>(null)
const profileDetails = ref<string[]>([])

const avatarInput = ref<HTMLInputElement | null>(null)
const avatarBusy = ref(false)
const avatarError = ref<string | null>(null)

const sessionsLoading = ref(false)
const sessionsError = ref<string | null>(null)
const revoking = ref<number | null>(null)
const logoutAllOpen = ref(false)
const loggingOutAll = ref(false)

const avatarUrl = computed(() => auth.profile?.profile_image_url ?? null)
const display = computed(
  () => auth.profile?.display_name || auth.user?.username || 'Reader',
)
const dirty = computed(
  () =>
    auth.profile !== null &&
    (displayName.value.trim() !== auth.profile.display_name ||
      bio.value.trim() !== auth.profile.bio),
)

async function load() {
  loading.value = true
  try {
    if (!auth.profile) await auth.loadProfile()
    if (!auth.account) await auth.loadAccount()
    if (auth.profile) {
      displayName.value = auth.profile.display_name
      bio.value = auth.profile.bio
    }
    await loadSessions()
  } finally {
    loading.value = false
  }
}

async function loadSessions() {
  sessionsLoading.value = true
  sessionsError.value = null
  try {
    await auth.loadSessions()
  } catch (err) {
    sessionsError.value = errorMessage(err, 'Sessions could not be loaded.')
  } finally {
    sessionsLoading.value = false
  }
}

async function saveProfile() {
  if (!auth.profile || savingProfile.value) return
  savingProfile.value = true
  profileError.value = null
  profileDetails.value = []
  try {
    const payload: { display_name?: string; bio?: string } = {}
    if (displayName.value.trim() !== auth.profile.display_name) {
      payload.display_name = displayName.value.trim()
    }
    if (bio.value.trim() !== auth.profile.bio) {
      payload.bio = bio.value.trim()
    }
    await auth.updateProfile(payload)
    toast.success('Profile updated.')
  } catch (err) {
    profileError.value = errorMessage(err, 'Your profile could not be saved.')
    profileDetails.value = errorDetails(err)
  } finally {
    savingProfile.value = false
  }
}

async function onAvatarSelected(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  if (!file.type.startsWith('image/')) {
    avatarError.value = 'Choose a JPEG, PNG or WebP image.'
    return
  }
  if (file.size > 8 * 1024 * 1024) {
    avatarError.value = 'Images must be 8 MB or smaller.'
    return
  }
  avatarBusy.value = true
  avatarError.value = null
  try {
    await auth.uploadAvatar(file)
    toast.success('Profile photo updated.')
  } catch (err) {
    avatarError.value = errorMessage(err, 'The photo could not be uploaded.')
  } finally {
    avatarBusy.value = false
  }
}

async function revokeSession(tokenId: number) {
  if (revoking.value !== null) return
  revoking.value = tokenId
  try {
    await auth.revokeSession(tokenId)
    toast.success('Session signed out.')
  } catch (err) {
    toast.error(errorMessage(err, 'The session could not be revoked.'))
  } finally {
    revoking.value = null
  }
}

async function logoutAll() {
  loggingOutAll.value = true
  try {
    await auth.logoutAll()
    router.replace('/login')
  } finally {
    loggingOutAll.value = false
    logoutAllOpen.value = false
  }
}

onMounted(load)
</script>

<template>
  <AppShell>
    <div class="mx-auto max-w-3xl">
      <p class="eyebrow">Your account</p>
      <h1 class="mt-1 font-display text-3xl font-semibold tracking-tight">Settings</h1>
      <p class="mt-1.5 text-sm text-ink-600">
        Control how you appear and where you are signed in.
      </p>

      <LoadingBlock v-if="loading" :rows="2" label="Loading settings" />

      <div v-else class="mt-6 space-y-5">
        <section class="card p-5 sm:p-6" aria-labelledby="profile-heading">
          <div class="flex items-center gap-2">
            <UserCog class="h-5 w-5 text-ink-500" />
            <h2 id="profile-heading" class="font-display text-xl font-semibold">Profile</h2>
          </div>

          <div class="mt-5 flex flex-col gap-4 sm:flex-row sm:items-center">
            <div class="relative">
              <UserAvatar :name="display" :image-url="avatarUrl" size="xl" />
              <button
                type="button"
                class="absolute -bottom-1 -right-1 grid h-9 w-9 place-items-center rounded-full border border-ink-900/10 bg-paper-50 text-ink-700 shadow-sm transition hover:bg-paper-200"
                aria-label="Change profile photo"
                :disabled="avatarBusy"
                @click="avatarInput?.click()"
              >
                <Loader2 v-if="avatarBusy" class="h-4 w-4 animate-spin" />
                <Camera v-else class="h-4 w-4" />
              </button>
              <input
                ref="avatarInput"
                type="file"
                accept="image/jpeg,image/png,image/webp"
                class="sr-only"
                @change="onAvatarSelected"
              />
            </div>
            <div class="min-w-0 flex-1">
              <p class="text-sm font-semibold text-ink-900">Profile photo</p>
              <p class="mt-0.5 text-xs leading-5 text-ink-500">
                Square crop, converted to WebP. JPEG, PNG or WebP up to 8 MB.
              </p>
              <p v-if="avatarError" class="mt-1 text-xs text-accent-700" role="alert">
                {{ avatarError }}
              </p>
            </div>
          </div>

          <form class="mt-5 space-y-4" @submit.prevent="saveProfile">
            <div>
              <label for="display-name" class="label">Display name</label>
              <input
                id="display-name"
                v-model="displayName"
                type="text"
                maxlength="60"
                required
                class="field"
              />
            </div>
            <div>
              <label for="bio" class="label">Bio</label>
              <textarea
                id="bio"
                v-model="bio"
                rows="3"
                maxlength="280"
                class="field resize-none"
                placeholder="What do you read and write about?"
              />
              <p class="mt-1 text-right text-xs text-ink-500">{{ bio.length }}/280</p>
            </div>

            <div
              v-if="profileError"
              class="rounded-xl bg-accent-50 px-3.5 py-2.5 text-sm text-accent-700"
              role="alert"
            >
              <p>{{ profileError }}</p>
              <ul v-if="profileDetails.length" class="mt-1 list-inside list-disc text-xs">
                <li v-for="detail in profileDetails" :key="detail">{{ detail }}</li>
              </ul>
            </div>

            <div class="flex items-center justify-between gap-3">
              <p class="text-xs text-ink-500">Username is permanent: @{{ auth.user?.username }}</p>
              <button
                type="submit"
                class="btn-primary"
                :disabled="savingProfile || !dirty || !displayName.trim()"
              >
                <Loader2 v-if="savingProfile" class="h-4 w-4 animate-spin" />
                <Save v-else class="h-4 w-4" />
                {{ savingProfile ? 'Saving…' : 'Save changes' }}
              </button>
            </div>
          </form>
        </section>

        <section class="card p-5 sm:p-6" aria-labelledby="account-heading">
          <div class="flex items-center gap-2">
            <ShieldCheck class="h-5 w-5 text-ink-500" />
            <h2 id="account-heading" class="font-display text-xl font-semibold">Account</h2>
          </div>
          <dl class="mt-4 grid gap-3 text-sm sm:grid-cols-2">
            <div class="rounded-xl bg-paper-200/50 px-3.5 py-3">
              <dt class="text-xs uppercase tracking-[0.14em] text-ink-500">Email</dt>
              <dd class="mt-1 font-medium text-ink-900">{{ auth.account?.email }}</dd>
            </div>
            <div class="rounded-xl bg-paper-200/50 px-3.5 py-3">
              <dt class="text-xs uppercase tracking-[0.14em] text-ink-500">Username</dt>
              <dd class="mt-1 font-medium text-ink-900">@{{ auth.account?.username }}</dd>
            </div>
            <div class="rounded-xl bg-paper-200/50 px-3.5 py-3">
              <dt class="text-xs uppercase tracking-[0.14em] text-ink-500">Role</dt>
              <dd class="mt-1 flex items-center gap-1.5 font-medium text-ink-900">
                {{ auth.account?.role }}
                <ShieldCheck v-if="auth.isModerator" class="h-4 w-4 text-sage-600" />
              </dd>
            </div>
            <div class="rounded-xl bg-paper-200/50 px-3.5 py-3">
              <dt class="text-xs uppercase tracking-[0.14em] text-ink-500">Member since</dt>
              <dd class="mt-1 font-medium text-ink-900">
                {{ auth.account ? formatDate(auth.account.created_at) : '—' }}
              </dd>
            </div>
          </dl>
        </section>

        <section class="card p-5 sm:p-6" aria-labelledby="sessions-heading">
          <div class="flex items-center gap-2">
            <Monitor class="h-5 w-5 text-ink-500" />
            <h2 id="sessions-heading" class="font-display text-xl font-semibold">Active sessions</h2>
            <button
              type="button"
              class="btn-quiet ml-auto px-2.5 py-1.5 text-xs"
              :disabled="sessionsLoading"
              @click="loadSessions"
            >
              <Loader2 v-if="sessionsLoading" class="h-3.5 w-3.5 animate-spin" />
              Refresh
            </button>
          </div>
          <p class="mt-1 text-sm text-ink-600">
            Each session is a refresh token. Revoke anything you do not recognise.
          </p>

          <p v-if="sessionsError" class="mt-3 rounded-xl bg-accent-50 px-3 py-2 text-sm text-accent-700" role="alert">
            {{ sessionsError }}
          </p>

          <div v-else-if="sessionsLoading && auth.sessions.length === 0" class="mt-4 space-y-2">
            <div v-for="n in 2" :key="n" class="h-14 animate-pulse rounded-xl bg-paper-200/70" />
          </div>

          <ul v-else class="mt-4 divide-y divide-ink-900/10">
            <li
              v-for="session in auth.sessions"
              :key="session.token_id"
              class="flex items-center gap-3 py-3"
            >
              <span class="grid h-9 w-9 place-items-center rounded-xl bg-paper-200/70 text-ink-600">
                <Monitor class="h-4 w-4" />
              </span>
              <div class="min-w-0 flex-1">
                <p class="flex items-center gap-2 text-sm font-medium text-ink-900">
                  {{ session.user_agent || 'Unknown device' }}
                  <span v-if="session.current" class="chip border-sage-500/30 bg-sage-100 text-sage-600">
                    <Check class="h-3 w-3" /> This session
                  </span>
                </p>
                <p class="text-xs text-ink-500">
                  Signed in {{ timeAgo(session.created_at) }} · expires
                  {{ formatDate(session.expires_at) }}
                </p>
              </div>
              <button
                type="button"
                class="btn-quiet px-2.5 py-1.5 text-xs text-accent-700 hover:bg-accent-50"
                :disabled="revoking !== null"
                @click="revokeSession(session.token_id)"
              >
                <Loader2
                  v-if="revoking === session.token_id"
                  class="h-3.5 w-3.5 animate-spin"
                />
                <Trash2 v-else class="h-3.5 w-3.5" />
                Revoke
              </button>
            </li>
          </ul>
        </section>

        <section class="card border-accent-500/20 p-5 sm:p-6" aria-labelledby="security-heading">
          <h2 id="security-heading" class="font-display text-xl font-semibold">Sign out everywhere</h2>
          <p class="mt-1 text-sm leading-6 text-ink-600">
            Revoke every refresh token, including this device. You will need to sign in again.
          </p>
          <button type="button" class="btn-ghost mt-3 text-accent-700" @click="logoutAllOpen = true">
            <LogOut class="h-4 w-4" /> Sign out all sessions
          </button>
        </section>
      </div>
    </div>

    <BaseModal
      :open="logoutAllOpen"
      title="Sign out everywhere?"
      description="Every session, on every device, will be revoked immediately."
      width="sm"
      @close="logoutAllOpen = false"
    >
      <div class="flex justify-end gap-2">
        <button type="button" class="btn-ghost" @click="logoutAllOpen = false">Cancel</button>
        <button type="button" class="btn-accent" :disabled="loggingOutAll" @click="logoutAll">
          <Loader2 v-if="loggingOutAll" class="h-4 w-4 animate-spin" />
          <LogOut v-else class="h-4 w-4" />
          {{ loggingOutAll ? 'Signing out…' : 'Sign out everywhere' }}
        </button>
      </div>
    </BaseModal>
  </AppShell>
</template>
