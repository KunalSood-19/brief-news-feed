<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowRight, Eye, EyeOff, Loader2 } from 'lucide-vue-next'
import { useAuthStore } from '@/stores/auth'
import { errorCode, errorMessage } from '@/api/errors'

const auth = useAuthStore()
const router = useRouter()
const route = useRoute()

const identifier = ref('')
const password = ref('')
const showPassword = ref(false)
const error = ref<string | null>(null)
const errorCodeValue = ref<string | null>(null)
const submitting = ref(false)
const resent = ref(false)
const resending = ref(false)
const expired = computed(() => route.query.expired === '1')
const reset = computed(() => route.query.reset === '1')
const canResend = computed(() => identifier.value.includes('@'))

async function submit() {
  if (submitting.value) return
  submitting.value = true
  error.value = null
  errorCodeValue.value = null
  resent.value = false
  try {
    await auth.login(identifier.value.trim(), password.value)
    const redirect = typeof route.query.redirect === 'string' ? route.query.redirect : '/'
    router.replace(redirect.startsWith('/') ? redirect : '/')
  } catch (err) {
    error.value = errorMessage(err, 'Sign in failed. Check your details and try again.')
    errorCodeValue.value = errorCode(err)
  } finally {
    submitting.value = false
  }
}

async function resendVerification() {
  if (resending.value) return
  resending.value = true
  try {
    await auth.resendVerification(identifier.value.trim())
    resent.value = true
  } catch (err) {
    error.value = errorMessage(err, 'A new verification link could not be sent.')
  } finally {
    resending.value = false
  }
}
</script>

<template>
  <div class="grid min-h-dvh lg:grid-cols-[1.05fr_1fr]">
    <aside
      class="relative hidden overflow-hidden bg-ink-900 p-10 text-paper-100 lg:flex lg:flex-col lg:justify-between"
    >
      <div
        class="pointer-events-none absolute inset-0 opacity-40"
        style="
          background-image:
            radial-gradient(600px 400px at 20% 10%, rgba(194, 75, 42, 0.45), transparent 60%),
            radial-gradient(500px 500px at 90% 90%, rgba(95, 115, 87, 0.45), transparent 60%);
        "
      />
      <RouterLink to="/" class="relative flex items-center gap-3">
        <span
          class="grid h-11 w-11 place-items-center rounded-2xl bg-paper-50 font-display text-2xl font-semibold text-ink-900"
        >
          B
        </span>
        <span class="font-display text-3xl font-semibold">Brief</span>
      </RouterLink>

      <div class="relative max-w-md">
        <p class="eyebrow text-accent-100">A quieter social feed</p>
        <h1 class="mt-4 font-display text-5xl font-semibold leading-[1.08] text-balance">
          Read what matters. Share what lasts.
        </h1>
        <p class="mt-5 text-base leading-7 text-paper-300">
          Brief is a considered social news feed: short posts from real people, a
          chronological timeline, and no engagement machinery working against you.
        </p>
        <ul class="mt-8 space-y-3 text-sm text-paper-200">
          <li class="flex items-center gap-2.5">
            <span class="h-1.5 w-1.5 rounded-full bg-accent-500" />
            Following-first, chronological, no algorithm.
          </li>
          <li class="flex items-center gap-2.5">
            <span class="h-1.5 w-1.5 rounded-full bg-sage-500" />
            Human moderation with a public audit trail.
          </li>
          <li class="flex items-center gap-2.5">
            <span class="h-1.5 w-1.5 rounded-full bg-gold" />
            Your images stay yours — validated and private by default.
          </li>
        </ul>
      </div>

      <p class="relative text-xs text-paper-300/70">
        Eight independent services. One calm reading experience.
      </p>
    </aside>

    <main class="flex items-center justify-center px-5 py-10 sm:px-8">
      <div class="w-full max-w-md animate-rise">
        <RouterLink to="/" class="mb-8 flex items-center gap-2.5 lg:hidden">
          <span
            class="grid h-10 w-10 place-items-center rounded-xl bg-ink-900 font-display text-xl font-semibold text-paper-50"
          >
            B
          </span>
          <span class="font-display text-2xl font-semibold">Brief</span>
        </RouterLink>

        <p class="eyebrow">Welcome back</p>
        <h2 class="mt-2 font-display text-4xl font-semibold tracking-tight">Sign in</h2>
        <p class="mt-2 text-sm leading-6 text-ink-600">
          New here?
          <RouterLink to="/register" class="font-semibold text-accent-600 hover:text-accent-700">
            Create an account
          </RouterLink>
        </p>

        <div
          v-if="expired"
          class="mt-5 rounded-xl border border-gold/40 bg-gold/10 px-3.5 py-2.5 text-sm text-ink-700"
          role="status"
        >
          Your session expired. Sign in again to continue.
        </div>

        <div
          v-if="reset"
          class="mt-5 rounded-xl border border-sage-300 bg-sage-50 px-3.5 py-2.5 text-sm text-sage-700"
          role="status"
        >
          Your password was updated. Sign in with the new one.
        </div>

        <form class="mt-6 space-y-4" novalidate @submit.prevent="submit">
          <div>
            <label for="identifier" class="label">Email or username</label>
            <input
              id="identifier"
              v-model="identifier"
              type="text"
              autocomplete="username"
              required
              class="field"
              placeholder="you@example.com"
            />
          </div>
          <div>
            <div class="flex items-baseline justify-between">
              <label for="password" class="label">Password</label>
              <RouterLink
                to="/forgot-password"
                class="text-xs font-semibold text-accent-600 hover:text-accent-700"
              >
                Forgot password?
              </RouterLink>
            </div>
            <div class="relative">
              <input
                id="password"
                v-model="password"
                :type="showPassword ? 'text' : 'password'"
                autocomplete="current-password"
                required
                class="field pr-11"
                placeholder="Your password"
              />
              <button
                type="button"
                class="absolute inset-y-0 right-0 grid w-11 place-items-center text-ink-500 transition hover:text-ink-900"
                :aria-label="showPassword ? 'Hide password' : 'Show password'"
                @click="showPassword = !showPassword"
              >
                <EyeOff v-if="showPassword" class="h-4 w-4" />
                <Eye v-else class="h-4 w-4" />
              </button>
            </div>
          </div>

          <p
            v-if="error"
            class="rounded-xl bg-accent-50 px-3.5 py-2.5 text-sm text-accent-700"
            role="alert"
          >
            {{ error }}
            <span v-if="errorCodeValue === 'EMAIL_NOT_VERIFIED'" class="mt-2 block">
              <button
                v-if="canResend"
                type="button"
                class="font-semibold underline underline-offset-2 disabled:opacity-60"
                :disabled="resending || resent"
                @click="resendVerification"
              >
                {{ resent ? 'Verification link sent' : 'Resend verification email' }}
              </button>
              <span v-else class="text-ink-600">
                Sign in with your email address to resend the verification link.
              </span>
            </span>
          </p>

          <button
            type="submit"
            class="btn-primary w-full py-3"
            :disabled="submitting || !identifier || !password"
          >
            <Loader2 v-if="submitting" class="h-4 w-4 animate-spin" />
            <ArrowRight v-else class="h-4 w-4" />
            {{ submitting ? 'Signing in…' : 'Sign in' }}
          </button>
        </form>

        <p class="mt-6 text-xs leading-5 text-ink-500">
          By signing in you agree to keep Brief thoughtful: no harassment, no spam, no
          impersonation.
        </p>
      </div>
    </main>
  </div>
</template>
