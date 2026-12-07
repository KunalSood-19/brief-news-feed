<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import {
  AlertTriangle,
  CheckCircle2,
  Eye,
  EyeOff,
  History,
  Loader2,
  RotateCcw,
  ShieldCheck,
  XCircle,
} from 'lucide-vue-next'
import AppShell from '@/components/AppShell.vue'
import BaseModal from '@/components/BaseModal.vue'
import EmptyState from '@/components/EmptyState.vue'
import MediaImage from '@/components/MediaImage.vue'
import UserAvatar from '@/components/UserAvatar.vue'
import { moderationApi, type ResolutionAction } from '@/api/moderation'
import { errorMessage } from '@/api/errors'
import { useToastStore } from '@/stores/toast'
import { timeAgo } from '@/utils/time'
import type { ModerationAction as ActionRecord, ReportOut } from '@/types'

type QueueStatus = 'PENDING' | 'RESOLVED' | 'DISMISSED' | 'ALL'
type Tab = 'queue' | 'audit'

const toast = useToastStore()

const tab = ref<Tab>('queue')
const status = ref<QueueStatus>('PENDING')
const reports = ref<ReportOut[]>([])
const reportsCursor = ref<string | null>(null)
const reportsLoading = ref(false)
const reportsError = ref<string | null>(null)

const actions = ref<ActionRecord[]>([])
const actionsCursor = ref<string | null>(null)
const actionsLoading = ref(false)
const actionsError = ref<string | null>(null)

const decisionOpen = ref(false)
const decisionReport = ref<ReportOut | null>(null)
const decisionAction = ref<ResolutionAction>('HIDE')
const decisionReason = ref('')
const deciding = ref(false)
const decisionError = ref<string | null>(null)

const tabs: Array<{ value: QueueStatus; label: string }> = [
  { value: 'PENDING', label: 'Pending' },
  { value: 'RESOLVED', label: 'Resolved' },
  { value: 'DISMISSED', label: 'Dismissed' },
  { value: 'ALL', label: 'All' },
]

const decisionCopy = computed(() => {
  if (decisionAction.value === 'HIDE') {
    return {
      title: 'Hide this post',
      description: 'The post will disappear from feeds and profiles immediately.',
      confirm: 'Hide post',
      tone: 'btn-accent',
      icon: EyeOff,
    }
  }
  if (decisionAction.value === 'RESTORE') {
    return {
      title: 'Restore this post',
      description: 'The post will become visible again. Use this for accepted appeals.',
      confirm: 'Restore post',
      tone: 'btn-primary',
      icon: RotateCcw,
    }
  }
  return {
    title: 'Dismiss this report',
    description: 'The report is closed with no change to the post.',
    confirm: 'Dismiss report',
    tone: 'btn-primary',
    icon: XCircle,
  }
})

async function loadReports(reset = false) {
  if (reportsLoading.value) return
  if (!reset && !reportsCursor.value) return
  reportsLoading.value = true
  reportsError.value = null
  try {
    const data = await moderationApi.reports(
      status.value,
      reset ? null : reportsCursor.value,
    )
    if (reset) {
      reports.value = data.items
    } else {
      const seen = new Set(reports.value.map((item) => item.report_id))
      reports.value = [
        ...reports.value,
        ...data.items.filter((item) => !seen.has(item.report_id)),
      ]
    }
    reportsCursor.value = data.next_cursor
  } catch (err) {
    reportsError.value = errorMessage(err, 'The moderation queue could not be loaded.')
  } finally {
    reportsLoading.value = false
  }
}

async function loadActions(reset = false) {
  if (actionsLoading.value) return
  if (!reset && !actionsCursor.value) return
  actionsLoading.value = true
  actionsError.value = null
  try {
    const data = await moderationApi.actions(reset ? null : actionsCursor.value)
    if (reset) {
      actions.value = data.items
    } else {
      const seen = new Set(actions.value.map((item) => item.action_id))
      actions.value = [
        ...actions.value,
        ...data.items.filter((item) => !seen.has(item.action_id)),
      ]
    }
    actionsCursor.value = data.next_cursor
  } catch (err) {
    actionsError.value = errorMessage(err, 'The audit log could not be loaded.')
  } finally {
    actionsLoading.value = false
  }
}

function switchTab(next: Tab) {
  tab.value = next
  if (next === 'queue' && reports.value.length === 0) loadReports(true)
  if (next === 'audit' && actions.value.length === 0) loadActions(true)
}

function changeStatus(next: QueueStatus) {
  status.value = next
  reports.value = []
  reportsCursor.value = null
  loadReports(true)
}

function openDecision(report: ReportOut, action: ResolutionAction) {
  decisionReport.value = report
  decisionAction.value = action
  decisionReason.value = ''
  decisionError.value = null
  decisionOpen.value = true
}

async function submitDecision() {
  if (!decisionReport.value || deciding.value) return
  const reason = decisionReason.value.trim()
  if (reason.length < 3) {
    decisionError.value = 'Add a short reason (at least 3 characters).'
    return
  }
  deciding.value = true
  decisionError.value = null
  try {
    await moderationApi.resolve(decisionReport.value.report_id, decisionAction.value, reason)
    toast.success(
      decisionAction.value === 'DISMISS'
        ? 'Report dismissed.'
        : `Post ${decisionAction.value === 'HIDE' ? 'hidden' : 'restored'}.`,
    )
    decisionOpen.value = false
    reports.value = []
    reportsCursor.value = null
    await loadReports(true)
    if (tab.value === 'audit') {
      actions.value = []
      actionsCursor.value = null
      await loadActions(true)
    }
  } catch (err) {
    decisionError.value = errorMessage(err, 'The decision could not be saved.')
  } finally {
    deciding.value = false
  }
}

const statusTone: Record<string, string> = {
  PENDING: 'bg-gold/15 text-ink-700 border-gold/30',
  RESOLVED: 'bg-sage-100 text-sage-600 border-sage-500/30',
  DISMISSED: 'bg-paper-200 text-ink-600 border-ink-900/10',
}

onMounted(() => {
  loadReports(true)
})
</script>

<template>
  <AppShell>
    <div class="mx-auto max-w-4xl">
      <div class="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p class="eyebrow">Trust &amp; safety</p>
          <h1 class="mt-1 flex items-center gap-2 font-display text-3xl font-semibold tracking-tight">
            Moderation
            <ShieldCheck class="h-6 w-6 text-sage-600" />
          </h1>
          <p class="mt-1.5 text-sm text-ink-600">
            Review reports, hide or restore posts, and keep an auditable record of every decision.
          </p>
        </div>
        <div class="flex rounded-full border border-ink-900/10 bg-paper-50 p-1 text-sm font-medium">
          <button
            type="button"
            class="rounded-full px-3.5 py-1.5 transition"
            :class="tab === 'queue' ? 'bg-ink-900 text-paper-50' : 'text-ink-600 hover:text-ink-900'"
            @click="switchTab('queue')"
          >
            Queue
          </button>
          <button
            type="button"
            class="inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 transition"
            :class="tab === 'audit' ? 'bg-ink-900 text-paper-50' : 'text-ink-600 hover:text-ink-900'"
            @click="switchTab('audit')"
          >
            <History class="h-3.5 w-3.5" /> Audit log
          </button>
        </div>
      </div>

      <template v-if="tab === 'queue'">
        <div class="mt-5 flex flex-wrap gap-1.5">
          <button
            v-for="item in tabs"
            :key="item.value"
            type="button"
            class="rounded-full border px-3 py-1.5 text-xs font-semibold transition"
            :class="
              status === item.value
                ? 'border-ink-900 bg-ink-900 text-paper-50'
                : 'border-ink-900/15 bg-paper-50 text-ink-600 hover:border-ink-900/30'
            "
            @click="changeStatus(item.value)"
          >
            {{ item.label }}
          </button>
        </div>

        <div v-if="reportsError" class="card mt-4 p-6 text-center" role="alert">
          <p class="font-display text-lg font-semibold">Queue unavailable</p>
          <p class="mt-1 text-sm text-ink-600">{{ reportsError }}</p>
          <button type="button" class="btn-primary mt-4" @click="loadReports(true)">
            Try again
          </button>
        </div>

        <div v-else-if="reportsLoading && reports.length === 0" class="mt-4 space-y-3">
          <div v-for="n in 3" :key="n" class="card animate-pulse p-5">
            <div class="h-3 w-40 rounded-full bg-paper-200" />
            <div class="mt-3 h-3 w-full rounded-full bg-paper-200/80" />
            <div class="mt-2 h-3 w-2/3 rounded-full bg-paper-200/70" />
          </div>
        </div>

        <div v-else-if="reports.length" class="mt-4 space-y-3">
          <article
            v-for="report in reports"
            :key="report.report_id"
            class="card p-4 sm:p-5"
            :aria-labelledby="`report-${report.report_id}`"
          >
            <div class="flex flex-wrap items-start justify-between gap-2">
              <div class="flex items-center gap-2">
                <AlertTriangle class="h-4 w-4 text-gold" />
                <h2 :id="`report-${report.report_id}`" class="text-sm font-semibold text-ink-900">
                  {{ report.reason.replace('_', ' ') }} · Post #{{ report.post_id }}
                </h2>
                <span
                  class="rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider"
                  :class="statusTone[report.status] || statusTone.DISMISSED"
                >
                  {{ report.status }}
                </span>
              </div>
              <time class="text-xs text-ink-500" :datetime="report.created_at">
                {{ timeAgo(report.created_at) }}
              </time>
            </div>

            <p v-if="report.details" class="mt-2 rounded-xl bg-paper-200/50 px-3 py-2 text-sm leading-6 text-ink-700">
              “{{ report.details }}”
            </p>

            <div class="mt-3 flex items-center gap-2 text-xs text-ink-500">
              <UserAvatar
                :name="report.reporter?.display_name || `user${report.reporter_id}`"
                :image-url="report.reporter?.profile_image_url ?? null"
                size="xs"
              />
              Reported by
              <RouterLink
                :to="{ name: 'profile', params: { userId: report.reporter_id } }"
                class="font-semibold text-ink-700 hover:text-accent-600"
              >
                @{{ report.reporter?.username || `user${report.reporter_id}` }}
              </RouterLink>
            </div>

            <div v-if="report.post" class="mt-3 overflow-hidden rounded-xl border border-ink-900/10 bg-paper-100">
              <div class="flex items-center gap-2 border-b border-ink-900/10 px-3 py-2 text-xs text-ink-500">
                <span class="font-semibold text-ink-700">Snapshot</span>
                <span>· author #{{ report.post.author_id }}</span>
                <span>· {{ timeAgo(report.post.created_at) }}</span>
              </div>
              <div class="px-3 py-3">
                <p v-if="report.post.body" class="whitespace-pre-wrap break-words text-sm leading-6 text-ink-800">
                  {{ report.post.body }}
                </p>
                <MediaImage
                  v-if="report.post.media_url"
                  :src="report.post.media_url"
                  alt="Reported post image"
                  class="mt-2 max-h-64 rounded-lg"
                  img-class="max-h-64 object-contain"
                />
                <p v-if="!report.post.body && !report.post.media_url" class="text-sm italic text-ink-500">
                  The post body was empty or already removed.
                </p>
              </div>
            </div>

            <div class="mt-3 flex flex-wrap items-center gap-2 border-t border-ink-900/10 pt-3">
              <template v-if="report.status === 'PENDING'">
                <button type="button" class="btn-accent px-3 py-1.5 text-xs" @click="openDecision(report, 'HIDE')">
                  <EyeOff class="h-3.5 w-3.5" /> Hide post
                </button>
                <button type="button" class="btn-ghost px-3 py-1.5 text-xs" @click="openDecision(report, 'RESTORE')">
                  <RotateCcw class="h-3.5 w-3.5" /> Restore
                </button>
                <button type="button" class="btn-quiet px-3 py-1.5 text-xs" @click="openDecision(report, 'DISMISS')">
                  <XCircle class="h-3.5 w-3.5" /> Dismiss
                </button>
              </template>
              <template v-else>
                <span class="inline-flex items-center gap-1.5 text-xs text-ink-600">
                  <CheckCircle2 v-if="report.resolution !== 'DISMISS'" class="h-3.5 w-3.5 text-sage-600" />
                  <XCircle v-else class="h-3.5 w-3.5 text-ink-500" />
                  {{ report.resolution }} by moderator #{{ report.resolved_by }}
                  <span v-if="report.resolved_at">· {{ timeAgo(report.resolved_at) }}</span>
                </span>
              </template>
              <button
                type="button"
                class="btn-quiet ml-auto px-2.5 py-1.5 text-xs"
                @click="$router.push({ name: 'post', params: { postId: report.post_id } })"
              >
                <Eye class="h-3.5 w-3.5" /> View post
              </button>
            </div>
          </article>

          <div class="text-center">
            <button
              v-if="reportsCursor"
              type="button"
              class="btn-ghost"
              :disabled="reportsLoading"
              @click="loadReports()"
            >
              <Loader2 v-if="reportsLoading" class="h-4 w-4 animate-spin" />
              {{ reportsLoading ? 'Loading…' : 'Load more reports' }}
            </button>
            <p v-else class="text-xs uppercase tracking-[0.18em] text-ink-500">End of queue</p>
          </div>
        </div>

        <div v-else class="card mt-4">
          <EmptyState
            :icon="CheckCircle2"
            :title="status === 'PENDING' ? 'The queue is clear' : 'No reports here'"
            :description="
              status === 'PENDING'
                ? 'No pending reports. New user reports will appear here.'
                : 'Try another status filter to see earlier reports.'
            "
          />
        </div>
      </template>

      <template v-else>
        <div v-if="actionsError" class="card mt-5 p-6 text-center" role="alert">
          <p class="font-display text-lg font-semibold">Audit log unavailable</p>
          <p class="mt-1 text-sm text-ink-600">{{ actionsError }}</p>
          <button type="button" class="btn-primary mt-4" @click="loadActions(true)">Try again</button>
        </div>

        <div v-else-if="actionsLoading && actions.length === 0" class="mt-5 space-y-2">
          <div v-for="n in 4" :key="n" class="card h-16 animate-pulse" />
        </div>

        <div v-else-if="actions.length" class="card mt-5 divide-y divide-ink-900/10">
          <div
            v-for="action in actions"
            :key="action.action_id"
            class="flex flex-wrap items-center gap-3 px-4 py-3.5 sm:px-5"
          >
            <span
              class="grid h-9 w-9 place-items-center rounded-xl"
              :class="
                action.action === 'HIDE'
                  ? 'bg-accent-50 text-accent-600'
                  : action.action === 'RESTORE'
                    ? 'bg-sage-100 text-sage-600'
                    : 'bg-paper-200 text-ink-600'
              "
            >
              <EyeOff v-if="action.action === 'HIDE'" class="h-4 w-4" />
              <RotateCcw v-else-if="action.action === 'RESTORE'" class="h-4 w-4" />
              <XCircle v-else class="h-4 w-4" />
            </span>
            <div class="min-w-0 flex-1">
              <p class="text-sm font-semibold text-ink-900">
                {{ action.action }} · post #{{ action.post_id }}
                <span v-if="action.report_id" class="font-normal text-ink-500">
                  from report #{{ action.report_id }}
                </span>
              </p>
              <p class="mt-0.5 truncate text-xs text-ink-600">{{ action.reason }}</p>
            </div>
            <div class="text-right text-xs text-ink-500">
              <p>@{{ action.actor?.username || `user${action.actor_id}` }}</p>
              <time :datetime="action.created_at">{{ timeAgo(action.created_at) }}</time>
            </div>
          </div>
          <div v-if="actionsCursor" class="p-3 text-center">
            <button type="button" class="btn-ghost" :disabled="actionsLoading" @click="loadActions()">
              <Loader2 v-if="actionsLoading" class="h-4 w-4 animate-spin" />
              {{ actionsLoading ? 'Loading…' : 'Load more actions' }}
            </button>
          </div>
        </div>

        <div v-else class="card mt-5">
          <EmptyState
            :icon="History"
            title="No moderation actions yet"
            description="Hiding, restoring or dismissing a report writes an entry here."
          />
        </div>
      </template>
    </div>

    <BaseModal
      :open="decisionOpen"
      :title="decisionCopy.title"
      :description="decisionCopy.description"
      @close="decisionOpen = false"
    >
      <div v-if="decisionReport" class="rounded-xl bg-paper-200/50 px-3 py-2 text-xs text-ink-600">
        Report #{{ decisionReport.report_id }} · {{ decisionReport.reason }} · post
        #{{ decisionReport.post_id }}
      </div>
      <div class="mt-3">
        <label for="decision-reason" class="label">Reason (recorded in the audit log)</label>
        <textarea
          id="decision-reason"
          v-model="decisionReason"
          rows="3"
          maxlength="500"
          class="field resize-none"
          placeholder="e.g. Confirmed targeted harassment in the replies."
        />
      </div>
      <p v-if="decisionError" class="mt-2 rounded-xl bg-accent-50 px-3 py-2 text-sm text-accent-700" role="alert">
        {{ decisionError }}
      </p>
      <div class="mt-4 flex justify-end gap-2">
        <button type="button" class="btn-ghost" @click="decisionOpen = false">Cancel</button>
        <button
          type="button"
          :class="decisionCopy.tone"
          :disabled="deciding"
          @click="submitDecision"
        >
          <Loader2 v-if="deciding" class="h-4 w-4 animate-spin" />
          <component :is="decisionCopy.icon" v-else class="h-4 w-4" />
          {{ deciding ? 'Saving…' : decisionCopy.confirm }}
        </button>
      </div>
    </BaseModal>
  </AppShell>
</template>
