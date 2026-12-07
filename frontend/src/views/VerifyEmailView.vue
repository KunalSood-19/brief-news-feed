<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { AlertTriangle, CheckCircle2, Loader2 } from 'lucide-vue-next'
import { useAuthStore } from '@/stores/auth'
import { errorMessage } from '@/api/errors'

const auth = useAuthStore()
const router = useRouter()
const route = useRoute()

const state = ref<'working' | 'done' | 'failed'>('working')
const error = ref<string | null>(null)
const email = ref('')
const resent = ref(false)
const resending = ref(false)

onMounted(async () => {
  const token = typeof route.query.token === 'string' ? route.query.token : ''
  if (!token) {
    state.value = 'failed'
    error.value = 'This verification link is missing its token.'
    return
  }
  try {
    await auth.verifyEmail(token)
    state.value = 'done'
    window.setTimeout(() => router.replace('/'), 1400)
  } catch (err) {
    state.value = 'failed'
    error.value = errorMessage(err, 'This verification link could not be used.')
  }
})

async function resend() {
  if (!email.value.trim() || resending.value) return
  resending.value = true
  try {
    await auth.resendVerification(email.value.trim())
    resent.value = true
  } catch (err) {
    error.value = errorMessage(err, 'A new link could not be requested.')
  } finally {
    resending.value = false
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

      <template v-if="state === 'working'">
        <Loader2 class="h-8 w-8 animate-spin text-accent-600" />
        <h1 class="mt-4 font-display text-3xl font-semibold">Verifying your email</h1>
        <p class="mt-2 text-sm leading-6 text-ink-600">One moment while we confirm your link.</p>
      </template>

      <template v-else-if="state === 'done'">
        <CheckCircle2 class="h-9 w-9 text-sage-600" />
        <h1 class="mt-4 font-display text-3xl font-semibold">Email confirmed</h1>
        <p class="mt-2 text-sm leading-6 text-ink-600">
          You are signed in. Taking you to your feed…
        </p>
        <RouterLink to="/" class="btn-primary mt-6 w-full py-3">Open Brief</RouterLink>
      </template>

      <template v-else>
        <AlertTriangle class="h-9 w-9 text-accent-600" />
        <h1 class="mt-4 font-display text-3xl font-semibold">Link not usable</h1>
        <p class="mt-2 text-sm leading-6 text-ink-600">{{ error }}</p>

        <div v-if="resent" class="mt-5 rounded-xl bg-sage-50 px-3.5 py-2.5 text-sm text-sage-700">
          If that address needs verification, a new link is on its way.
        </div>
        <form v-else class="mt-5 space-y-3" @submit.prevent="resend">
          <label for="verify-email" class="label">Request a new link</label>
          <input
            id="verify-email"
            v-model="email"
            type="email"
            autocomplete="email"
            required
            class="field"
            placeholder="you@example.com"
          />
          <button type="submit" class="btn-primary w-full py-3" :disabled="resending">
            <Loader2 v-if="resending" class="h-4 w-4 animate-spin" />
            Send another link
          </button>
        </form>

        <p class="mt-5 text-sm text-ink-600">
          <RouterLink to="/login" class="font-semibold text-accent-600 hover:text-accent-700">
            Back to sign in
          </RouterLink>
        </p>
      </template>
    </div>
  </main>
</template>
