<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowRight, Eye, EyeOff, Loader2 } from 'lucide-vue-next'
import { useAuthStore } from '@/stores/auth'
import { errorMessage, errorDetails } from '@/api/errors'

const auth = useAuthStore()
const router = useRouter()

const email = ref('')
const username = ref('')
const displayName = ref('')
const password = ref('')
const showPassword = ref(false)
const error = ref<string | null>(null)
const details = ref<string[]>([])
const submitting = ref(false)
const verificationEmail = ref<string | null>(null)
const resent = ref(false)

const passwordChecks = computed(() => [
  { label: 'At least 10 characters', ok: password.value.length >= 10 },
  { label: 'Contains a letter and a number', ok: /[A-Za-z]/.test(password.value) && /\d/.test(password.value) },
])

const canSubmit = computed(
  () =>
    email.value.trim().length > 3 &&
    /^[a-zA-Z0-9_]{3,30}$/.test(username.value.trim()) &&
    displayName.value.trim().length > 0 &&
    passwordChecks.value.every((check) => check.ok),
)

async function submit() {
  if (submitting.value || !canSubmit.value) return
  submitting.value = true
  error.value = null
  details.value = []
  try {
    const result = await auth.register({
      email: email.value.trim(),
      username: username.value.trim().toLowerCase(),
      display_name: displayName.value.trim(),
      password: password.value,
    })
    if (result.status === 'verification_required') {
      verificationEmail.value = result.email
    } else {
      router.replace('/')
    }
  } catch (err) {
    error.value = errorMessage(err, 'Your account could not be created.')
    details.value = errorDetails(err)
  } finally {
    submitting.value = false
  }
}

async function resend() {
  if (!verificationEmail.value) return
  try {
    await auth.resendVerification(verificationEmail.value)
    resent.value = true
  } catch (err) {
    error.value = errorMessage(err, 'A new verification link could not be sent.')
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
        <p class="eyebrow text-accent-100">Join the reading room</p>
        <h1 class="mt-4 font-display text-5xl font-semibold leading-[1.08] text-balance">
          A feed you can put down.
        </h1>
        <p class="mt-5 text-base leading-7 text-paper-300">
          Follow the people you trust, post when you have something to say, and leave
          without a slot machine pulling you back.
        </p>
        <div class="mt-8 grid gap-3 text-sm text-paper-200">
          <p class="rounded-xl border border-white/10 bg-white/5 px-4 py-3">
            “Brief feels like the old web: chronological, human, and finished.”
          </p>
          <p class="text-xs uppercase tracking-[0.18em] text-paper-300/70">
            What you get
          </p>
          <p>Chronological home feed · Cursor pagination · Private-by-default images</p>
          <p>Likes and comments · Follows and blocks · Human moderation</p>
        </div>
      </div>

      <p class="relative text-xs text-paper-300/70">
        Built with Vue 3, FastAPI and eight independent services.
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

        <template v-if="verificationEmail">
          <p class="eyebrow">One more step</p>
          <h2 class="mt-2 font-display text-4xl font-semibold tracking-tight">Check your email</h2>
          <p class="mt-3 text-sm leading-6 text-ink-600">
            We sent a verification link to
            <span class="font-medium text-ink-900">{{ verificationEmail }}</span>. Open it to
            finish creating your account.
          </p>
          <div
            v-if="resent"
            class="mt-5 rounded-xl bg-sage-50 px-3.5 py-2.5 text-sm text-sage-700"
            role="status"
          >
            A new link has been sent. It may take a minute to arrive.
          </div>
          <p v-if="error" class="mt-5 rounded-xl bg-accent-50 px-3.5 py-2.5 text-sm text-accent-700" role="alert">
            {{ error }}
          </p>
          <button type="button" class="btn-secondary mt-6 w-full py-3" @click="resend">
            Resend verification email
          </button>
          <p class="mt-5 text-sm text-ink-600">
            Already confirmed?
            <RouterLink to="/login" class="font-semibold text-accent-600 hover:text-accent-700">
              Sign in
            </RouterLink>
          </p>
        </template>

        <template v-else>
        <p class="eyebrow">Create your account</p>
        <h2 class="mt-2 font-display text-4xl font-semibold tracking-tight">Join Brief</h2>
        <p class="mt-2 text-sm leading-6 text-ink-600">
          Already reading?
          <RouterLink to="/login" class="font-semibold text-accent-600 hover:text-accent-700">
            Sign in
          </RouterLink>
        </p>

        <form class="mt-6 space-y-4" novalidate @submit.prevent="submit">
          <div>
            <label for="email" class="label">Email</label>
            <input
              id="email"
              v-model="email"
              type="email"
              autocomplete="email"
              required
              class="field"
              placeholder="you@example.com"
            />
          </div>
          <div class="grid gap-4 sm:grid-cols-2">
            <div>
              <label for="username" class="label">Username</label>
              <input
                id="username"
                v-model="username"
                type="text"
                autocomplete="username"
                required
                class="field"
                placeholder="ada"
                maxlength="30"
              />
            </div>
            <div>
              <label for="display-name" class="label">Display name</label>
              <input
                id="display-name"
                v-model="displayName"
                type="text"
                autocomplete="name"
                required
                class="field"
                placeholder="Ada Lovelace"
                maxlength="60"
              />
            </div>
          </div>
          <div>
            <label for="new-password" class="label">Password</label>
            <div class="relative">
              <input
                id="new-password"
                v-model="password"
                :type="showPassword ? 'text' : 'password'"
                autocomplete="new-password"
                required
                class="field pr-11"
                placeholder="At least 10 characters"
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
            <ul class="mt-2 space-y-1 text-xs">
              <li
                v-for="check in passwordChecks"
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
          </div>

          <div
            v-if="error"
            class="rounded-xl bg-accent-50 px-3.5 py-2.5 text-sm text-accent-700"
            role="alert"
          >
            <p>{{ error }}</p>
            <ul v-if="details.length" class="mt-1 list-inside list-disc text-xs">
              <li v-for="detail in details" :key="detail">{{ detail }}</li>
            </ul>
          </div>

          <button type="submit" class="btn-primary w-full py-3" :disabled="submitting || !canSubmit">
            <Loader2 v-if="submitting" class="h-4 w-4 animate-spin" />
            <ArrowRight v-else class="h-4 w-4" />
            {{ submitting ? 'Creating account…' : 'Create account' }}
          </button>
        </form>

        <p class="mt-6 text-xs leading-5 text-ink-500">
          Usernames use 3–30 letters, numbers or underscores. You can change your display
          name and bio later.
        </p>
        </template>
      </div>
    </main>
  </div>
</template>
