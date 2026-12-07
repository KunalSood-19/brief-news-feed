<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { AlertTriangle, CheckCircle2, Loader2 } from 'lucide-vue-next'
import { useAuthStore } from '@/stores/auth'
import { errorMessage } from '@/api/errors'

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()

const token = typeof route.query.token === 'string' ? route.query.token : ''
const password = ref('')
const confirm = ref('')
const submitting = ref(false)
const done = ref(false)
const error = ref<string | null>(null)

const checks = computed(() => [
  { label: 'At least 10 characters', ok: password.value.length >= 10 },
  {
    label: 'Contains a letter and a number',
    ok: /[A-Za-z]/.test(password.value) && /\d/.test(password.value),
  },
  { label: 'Both entries match', ok: password.value.length > 0 && password.value === confirm.value },
])

const canSubmit = computed(() => checks.value.every((check) => check.ok))

async function submit() {
  if (submitting.value || !canSubmit.value) return
  submitting.value = true
  error.value = null
  try {
    await auth.resetPassword(token, password.value)
    done.value = true
    window.setTimeout(() => router.replace({ name: 'login', query: { reset: '1' } }), 1600)
  } catch (err) {
    error.value = errorMessage(err, 'Your password could not be updated.')
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <main class="grid min-h-dvh place-items-center bg-paper-100 px-5 py-12">
    <div class="w-full max-w-md rounded-3xl border border-ink-200/70 bg-white p-8 shadow-soft">
      <RouterLink to="/" class="mb-8 flex items-center gap-2.5">
        <span
          class="grid h-10 w-10 place-items-center rounded-xl bg-ink-900 font-display text-xl font-semibold text-paper-50"
        >
          B
        </span>
        <span class="font-display text-2xl font-semibold">Brief</span>
      </RouterLink>

      <template v-if="!token">
        <AlertTriangle class="h-9 w-9 text-accent-600" />
        <h1 class="mt-4 font-display text-3xl font-semibold">Invalid reset link</h1>
        <p class="mt-2 text-sm leading-6 text-ink-600">
          This page needs a reset token. Request a fresh link to continue.
        </p>
        <RouterLink to="/forgot-password" class="btn-primary mt-6 w-full py-3">
          Request a new link
        </RouterLink>
      </template>

      <template v-else-if="done">
        <CheckCircle2 class="h-9 w-9 text-sage-600" />
        <h1 class="mt-4 font-display text-3xl font-semibold">Password updated</h1>
        <p class="mt-2 text-sm leading-6 text-ink-600">
          All other sessions were signed out. Redirecting you to sign in…
        </p>
        <RouterLink to="/login" class="btn-primary mt-6 w-full py-3">Sign in</RouterLink>
      </template>

      <template v-else>
        <h1 class="font-display text-3xl font-semibold">Choose a new password</h1>
        <p class="mt-2 text-sm leading-6 text-ink-600">
          Resetting your password signs out every other device.
        </p>

        <form class="mt-6 space-y-4" @submit.prevent="submit">
          <div>
            <label for="new-password" class="label">New password</label>
            <input
              id="new-password"
              v-model="password"
              type="password"
              autocomplete="new-password"
              required
              class="field"
            />
          </div>
          <div>
            <label for="confirm-password" class="label">Confirm password</label>
            <input
              id="confirm-password"
              v-model="confirm"
              type="password"
              autocomplete="new-password"
              required
              class="field"
            />
          </div>

          <ul class="space-y-1 text-xs">
            <li
              v-for="check in checks"
              :key="check.label"
              class="flex items-center gap-1.5"
              :class="check.ok ? 'text-sage-600' : 'text-ink-500'"
            >
              <span
                class="grid h-3.5 w-3.5 place-items-center rounded-full border text-[9px]"
                :class="check.ok ? 'border-sage-500 bg-sage-500 text-white' : 'border-ink-300'"
              >
                {{ check.ok ? '✓' : '' }}
              </span>
              {{ check.label }}
            </li>
          </ul>

          <p v-if="error" class="rounded-xl bg-accent-50 px-3.5 py-2.5 text-sm text-accent-700" role="alert">
            {{ error }}
          </p>

          <button type="submit" class="btn-primary w-full py-3" :disabled="submitting || !canSubmit">
            <Loader2 v-if="submitting" class="h-4 w-4 animate-spin" />
            Update password
          </button>
        </form>
      </template>
    </div>
  </main>
</template>
