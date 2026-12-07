<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import {
  ArrowRight,
  BookOpen,
  Compass,
  ExternalLink,
  Loader2,
  Newspaper,
  Radio,
  RefreshCw,
  Share2,
  ShieldCheck,
  Sparkles,
  Users,
} from 'lucide-vue-next'
import AppShell from '@/components/AppShell.vue'
import EmptyState from '@/components/EmptyState.vue'
import LoadingBlock from '@/components/LoadingBlock.vue'
import PostCard from '@/components/PostCard.vue'
import PostComposer from '@/components/PostComposer.vue'
import UserRow from '@/components/UserRow.vue'
import { useAuthStore } from '@/stores/auth'
import { useFeedStore } from '@/stores/feed'
import { feedApi, type NewsCategory } from '@/api/feed'
import { usersApi } from '@/api/users'
import { errorMessage } from '@/api/errors'
import { timeAgo } from '@/utils/time'
import type { LiveNewsItem, MediaOut, PostOut, SearchResult } from '@/types'

const auth = useAuthStore()
const feed = useFeedStore()

const activeTab = ref<'feed' | 'news'>('feed')
const composerPrefill = ref<string | null>(null)

const newsCategory = ref<NewsCategory>('all')
const newsItems = ref<LiveNewsItem[]>([])
const newsLoading = ref(false)
const newsError = ref<string | null>(null)
const newsUpdatedAt = ref<string | null>(null)

const suggestions = ref<SearchResult[]>([])
const suggestionsLoading = ref(false)
const suggestionsError = ref<string | null>(null)
const sentinel = ref<HTMLElement | null>(null)
let observer: IntersectionObserver | null = null
let feedPollTimer: ReturnType<typeof setInterval> | null = null
let newsPollTimer: ReturnType<typeof setInterval> | null = null

const showLanding = computed(() => !auth.isAuthenticated)

const NEWS_CATEGORIES: { id: NewsCategory; label: string }[] = [
  { id: 'all', label: 'All' },
  { id: 'world', label: 'World' },
  { id: 'tech', label: 'Tech' },
  { id: 'business', label: 'Business' },
  { id: 'science', label: 'Science' },
]

async function loadLiveNews(silent = false) {
  if (!silent) newsLoading.value = true
  newsError.value = null
  try {
    const data = await feedApi.news(newsCategory.value, 15)
    newsItems.value = data.items
    newsUpdatedAt.value = data.fetched_at
  } catch (err) {
    if (!silent) {
      newsError.value = errorMessage(err, 'Live news is temporarily unavailable.')
    }
  } finally {
    if (!silent) newsLoading.value = false
  }
}

function selectNewsCategory(cat: NewsCategory) {
  newsCategory.value = cat
  loadLiveNews()
}

function shareNewsToFeed(item: LiveNewsItem) {
  composerPrefill.value = `${item.title}\n\nSource: ${item.source} — ${item.url}`
  activeTab.value = 'feed'
  window.scrollTo({ top: 0, behavior: 'smooth' })
}

async function loadSuggestions() {
  if (!auth.isAuthenticated) return
  suggestionsLoading.value = true
  suggestionsError.value = null
  try {
    const data = await usersApi.suggestions(4)
    suggestions.value = data.items
  } catch (err) {
    suggestionsError.value = errorMessage(err, 'Suggestions are unavailable right now.')
  } finally {
    suggestionsLoading.value = false
  }
}

function onCreated(post: PostOut, media: MediaOut | null) {
  const profile = auth.profile
  if (!profile) return
  feed.prependPost(post, profile)
  if (media) {
    const item = feed.items.find((entry) => entry.post_id === post.post_id)
    if (item) item.media_url = media.url
  }
}

function onDeleted(postId: number) {
  feed.removePost(postId)
}

function setupObserver() {
  observer?.disconnect()
  if (!sentinel.value) return
  observer = new IntersectionObserver(
    (entries) => {
      if (entries.some((entry) => entry.isIntersecting)) {
        feed.load()
      }
    },
    { rootMargin: '400px 0px' },
  )
  observer.observe(sentinel.value)
}

function startPolling() {
  stopPolling()
  feedPollTimer = setInterval(() => {
    if (auth.isAuthenticated && document.visibilityState === 'visible') {
      const atTop = window.scrollY < 160
      feed.checkForUpdates(atTop)
    }
  }, 15000)

  newsPollTimer = setInterval(() => {
    if (document.visibilityState === 'visible') {
      loadLiveNews(true)
    }
  }, 30000)
}

function stopPolling() {
  if (feedPollTimer) {
    clearInterval(feedPollTimer)
    feedPollTimer = null
  }
  if (newsPollTimer) {
    clearInterval(newsPollTimer)
    newsPollTimer = null
  }
}

onMounted(async () => {
  loadLiveNews()
  startPolling()
  if (auth.isAuthenticated) {
    if (!feed.initialized) await feed.load(true)
    loadSuggestions()
  }
  await nextTick()
  setupObserver()
})

watch(
  () => auth.isAuthenticated,
  async (authenticated) => {
    if (authenticated) {
      feed.reset()
      await feed.load(true)
      loadSuggestions()
      await nextTick()
      setupObserver()
    } else {
      feed.reset()
      suggestions.value = []
    }
  },
)

onBeforeUnmount(() => {
  observer?.disconnect()
  stopPolling()
})
</script>

<template>
  <AppShell>
    <div v-if="showLanding" class="animate-fade">
      <section class="relative overflow-hidden rounded-3xl border border-ink-900/10 bg-ink-900 px-6 py-14 text-paper-100 sm:px-12 sm:py-20">
        <div
          class="pointer-events-none absolute inset-0 opacity-50"
          style="
            background-image:
              radial-gradient(700px 420px at 15% 0%, rgba(194, 75, 42, 0.5), transparent 60%),
              radial-gradient(600px 500px at 95% 100%, rgba(95, 115, 87, 0.45), transparent 60%);
          "
        />
        <div class="relative max-w-2xl">
          <p class="eyebrow text-accent-100">A quieter, real-time social news feed</p>
          <h1 class="mt-4 font-display text-4xl font-semibold leading-[1.05] text-balance sm:text-6xl">
            The news, without the noise machine.
          </h1>
          <p class="mt-5 max-w-xl text-base leading-7 text-paper-300 sm:text-lg">
            Brief is a live chronological social news feed. Read breaking headlines updating in
            real time, post your own news, and discuss with the voices you trust.
          </p>
          <div class="mt-8 flex flex-wrap items-center gap-3">
            <RouterLink to="/register" class="btn-accent px-6 py-3 text-base">
              Start reading <ArrowRight class="h-4 w-4" />
            </RouterLink>
            <RouterLink
              to="/login"
              class="btn border border-white/20 px-6 py-3 text-base text-paper-100 hover:bg-white/10"
            >
              Sign in
            </RouterLink>
          </div>
          <p class="mt-6 text-xs uppercase tracking-[0.2em] text-paper-300/70">
            Real-time news · Human moderated · Chronological feed
          </p>
        </div>
      </section>

      <section v-if="newsItems.length > 0" class="mt-8 card p-5">
        <div class="flex items-center justify-between gap-3">
          <div class="flex items-center gap-2">
            <span class="inline-flex h-2 w-2 rounded-full bg-accent-600 animate-pulse" />
            <h2 class="font-display text-xl font-semibold">Live News Wire</h2>
          </div>
          <button type="button" class="btn-quiet px-2.5 py-1 text-xs" @click="loadLiveNews()">
            <RefreshCw class="h-3.5 w-3.5" :class="{ 'animate-spin': newsLoading }" />
            Refresh
          </button>
        </div>
        <div class="mt-4 grid gap-3 sm:grid-cols-2">
          <a
            v-for="item in newsItems.slice(0, 4)"
            :key="item.id"
            :href="item.url"
            target="_blank"
            rel="noopener noreferrer"
            class="group rounded-xl border border-ink-900/10 bg-paper-50 p-4 transition hover:border-accent-500/40"
          >
            <div class="flex items-center justify-between text-xs text-ink-500">
              <span class="font-semibold uppercase tracking-wider text-accent-600">{{ item.source }}</span>
              <span>{{ timeAgo(item.published_at) }}</span>
            </div>
            <h3 class="mt-1.5 font-display text-base font-semibold leading-snug text-ink-900 group-hover:text-accent-600">
              {{ item.title }}
            </h3>
          </a>
        </div>
      </section>

      <section class="mt-8 grid gap-4 sm:grid-cols-3">
        <article class="card p-5">
          <Compass class="h-5 w-5 text-accent-600" />
          <h2 class="mt-3 font-display text-xl font-semibold">Follow, don't chase</h2>
          <p class="mt-1.5 text-sm leading-6 text-ink-600">
            Your home feed is built from the people you follow, newest first. No suggested
            posts injected between friends.
          </p>
        </article>
        <article class="card p-5">
          <ShieldCheck class="h-5 w-5 text-sage-600" />
          <h2 class="mt-3 font-display text-xl font-semibold">Moderation you can see</h2>
          <p class="mt-1.5 text-sm leading-6 text-ink-600">
            Reports are reviewed by people. Every hide and restore action is recorded in an
            immutable audit trail.
          </p>
        </article>
        <article class="card p-5">
          <BookOpen class="h-5 w-5 text-gold" />
          <h2 class="mt-3 font-display text-xl font-semibold">Built to be put down</h2>
          <p class="mt-1.5 text-sm leading-6 text-ink-600">
            Cursor pagination, no autoplay, no read receipts. When you reach the end, the
            feed ends.
          </p>
        </article>
      </section>
    </div>

    <div v-else class="grid gap-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
      <div class="min-w-0 space-y-4">
        <div class="mb-1 flex flex-wrap items-end justify-between gap-3">
          <div>
            <p class="eyebrow">Real-time news &amp; social feed</p>
            <h1 class="mt-1 font-display text-3xl font-semibold tracking-tight">Home</h1>
          </div>
          <div class="flex items-center gap-2">
            <button
              type="button"
              class="btn-quiet px-2.5 py-1.5 text-xs"
              :title="feed.liveEnabled ? 'Pause real-time updates' : 'Resume real-time updates'"
              @click="feed.liveEnabled = !feed.liveEnabled"
            >
              <Radio
                class="h-3.5 w-3.5"
                :class="feed.liveEnabled ? 'text-sage-600 animate-pulse' : 'text-ink-400'"
              />
              {{ feed.liveEnabled ? 'Live' : 'Paused' }}
            </button>
            <button
              type="button"
              class="btn-quiet px-2.5 py-1.5 text-xs"
              :disabled="activeTab === 'feed' ? feed.loading : newsLoading"
              @click="activeTab === 'feed' ? feed.load(true) : loadLiveNews()"
            >
              <RefreshCw
                class="h-3.5 w-3.5"
                :class="{ 'animate-spin': activeTab === 'feed' ? feed.loading : newsLoading }"
              />
              Refresh
            </button>
          </div>
        </div>

        <!-- Feed / Live News Tabs -->
        <div class="flex items-center gap-2 border-b border-ink-900/10 pb-2">
          <button
            type="button"
            class="rounded-full px-4 py-1.5 text-sm font-semibold transition"
            :class="
              activeTab === 'feed'
                ? 'bg-ink-900 text-paper-100'
                : 'text-ink-600 hover:bg-paper-200/70'
            "
            @click="activeTab = 'feed'"
          >
            Following Feed
          </button>
          <button
            type="button"
            class="inline-flex items-center gap-1.5 rounded-full px-4 py-1.5 text-sm font-semibold transition"
            :class="
              activeTab === 'news'
                ? 'bg-ink-900 text-paper-100'
                : 'text-ink-600 hover:bg-paper-200/70'
            "
            @click="activeTab = 'news'"
          >
            <Newspaper class="h-4 w-4" />
            Live News
            <span class="h-2 w-2 rounded-full bg-accent-500 animate-pulse" />
          </button>
        </div>

        <template v-if="activeTab === 'feed'">
          <PostComposer
            :prefill="composerPrefill"
            @created="onCreated"
            @clear-prefill="composerPrefill = null"
          />

          <button
            v-if="feed.pendingItems.length > 0"
            type="button"
            class="w-full rounded-xl border border-accent-500/30 bg-accent-500/10 px-4 py-2.5 text-center text-sm font-semibold text-accent-700 transition hover:bg-accent-500/20"
            @click="feed.applyPendingUpdates()"
          >
            {{ feed.pendingItems.length }} new {{ feed.pendingItems.length === 1 ? 'post' : 'posts' }} available — Click to load
          </button>

          <LoadingBlock v-if="feed.loading && feed.items.length === 0" :rows="3" label="Loading feed" />

          <div
            v-else-if="feed.error && feed.items.length === 0"
            class="card p-6 text-center"
            role="alert"
          >
            <p class="font-display text-xl font-semibold">The feed could not be loaded</p>
            <p class="mt-1.5 text-sm text-ink-600">{{ feed.error }}</p>
            <button type="button" class="btn-primary mt-4" @click="feed.load(true)">
              Try again
            </button>
          </div>

          <template v-else>
            <PostCard
              v-for="item in feed.items"
              :key="item.post_id"
              :item="item"
              @deleted="onDeleted"
            />

            <EmptyState
              v-if="feed.items.length === 0"
              :icon="Users"
              title="Your feed is quiet"
              description="Follow people, post breaking news above, or switch to the Live News tab to read real-time headlines."
            >
              <div class="flex flex-wrap justify-center gap-2">
                <button type="button" class="btn-primary" @click="activeTab = 'news'">
                  Read Live News
                </button>
                <RouterLink to="/search" class="btn-ghost">Find people</RouterLink>
              </div>
            </EmptyState>

            <div v-if="feed.items.length > 0" ref="sentinel" class="py-4 text-center">
              <button
                v-if="feed.nextCursor"
                type="button"
                class="btn-ghost"
                :disabled="feed.loading"
                @click="feed.load()"
              >
                <Loader2 v-if="feed.loading" class="h-4 w-4 animate-spin" />
                {{ feed.loading ? 'Loading…' : 'Load more' }}
              </button>
              <p v-else class="text-xs uppercase tracking-[0.18em] text-ink-500">
                You're all caught up
              </p>
              <p v-if="feed.error" class="mt-2 text-sm text-accent-700" role="alert">
                {{ feed.error }}
              </p>
            </div>
          </template>
        </template>

        <!-- Live News Tab -->
        <template v-else>
          <div class="flex flex-wrap items-center justify-between gap-2">
            <div class="flex flex-wrap gap-1.5">
              <button
                v-for="cat in NEWS_CATEGORIES"
                :key="cat.id"
                type="button"
                class="rounded-full px-3 py-1 text-xs font-semibold transition"
                :class="
                  newsCategory === cat.id
                    ? 'bg-accent-600 text-white'
                    : 'bg-paper-200/70 text-ink-700 hover:bg-paper-200'
                "
                @click="selectNewsCategory(cat.id)"
              >
                {{ cat.label }}
              </button>
            </div>
            <span v-if="newsUpdatedAt" class="text-xs text-ink-500">
              Updated {{ timeAgo(newsUpdatedAt) }}
            </span>
          </div>

          <LoadingBlock v-if="newsLoading && newsItems.length === 0" :rows="4" label="Loading live news" />

          <div v-else-if="newsError && newsItems.length === 0" class="card p-6 text-center" role="alert">
            <p class="font-display text-xl font-semibold">Live news unavailable</p>
            <p class="mt-1.5 text-sm text-ink-600">{{ newsError }}</p>
            <button type="button" class="btn-primary mt-4" @click="loadLiveNews()">Try again</button>
          </div>

          <div v-else class="space-y-3">
            <article v-for="item in newsItems" :key="item.id" class="card p-5 transition hover:border-ink-900/20">
              <div class="flex items-center justify-between gap-2 text-xs text-ink-500">
                <div class="flex items-center gap-2">
                  <span class="rounded-md bg-accent-500/10 px-2 py-0.5 font-semibold uppercase tracking-wider text-accent-700">
                    {{ item.source }}
                  </span>
                  <span class="uppercase">{{ item.category }}</span>
                </div>
                <span>{{ timeAgo(item.published_at) }}</span>
              </div>
              <h2 class="mt-2 font-display text-xl font-semibold leading-snug text-ink-900">
                {{ item.title }}
              </h2>
              <p class="mt-1.5 text-sm leading-6 text-ink-600">
                {{ item.summary }}
              </p>
              <div class="mt-3 flex flex-wrap items-center gap-3">
                <a
                  :href="item.url"
                  target="_blank"
                  rel="noopener noreferrer"
                  class="inline-flex items-center gap-1 text-xs font-semibold text-ink-700 hover:text-accent-600"
                >
                  Read full story <ExternalLink class="h-3.5 w-3.5" />
                </a>
                <button
                  type="button"
                  class="inline-flex items-center gap-1 text-xs font-semibold text-accent-600 hover:text-accent-700"
                  @click="shareNewsToFeed(item)"
                >
                  <Share2 class="h-3.5 w-3.5" /> Post to Feed
                </button>
              </div>
            </article>
          </div>
        </template>
      </div>

      <aside class="space-y-4 lg:sticky lg:top-24 lg:self-start">
        <section v-if="activeTab === 'feed' && newsItems.length > 0" class="card p-4">
          <div class="flex items-center justify-between">
            <div class="flex items-center gap-2">
              <span class="h-2 w-2 rounded-full bg-accent-600 animate-pulse" />
              <h2 class="font-display text-lg font-semibold">Live News Wire</h2>
            </div>
            <button
              type="button"
              class="text-xs font-semibold text-accent-600 hover:text-accent-700"
              @click="activeTab = 'news'"
            >
              See all
            </button>
          </div>
          <div class="mt-3 space-y-3">
            <div v-for="item in newsItems.slice(0, 4)" :key="item.id" class="border-b border-ink-900/10 pb-2.5 last:border-0 last:pb-0">
              <div class="flex items-center justify-between text-[11px] text-ink-500">
                <span class="font-semibold text-accent-600">{{ item.source }}</span>
                <span>{{ timeAgo(item.published_at) }}</span>
              </div>
              <a
                :href="item.url"
                target="_blank"
                rel="noopener noreferrer"
                class="mt-0.5 block text-sm font-medium leading-snug text-ink-900 hover:text-accent-600"
              >
                {{ item.title }}
              </a>
            </div>
          </div>
        </section>

        <section class="card p-4">
          <div class="flex items-center justify-between">
            <h2 class="font-display text-lg font-semibold">Who to follow</h2>
            <Sparkles class="h-4 w-4 text-gold" />
          </div>
          <div v-if="suggestionsLoading" class="mt-3 space-y-2">
            <div v-for="n in 3" :key="n" class="flex animate-pulse items-center gap-3 py-1.5">
              <div class="h-9 w-9 rounded-full bg-paper-200" />
              <div class="flex-1 space-y-1.5">
                <div class="h-2.5 w-24 rounded-full bg-paper-200" />
                <div class="h-2 w-16 rounded-full bg-paper-200/80" />
              </div>
            </div>
          </div>
          <div v-else-if="suggestions.length" class="mt-2 space-y-0.5">
            <UserRow
              v-for="user in suggestions"
              :key="user.user_id"
              :user="user"
              @changed="loadSuggestions"
            />
          </div>
          <p v-else class="mt-3 text-sm leading-6 text-ink-600">
            {{ suggestionsError || 'No suggestions yet. Search for people to follow.' }}
          </p>
          <RouterLink
            to="/search"
            class="mt-3 inline-flex items-center gap-1 text-xs font-semibold text-accent-600 hover:text-accent-700"
          >
            Discover more <ArrowRight class="h-3 w-3" />
          </RouterLink>
        </section>

        <section class="card p-4">
          <h2 class="font-display text-lg font-semibold">About Brief</h2>
          <p class="mt-2 text-sm leading-6 text-ink-600">
            A real-time social news feed built as eight independent services: auth, users,
            social graph, posts, feed, interactions, media and moderation.
          </p>
          <dl class="mt-3 grid grid-cols-2 gap-2 text-xs">
            <div class="rounded-lg bg-paper-200/60 px-2.5 py-2">
              <dt class="text-ink-500">Feed order</dt>
              <dd class="mt-0.5 font-semibold text-ink-800">Newest first</dd>
            </div>
            <div class="rounded-lg bg-paper-200/60 px-2.5 py-2">
              <dt class="text-ink-500">Updates</dt>
              <dd class="mt-0.5 font-semibold text-ink-800">Real-time live</dd>
            </div>
          </dl>
          <RouterLink
            v-if="auth.isModerator"
            to="/moderation"
            class="mt-3 inline-flex items-center gap-1.5 text-xs font-semibold text-sage-600 hover:text-sage-500"
          >
            <ShieldCheck class="h-3.5 w-3.5" /> Open moderation queue
          </RouterLink>
        </section>
      </aside>
    </div>
  </AppShell>
</template>
