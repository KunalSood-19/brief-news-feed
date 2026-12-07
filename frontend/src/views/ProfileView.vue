<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import {
  Ban,
  CalendarDays,
  FileText,
  Loader2,
  Lock,
  Pencil,
  ShieldAlert,
  Users,
} from 'lucide-vue-next'
import AppShell from '@/components/AppShell.vue'
import BaseModal from '@/components/BaseModal.vue'
import EmptyState from '@/components/EmptyState.vue'
import FollowButton from '@/components/FollowButton.vue'
import LoadingBlock from '@/components/LoadingBlock.vue'
import PostCard from '@/components/PostCard.vue'
import UserAvatar from '@/components/UserAvatar.vue'
import { usersApi } from '@/api/users'
import { postsApi } from '@/api/posts'
import { socialApi, type FollowItem } from '@/api/social'
import { errorMessage } from '@/api/errors'
import { useAuthStore } from '@/stores/auth'
import { useToastStore } from '@/stores/toast'
import { formatCount, formatDate } from '@/utils/time'
import type { FeedItem, PostOut, ProfileMeta } from '@/types'

const route = useRoute()
const auth = useAuthStore()
const toast = useToastStore()

const userId = computed(() => Number(route.params.userId))
const profile = ref<ProfileMeta | null>(null)
const loading = ref(true)
const error = ref<string | null>(null)

const posts = ref<FeedItem[]>([])
const postsCursor = ref<string | null>(null)
const postsLoading = ref(false)
const postsError = ref<string | null>(null)
const postsLoaded = ref(false)

const listModal = ref<'followers' | 'following' | null>(null)
const listItems = ref<FollowItem[]>([])
const listCursor = ref<string | null>(null)
const listLoading = ref(false)
const listError = ref<string | null>(null)

const blockOpen = ref(false)
const blockBusy = ref(false)

const isSelf = computed(() => profile.value?.is_self ?? auth.user?.user_id === userId.value)
const blocked = computed(() => profile.value?.blocked_by_me || profile.value?.blocked_me)
const avatarUrl = computed(() => profile.value?.profile_image_url ?? null)

function toFeedItem(post: PostOut): FeedItem {
  const author = profile.value
  return {
    post_id: post.post_id,
    body: post.body,
    media_url: post.media_url,
    created_at: post.created_at,
    author: {
      user_id: post.author_id,
      username: author?.username ?? `user${post.author_id}`,
      display_name: author?.display_name ?? 'Unknown',
      profile_image_url: author?.profile_image_url ?? null,
    },
    interactions: { likes_count: 0, comments_count: 0, liked_by_me: false },
    is_own: post.author_id === auth.user?.user_id,
  }
}

async function loadProfile() {
  loading.value = true
  error.value = null
  postsLoaded.value = false
  posts.value = []
  postsCursor.value = null
  try {
    profile.value = await usersApi.get(userId.value)
    if (!blocked.value) {
      await loadPosts(true)
    }
  } catch (err) {
    error.value = errorMessage(err, 'This profile could not be loaded.')
    profile.value = null
  } finally {
    loading.value = false
  }
}

async function loadPosts(reset = false) {
  if (postsLoading.value) return
  if (!reset && !postsCursor.value) return
  postsLoading.value = true
  postsError.value = null
  try {
    const data = await postsApi.byAuthor(userId.value, reset ? null : postsCursor.value)
    const mapped = data.items.map(toFeedItem)
    if (reset) {
      posts.value = mapped
    } else {
      const seen = new Set(posts.value.map((item) => item.post_id))
      posts.value = [...posts.value, ...mapped.filter((item) => !seen.has(item.post_id))]
    }
    postsCursor.value = data.next_cursor
    postsLoaded.value = true
  } catch (err) {
    postsError.value = errorMessage(err, 'Posts could not be loaded.')
  } finally {
    postsLoading.value = false
  }
}

async function refreshProfile() {
  try {
    profile.value = await usersApi.get(userId.value)
    if (blocked.value) {
      posts.value = []
    } else if (!postsLoaded.value) {
      await loadPosts(true)
    }
  } catch {
    // Keep the current profile visible if the refresh fails.
  }
}

async function openList(kind: 'followers' | 'following') {
  listModal.value = kind
  listItems.value = []
  listCursor.value = null
  listError.value = null
  await loadList(true)
}

async function loadList(reset = false) {
  if (!listModal.value || listLoading.value) return
  if (!reset && !listCursor.value) return
  listLoading.value = true
  listError.value = null
  try {
    const data =
      listModal.value === 'followers'
        ? await socialApi.followers(userId.value, reset ? null : listCursor.value)
        : await socialApi.following(userId.value, reset ? null : listCursor.value)
    if (reset) {
      listItems.value = data.items
    } else {
      const seen = new Set(listItems.value.map((item) => item.user.user_id))
      listItems.value = [
        ...listItems.value,
        ...data.items.filter((item) => !seen.has(item.user.user_id)),
      ]
    }
    listCursor.value = data.next_cursor
  } catch (err) {
    listError.value = errorMessage(err, 'This list could not be loaded.')
  } finally {
    listLoading.value = false
  }
}

async function blockUser() {
  if (blockBusy.value) return
  blockBusy.value = true
  try {
    await socialApi.block(userId.value)
    blockOpen.value = false
    toast.success('User blocked. Their posts and follow relationship are gone.')
    await loadProfile()
  } catch (err) {
    toast.error(errorMessage(err, 'The user could not be blocked.'))
  } finally {
    blockBusy.value = false
  }
}

async function unblockUser() {
  try {
    await socialApi.unblock(userId.value)
    toast.success('User unblocked.')
    await loadProfile()
  } catch (err) {
    toast.error(errorMessage(err, 'The user could not be unblocked.'))
  }
}

function onDeleted(postId: number) {
  posts.value = posts.value.filter((item) => item.post_id !== postId)
}

onMounted(loadProfile)
watch(userId, loadProfile)
</script>

<template>
  <AppShell>
    <div class="mx-auto max-w-3xl">
      <LoadingBlock v-if="loading" :rows="2" label="Loading profile" />

      <div v-else-if="error || !profile" class="card p-8 text-center" role="alert">
        <EmptyState
          :icon="ShieldAlert"
          title="Profile unavailable"
          :description="error || 'This account may not exist.'"
        >
          <RouterLink to="/search" class="btn-primary">Find someone else</RouterLink>
        </EmptyState>
      </div>

      <template v-else>
        <section class="card overflow-hidden">
          <div class="h-28 bg-ink-900 sm:h-32" aria-hidden="true">
            <div
              class="h-full w-full opacity-60"
              style="
                background-image:
                  radial-gradient(420px 200px at 20% 0%, rgba(194, 75, 42, 0.55), transparent 65%),
                  radial-gradient(360px 220px at 90% 100%, rgba(95, 115, 87, 0.55), transparent 65%);
              "
            />
          </div>
          <div class="px-5 pb-5 sm:px-7">
            <div class="-mt-12 flex items-end justify-between gap-3">
              <UserAvatar
                :name="profile.display_name"
                :image-url="avatarUrl"
                size="xl"
                class="ring-4 ring-paper-50"
              />
              <div class="mb-1 flex flex-wrap items-center gap-2">
                <RouterLink v-if="isSelf" to="/settings" class="btn-ghost">
                  <Pencil class="h-4 w-4" /> Edit profile
                </RouterLink>
                <template v-else>
                  <FollowButton
                    v-if="!profile.blocked_me"
                    :user-id="profile.user_id"
                    :following="profile.following"
                    @changed="refreshProfile"
                  />
                  <button
                    v-if="profile.blocked_by_me"
                    type="button"
                    class="btn-ghost"
                    @click="unblockUser"
                  >
                    <Ban class="h-4 w-4" /> Unblock
                  </button>
                  <button
                    v-else-if="!profile.blocked_me"
                    type="button"
                    class="btn-quiet text-accent-700 hover:bg-accent-50"
                    @click="blockOpen = true"
                  >
                    <Ban class="h-4 w-4" /> Block
                  </button>
                </template>
              </div>
            </div>

            <div class="mt-4">
              <h1 class="font-display text-3xl font-semibold tracking-tight">
                {{ profile.display_name }}
              </h1>
              <p class="mt-0.5 text-sm text-ink-500">@{{ profile.username }}</p>
              <p v-if="profile.bio" class="mt-3 whitespace-pre-wrap text-[15px] leading-7 text-ink-700">
                {{ profile.bio }}
              </p>
              <p v-else-if="isSelf" class="mt-3 text-sm text-ink-500">
                Add a short bio in settings so people know what you write about.
              </p>
              <div class="mt-3 flex flex-wrap items-center gap-x-5 gap-y-2 text-sm text-ink-600">
                <span class="inline-flex items-center gap-1.5">
                  <CalendarDays class="h-4 w-4 text-ink-400" />
                  Joined {{ formatDate(profile.created_at) }}
                </span>
                <button
                  type="button"
                  class="inline-flex items-center gap-1.5 hover:text-ink-900"
                  @click="openList('following')"
                >
                  <strong class="text-ink-900">{{ formatCount(profile.following_count) }}</strong>
                  following
                </button>
                <button
                  type="button"
                  class="inline-flex items-center gap-1.5 hover:text-ink-900"
                  @click="openList('followers')"
                >
                  <strong class="text-ink-900">{{ formatCount(profile.followers_count) }}</strong>
                  followers
                </button>
              </div>
            </div>
          </div>
        </section>

        <section v-if="profile.blocked_by_me" class="card mt-4 p-6 text-center">
          <Lock class="mx-auto h-6 w-6 text-ink-500" />
          <h2 class="mt-3 font-display text-xl font-semibold">You blocked this account</h2>
          <p class="mt-1.5 text-sm text-ink-600">
            Their posts are hidden and you no longer follow each other.
          </p>
          <button type="button" class="btn-ghost mt-4" @click="unblockUser">
            <Ban class="h-4 w-4" /> Unblock
          </button>
        </section>

        <section v-else-if="profile.blocked_me" class="card mt-4 p-6 text-center">
          <Lock class="mx-auto h-6 w-6 text-ink-500" />
          <h2 class="mt-3 font-display text-xl font-semibold">This account is private to you</h2>
          <p class="mt-1.5 text-sm text-ink-600">
            You cannot follow or view posts from this account because it has blocked you.
          </p>
        </section>

        <section v-else class="mt-5">
          <div class="mb-3 flex items-center justify-between">
            <h2 class="font-display text-xl font-semibold">Posts</h2>
            <span class="chip"><FileText class="h-3.5 w-3.5" /> {{ posts.length }} shown</span>
          </div>

          <LoadingBlock v-if="postsLoading && posts.length === 0" :rows="2" label="Loading posts" />

          <div v-else-if="postsError && posts.length === 0" class="card p-6 text-center" role="alert">
            <p class="font-display text-lg font-semibold">Posts could not be loaded</p>
            <p class="mt-1 text-sm text-ink-600">{{ postsError }}</p>
            <button type="button" class="btn-primary mt-4" @click="loadPosts(true)">
              Try again
            </button>
          </div>

          <template v-else>
            <div class="space-y-4">
              <PostCard
                v-for="item in posts"
                :key="item.post_id"
                :item="item"
                @deleted="onDeleted"
              />
            </div>
            <EmptyState
              v-if="postsLoaded && posts.length === 0"
              :icon="FileText"
              :title="isSelf ? 'You have not posted yet' : 'No posts yet'"
              :description="
                isSelf
                  ? 'Your posts will appear here. Head to the home feed to publish your first one.'
                  : 'When this account posts, it will appear here.'
              "
            >
              <RouterLink v-if="isSelf" to="/" class="btn-primary">Write a post</RouterLink>
            </EmptyState>

            <div v-if="posts.length > 0" class="mt-4 text-center">
              <button
                v-if="postsCursor"
                type="button"
                class="btn-ghost"
                :disabled="postsLoading"
                @click="loadPosts()"
              >
                <Loader2 v-if="postsLoading" class="h-4 w-4 animate-spin" />
                {{ postsLoading ? 'Loading…' : 'Load more posts' }}
              </button>
              <p v-else class="text-xs uppercase tracking-[0.18em] text-ink-500">
                End of posts
              </p>
            </div>
          </template>
        </section>
      </template>
    </div>

    <BaseModal
      :open="Boolean(listModal)"
      :title="listModal === 'followers' ? 'Followers' : 'Following'"
      :description="profile ? `@${profile.username}` : ''"
      @close="listModal = null"
    >
      <div v-if="listError" class="rounded-xl bg-accent-50 px-3 py-2 text-sm text-accent-700" role="alert">
        {{ listError }}
      </div>
      <div v-else-if="listLoading && listItems.length === 0" class="space-y-2">
        <div v-for="n in 4" :key="n" class="flex animate-pulse items-center gap-3 py-1.5">
          <div class="h-9 w-9 rounded-full bg-paper-200" />
          <div class="h-2.5 w-32 rounded-full bg-paper-200" />
        </div>
      </div>
      <div v-else-if="listItems.length" class="max-h-80 space-y-1 overflow-y-auto">
        <RouterLink
          v-for="entry in listItems"
          :key="entry.user.user_id"
          :to="{ name: 'profile', params: { userId: entry.user.user_id } }"
          class="flex items-center gap-3 rounded-xl px-2 py-2 transition hover:bg-paper-200/60"
          @click="listModal = null"
        >
          <UserAvatar
            :name="entry.user.display_name"
            :image-url="entry.user.profile_image_url"
            size="sm"
          />
          <div class="min-w-0">
            <p class="truncate text-sm font-semibold">{{ entry.user.display_name }}</p>
            <p class="truncate text-xs text-ink-500">@{{ entry.user.username }}</p>
          </div>
        </RouterLink>
        <button
          v-if="listCursor"
          type="button"
          class="btn-quiet w-full"
          :disabled="listLoading"
          @click="loadList()"
        >
          <Loader2 v-if="listLoading" class="h-4 w-4 animate-spin" />
          Load more
        </button>
      </div>
      <EmptyState
        v-else
        :icon="Users"
        :title="listModal === 'followers' ? 'No followers yet' : 'Not following anyone yet'"
        description="Follow lists appear here as the graph grows."
      />
    </BaseModal>

    <BaseModal
      :open="blockOpen"
      title="Block this account?"
      :description="`You will no longer see @${profile?.username ?? ''} and any follow relationship is removed.`"
      width="sm"
      @close="blockOpen = false"
    >
      <div class="flex justify-end gap-2">
        <button type="button" class="btn-ghost" @click="blockOpen = false">Cancel</button>
        <button type="button" class="btn-accent" :disabled="blockBusy" @click="blockUser">
          <Ban class="h-4 w-4" />
          {{ blockBusy ? 'Blocking…' : 'Block account' }}
        </button>
      </div>
    </BaseModal>
  </AppShell>
</template>
