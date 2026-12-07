<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Loader2, Search, SearchX } from 'lucide-vue-next'
import AppShell from '@/components/AppShell.vue'
import EmptyState from '@/components/EmptyState.vue'
import UserRow from '@/components/UserRow.vue'
import { usersApi } from '@/api/users'
import { errorMessage } from '@/api/errors'
import type { SearchResult } from '@/types'

const route = useRoute()
const router = useRouter()

const query = ref(typeof route.query.q === 'string' ? route.query.q : '')
const results = ref<SearchResult[]>([])
const loading = ref(false)
const error = ref<string | null>(null)
const searched = ref(false)
let timer: ReturnType<typeof setTimeout> | null = null

async function runSearch(value: string) {
  const term = value.trim()
  if (!term) {
    results.value = []
    searched.value = false
    error.value = null
    return
  }
  loading.value = true
  error.value = null
  try {
    const data = await usersApi.search(term)
    results.value = data.items
    searched.value = true
  } catch (err) {
    error.value = errorMessage(err, 'Search is unavailable right now.')
    results.value = []
  } finally {
    loading.value = false
  }
}

function onInput() {
  if (timer) clearTimeout(timer)
  timer = setTimeout(() => {
    router.replace({ name: 'search', query: query.value.trim() ? { q: query.value.trim() } : {} })
    runSearch(query.value)
  }, 320)
}

watch(
  () => route.query.q,
  (value) => {
    const next = typeof value === 'string' ? value : ''
    if (next !== query.value) {
      query.value = next
      runSearch(next)
    }
  },
)

onMounted(() => {
  if (query.value) runSearch(query.value)
})

onBeforeUnmount(() => {
  if (timer) clearTimeout(timer)
})
</script>

<template>
  <AppShell>
    <div class="mx-auto max-w-2xl">
      <p class="eyebrow">Discover</p>
      <h1 class="mt-1 font-display text-3xl font-semibold tracking-tight">Find people</h1>
      <p class="mt-1.5 text-sm text-ink-600">
        Search by display name or username. Follow the voices you want in your feed.
      </p>

      <div class="card mt-5 flex items-center gap-2 p-2 pl-3.5">
        <Search class="h-4 w-4 shrink-0 text-ink-500" />
        <input
          v-model="query"
          type="search"
          class="w-full bg-transparent py-1.5 text-[15px] outline-none placeholder:text-ink-500/70"
          placeholder="Search people…"
          aria-label="Search people"
          autofocus
          @input="onInput"
        />
        <Loader2 v-if="loading" class="h-4 w-4 shrink-0 animate-spin text-ink-500" />
      </div>

      <div class="mt-5">
        <div v-if="error" class="card p-6 text-center" role="alert">
          <p class="font-display text-lg font-semibold">Search failed</p>
          <p class="mt-1 text-sm text-ink-600">{{ error }}</p>
          <button type="button" class="btn-primary mt-4" @click="runSearch(query)">
            Try again
          </button>
        </div>

        <div v-else-if="!query.trim()" class="card p-2 sm:p-3">
          <EmptyState
            :icon="Search"
            title="Search the reading room"
            description="Try a name, a handle, or a topic you care about. Results update as you type."
          />
        </div>

        <div v-else-if="loading && results.length === 0" class="card divide-y divide-ink-900/5 p-2">
          <div v-for="n in 4" :key="n" class="flex animate-pulse items-center gap-3 px-2 py-3">
            <div class="h-9 w-9 rounded-full bg-paper-200" />
            <div class="flex-1 space-y-1.5">
              <div class="h-2.5 w-36 rounded-full bg-paper-200" />
              <div class="h-2 w-24 rounded-full bg-paper-200/80" />
            </div>
          </div>
        </div>

        <div v-else-if="results.length" class="card divide-y divide-ink-900/5 p-2 sm:p-3">
          <p class="px-2 pb-2 pt-1 text-xs uppercase tracking-[0.16em] text-ink-500">
            {{ results.length }} {{ results.length === 1 ? 'person' : 'people' }}
          </p>
          <UserRow v-for="user in results" :key="user.user_id" :user="user" />
        </div>

        <div v-else-if="searched" class="card p-2 sm:p-3">
          <EmptyState
            :icon="SearchX"
            title="No people found"
            description="Try a shorter query or check the spelling of the username."
          />
        </div>
      </div>
    </div>
  </AppShell>
</template>
