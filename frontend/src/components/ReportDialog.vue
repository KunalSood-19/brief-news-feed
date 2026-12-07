<script setup lang="ts">
import { ref, watch } from 'vue'
import { Flag } from 'lucide-vue-next'
import BaseModal from './BaseModal.vue'
import { moderationApi, type ReportReason } from '@/api/moderation'
import { errorMessage } from '@/api/errors'
import { useToastStore } from '@/stores/toast'

const props = defineProps<{ open: boolean; postId: number }>()
const emit = defineEmits<{ close: []; reported: [] }>()

const toast = useToastStore()
const reasons: Array<{ value: ReportReason; label: string; hint: string }> = [
  { value: 'SPAM', label: 'Spam or scam', hint: 'Repetitive promotion, links or fraud.' },
  { value: 'HARASSMENT', label: 'Harassment', hint: 'Targeted abuse or intimidation.' },
  { value: 'HATE', label: 'Hate speech', hint: 'Attacks on a protected group.' },
  { value: 'VIOLENCE', label: 'Violence', hint: 'Threats or graphic violence.' },
  { value: 'MISINFORMATION', label: 'Misinformation', hint: 'False claims presented as fact.' },
  { value: 'OTHER', label: 'Something else', hint: 'Tell us what is wrong.' },
]

const reason = ref<ReportReason>('SPAM')
const details = ref('')
const submitting = ref(false)
const error = ref<string | null>(null)

watch(
  () => props.open,
  (open) => {
    if (open) {
      reason.value = 'SPAM'
      details.value = ''
      error.value = null
      submitting.value = false
    }
  },
)

async function submit() {
  if (submitting.value) return
  submitting.value = true
  error.value = null
  try {
    await moderationApi.report(props.postId, reason.value, details.value.trim())
    toast.success('Thanks — a moderator will review this post.')
    emit('reported')
    emit('close')
  } catch (err) {
    error.value = errorMessage(err, 'The report could not be submitted.')
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <BaseModal
    :open="open"
    title="Report this post"
    description="Reports are private. A human moderator reviews every submission."
    @close="emit('close')"
  >
    <form class="space-y-4" @submit.prevent="submit">
      <fieldset>
        <legend class="label">Reason</legend>
        <div class="grid gap-2">
          <label
            v-for="item in reasons"
            :key="item.value"
            class="flex cursor-pointer items-start gap-3 rounded-xl border px-3 py-2.5 transition"
            :class="
              reason === item.value
                ? 'border-accent-500/60 bg-accent-50'
                : 'border-ink-900/10 hover:border-ink-900/25 hover:bg-paper-100'
            "
          >
            <input
              v-model="reason"
              type="radio"
              name="report-reason"
              :value="item.value"
              class="mt-1 h-4 w-4 accent-accent-500"
            />
            <span>
              <span class="block text-sm font-semibold text-ink-900">{{ item.label }}</span>
              <span class="block text-xs text-ink-600">{{ item.hint }}</span>
            </span>
          </label>
        </div>
      </fieldset>

      <div>
        <label for="report-details" class="label">Details (optional)</label>
        <textarea
          id="report-details"
          v-model="details"
          rows="3"
          maxlength="1000"
          class="field resize-none"
          placeholder="Add context that would help a moderator."
        />
        <p class="mt-1 text-right text-xs text-ink-500">{{ details.length }}/1000</p>
      </div>

      <p v-if="error" class="rounded-xl bg-accent-50 px-3 py-2 text-sm text-accent-700" role="alert">
        {{ error }}
      </p>

      <div class="flex justify-end gap-2">
        <button type="button" class="btn-ghost" @click="emit('close')">Cancel</button>
        <button type="submit" class="btn-accent" :disabled="submitting">
          <Flag class="h-4 w-4" />
          {{ submitting ? 'Submitting…' : 'Submit report' }}
        </button>
      </div>
    </form>
  </BaseModal>
</template>
