<script setup lang="ts">
import { ref } from 'vue'
import { ArrowLeft, Loader2, MailCheck } from 'lucide-vue-next'
import { useAuthStore } from '@/stores/auth'
import { errorMessage } from '@/api/errors'

const auth = useAuthStore()
const email = ref('')
const submitting = ref(false)
const sent = ref(false)
const error = ref<string | null>(null)

async function submit() {
  if (submitting.value || !email.value.trim()) return
  submitting.value = true
  error.value = null
  try {
    await auth.forgotPassword(email.value.trim())
    sent.value = true
  } catch (err) {
    error.value = errorMessage(err, 'A reset link could not be requested.')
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

      <template v-if="sent">
        <MailCheck class="h-9 w-9 text-sage-600" />
        <h1 class="mt-4 font-display text-3xl font-semibold">Check your inbox</h1>
        <p class="mt-2 text-sm leading-6 text-ink-600">
          If an account exists for <span class="font-medium text-ink-900">{{ email }}</span
          >, a reset link is on its way. It expires in one hour.
        </p>
        <RouterLink to="/login" class="btn-secondary mt-6 w-full py-3">Back to sign in</RouterLink>
      </template>

      <template v-else>
        <h1 class="font-display text-3xl font-semibold">Reset your password</h1>
        <p class="mt-2 text-sm leading-6 text-ink-600">
          Enter the email address on your account and we will send a single-use link.
        </p>

        <form class="mt-6 space-y-4" @submit.prevent="submit">
          <div>
            <label for="reset-email" class="label">Email</label>
            <input
              id="reset-email"
              v-model="email"
              type="email"
              autocomplete="email"
              required
              class="field"
              placeholder="you@example.com"
            />
          </div>

          <p v-if="error" class="rounded-xl bg-accent-50 px-3.5 py-2.5 text-sm text-accent-700" role="alert">
            {{ error }}
          </p>

          <button type="submit" class="btn-primary w-full py-3" :disabled="submitting || !email.trim()">
            <Loader2 v-if="submitting" class="h-4 w-4 animate-spin" />
            Send reset link
          </button>
        </form>

        <RouterLink
          to="/login"
          class="mt-6 inline-flex items-center gap-1.5 text-sm font-semibold text-ink-600 hover:text-ink-900"
        >
          <ArrowLeft class="h-3.5 w-3.5" />
          Back to sign in
        </RouterLink>
      </template>
    </div>
  </main>
</template>
