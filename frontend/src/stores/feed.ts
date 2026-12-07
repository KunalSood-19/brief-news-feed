import { ref } from 'vue'
import { defineStore } from 'pinia'
import { feedApi } from '@/api/feed'
import { errorMessage } from '@/api/errors'
import type { FeedItem, InteractionSummary, PostOut, ProfileMeta } from '@/types'

export const useFeedStore = defineStore('feed', () => {
  const items = ref<FeedItem[]>([])
  const nextCursor = ref<string | null>(null)
  const loading = ref(false)
  const error = ref<string | null>(null)
  const initialized = ref(false)
  const liveEnabled = ref(true)
  const pendingItems = ref<FeedItem[]>([])
  const lastUpdated = ref<string | null>(null)

  async function load(reset = false) {
    if (loading.value) return
    if (!reset && initialized.value && !nextCursor.value) return
    loading.value = true
    error.value = null
    try {
      const data = await feedApi.home(reset ? null : nextCursor.value)
      if (reset) {
        items.value = data.items
        pendingItems.value = []
      } else {
        const seen = new Set(items.value.map((item) => item.post_id))
        items.value = [...items.value, ...data.items.filter((item) => !seen.has(item.post_id))]
      }
      nextCursor.value = data.next_cursor
      initialized.value = true
      lastUpdated.value = new Date().toISOString()
    } catch (err) {
      error.value = errorMessage(err, 'The feed could not be loaded.')
    } finally {
      loading.value = false
    }
  }

  async function checkForUpdates(autoPrepend = false) {
    if (!initialized.value || loading.value || !liveEnabled.value) return
    try {
      const data = await feedApi.home(null)
      const existing = new Set(items.value.map((item) => item.post_id))
      const fresh = data.items.filter((item) => !existing.has(item.post_id))
      lastUpdated.value = new Date().toISOString()
      if (fresh.length === 0) return
      if (autoPrepend) {
        items.value = [...fresh, ...items.value]
        pendingItems.value = []
      } else {
        pendingItems.value = fresh
      }
    } catch {
      // Background polling failures stay silent so reading is never interrupted.
    }
  }

  function applyPendingUpdates() {
    if (pendingItems.value.length === 0) return
    const existing = new Set(items.value.map((item) => item.post_id))
    const fresh = pendingItems.value.filter((item) => !existing.has(item.post_id))
    items.value = [...fresh, ...items.value]
    pendingItems.value = []
  }

  function prependPost(post: PostOut, profile: ProfileMeta) {
    if (items.value.some((item) => item.post_id === post.post_id)) return
    items.value.unshift({
      post_id: post.post_id,
      body: post.body,
      media_url: post.media_url,
      created_at: post.created_at,
      author: {
        user_id: profile.user_id,
        username: profile.username,
        display_name: profile.display_name,
        profile_image_url: profile.profile_image_url,
      },
      interactions: { likes_count: 0, comments_count: 0, liked_by_me: false },
      is_own: true,
    })
  }

  function updateInteractions(postId: number, interactions: InteractionSummary) {
    const item = items.value.find((entry) => entry.post_id === postId)
    if (item) item.interactions = interactions
  }

  function updatePost(postId: number, body: string | null, mediaUrl: string | null) {
    const item = items.value.find((entry) => entry.post_id === postId)
    if (item) {
      item.body = body
      item.media_url = mediaUrl
    }
  }

  function removePost(postId: number) {
    items.value = items.value.filter((item) => item.post_id !== postId)
  }

  function reset() {
    items.value = []
    nextCursor.value = null
    initialized.value = false
    error.value = null
    pendingItems.value = []
    lastUpdated.value = null
  }

  return {
    items,
    nextCursor,
    loading,
    error,
    initialized,
    liveEnabled,
    pendingItems,
    lastUpdated,
    load,
    checkForUpdates,
    applyPendingUpdates,
    prependPost,
    updateInteractions,
    updatePost,
    removePost,
    reset,
  }
})
