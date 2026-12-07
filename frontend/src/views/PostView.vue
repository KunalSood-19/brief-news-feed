<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  ArrowLeft,
  CornerDownRight,
  Loader2,
  MessageCircle,
  Pencil,
  Save,
  ShieldAlert,
  Trash2,
  X,
} from 'lucide-vue-next'
import AppShell from '@/components/AppShell.vue'
import BaseModal from '@/components/BaseModal.vue'
import EmptyState from '@/components/EmptyState.vue'
import LoadingBlock from '@/components/LoadingBlock.vue'
import PostCard from '@/components/PostCard.vue'
import UserAvatar from '@/components/UserAvatar.vue'
import { postsApi } from '@/api/posts'
import { usersApi } from '@/api/users'
import { interactionsApi } from '@/api/interactions'
import { errorMessage } from '@/api/errors'
import { useAuthStore } from '@/stores/auth'
import { useToastStore } from '@/stores/toast'
import { timeAgo } from '@/utils/time'
import type { CommentOut, FeedItem, InteractionSummary, PostOut, ProfileMeta } from '@/types'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const toast = useToastStore()

const postId = computed(() => Number(route.params.postId))
const post = ref<PostOut | null>(null)
const author = ref<ProfileMeta | null>(null)
const summary = ref<InteractionSummary>({ likes_count: 0, comments_count: 0, liked_by_me: false })
const loading = ref(true)
const error = ref<string | null>(null)

const comments = ref<CommentOut[]>([])
const commentsCursor = ref<string | null>(null)
const commentsLoading = ref(false)
const commentsError = ref<string | null>(null)
const commentBody = ref('')
const commentSubmitting = ref(false)

const editing = ref(false)
const editBody = ref('')
const saving = ref(false)
const deleteOpen = ref(false)
const deleting = ref(false)

const item = computed<FeedItem | null>(() => {
  if (!post.value) return null
  return {
    post_id: post.value.post_id,
    body: post.value.body,
    media_url: post.value.media_url,
    created_at: post.value.created_at,
    author: {
      user_id: post.value.author_id,
      username: author.value?.username ?? `user${post.value.author_id}`,
      display_name: author.value?.display_name ?? 'Unknown',
      profile_image_url: author.value?.profile_image_url ?? null,
    },
    interactions: summary.value,
    is_own: post.value.author_id === auth.user?.user_id,
  }
})

const own = computed(() => post.value?.author_id === auth.user?.user_id)

async function loadPost() {
  loading.value = true
  error.value = null
  post.value = null
  author.value = null
  comments.value = []
  commentsCursor.value = null
  try {
    const loaded = await postsApi.get(postId.value)
    post.value = loaded
    editBody.value = loaded.body ?? ''
    const [profileResult, summaryResult] = await Promise.allSettled([
      usersApi.get(loaded.author_id),
      interactionsApi.summary(loaded.post_id),
    ])
    if (profileResult.status === 'fulfilled') author.value = profileResult.value
    if (summaryResult.status === 'fulfilled') summary.value = summaryResult.value
    await loadComments(true)
  } catch (err) {
    error.value = errorMessage(err, 'This post could not be loaded.')
  } finally {
    loading.value = false
  }
}

async function loadComments(reset = false) {
  if (commentsLoading.value) return
  if (!reset && !commentsCursor.value) return
  commentsLoading.value = true
  commentsError.value = null
  try {
    const data = await interactionsApi.comments(postId.value, reset ? null : commentsCursor.value)
    if (reset) {
      comments.value = data.items
    } else {
      const seen = new Set(comments.value.map((comment) => comment.comment_id))
      comments.value = [
        ...comments.value,
        ...data.items.filter((comment) => !seen.has(comment.comment_id)),
      ]
    }
    commentsCursor.value = data.next_cursor
  } catch (err) {
    commentsError.value = errorMessage(err, 'Comments could not be loaded.')
  } finally {
    commentsLoading.value = false
  }
}

async function submitComment() {
  const body = commentBody.value.trim()
  if (!body || commentSubmitting.value) return
  commentSubmitting.value = true
  try {
    const created = await interactionsApi.createComment(postId.value, body)
    comments.value = [created, ...comments.value]
    summary.value = {
      ...summary.value,
      comments_count: summary.value.comments_count + 1,
    }
    commentBody.value = ''
    toast.success('Comment posted.')
  } catch (err) {
    toast.error(errorMessage(err, 'The comment could not be posted.'))
  } finally {
    commentSubmitting.value = false
  }
}

async function deleteComment(comment: CommentOut) {
  try {
    await interactionsApi.deleteComment(comment.comment_id)
    comments.value = comments.value.filter((entry) => entry.comment_id !== comment.comment_id)
    summary.value = {
      ...summary.value,
      comments_count: Math.max(0, summary.value.comments_count - 1),
    }
    toast.success('Comment deleted.')
  } catch (err) {
    toast.error(errorMessage(err, 'The comment could not be deleted.'))
  }
}

function onInteractions(value: InteractionSummary) {
  summary.value = value
}

async function saveEdit() {
  if (!post.value || saving.value) return
  saving.value = true
  try {
    const updated = await postsApi.update(post.value.post_id, {
      body: editBody.value.trim() || null,
      media_id: post.value.media_id,
    })
    post.value = updated
    editing.value = false
    toast.success('Post updated.')
  } catch (err) {
    toast.error(errorMessage(err, 'The post could not be updated.'))
  } finally {
    saving.value = false
  }
}

async function deletePost() {
  if (!post.value || deleting.value) return
  deleting.value = true
  try {
    await postsApi.remove(post.value.post_id)
    toast.success('Post deleted.')
    router.replace('/')
  } catch (err) {
    toast.error(errorMessage(err, 'The post could not be deleted.'))
  } finally {
    deleting.value = false
  }
}

function canDeleteComment(comment: CommentOut) {
  return comment.author_id === auth.user?.user_id || auth.isModerator
}

onMounted(loadPost)
watch(postId, loadPost)
</script>

<template>
  <AppShell>
    <div class="mx-auto max-w-2xl">
      <button type="button" class="btn-quiet mb-4 px-2 py-1.5 text-sm" @click="router.back()">
        <ArrowLeft class="h-4 w-4" /> Back
      </button>

      <LoadingBlock v-if="loading" :rows="2" label="Loading post" />

      <div v-else-if="error || !item" class="card p-8 text-center" role="alert">
        <EmptyState
          :icon="ShieldAlert"
          title="Post unavailable"
          :description="
            error ||
            'It may have been deleted, hidden by a moderator, or posted by someone who blocked you.'
          "
        >
          <RouterLink to="/" class="btn-primary">Return to feed</RouterLink>
        </EmptyState>
      </div>

      <template v-else>
        <PostCard :item="item" detail @changed="onInteractions" @deleted="router.replace('/')" />

        <div v-if="own" class="mt-3 flex justify-end gap-2">
          <button v-if="!editing" type="button" class="btn-ghost" @click="editing = true">
            <Pencil class="h-4 w-4" /> Edit post
          </button>
          <button type="button" class="btn-quiet text-accent-700 hover:bg-accent-50" @click="deleteOpen = true">
            <Trash2 class="h-4 w-4" /> Delete
          </button>
        </div>

        <section v-if="editing" class="card mt-3 p-4 sm:p-5">
          <h2 class="font-display text-lg font-semibold">Edit post</h2>
          <textarea
            v-model="editBody"
            rows="4"
            maxlength="1000"
            class="field mt-3 resize-none"
            aria-label="Edit post text"
          />
          <div class="mt-3 flex justify-end gap-2">
            <button type="button" class="btn-ghost" @click="editing = false">
              <X class="h-4 w-4" /> Cancel
            </button>
            <button type="button" class="btn-primary" :disabled="saving" @click="saveEdit">
              <Loader2 v-if="saving" class="h-4 w-4 animate-spin" />
              <Save v-else class="h-4 w-4" />
              {{ saving ? 'Saving…' : 'Save changes' }}
            </button>
          </div>
        </section>

        <section class="card mt-4 p-4 sm:p-5" aria-labelledby="comments-heading">
          <div class="flex items-center gap-2">
            <MessageCircle class="h-5 w-5 text-ink-500" />
            <h2 id="comments-heading" class="font-display text-xl font-semibold">Comments</h2>
            <span class="chip ml-auto">{{ summary.comments_count }}</span>
          </div>

          <form class="mt-4 flex gap-3" @submit.prevent="submitComment">
            <UserAvatar
              :name="auth.profile?.display_name || auth.user?.username || 'You'"
              :image-url="auth.profile?.profile_image_url ?? null"
              size="sm"
              class="mt-0.5"
            />
            <div class="min-w-0 flex-1">
              <label for="comment-body" class="sr-only">Write a comment</label>
              <textarea
                id="comment-body"
                v-model="commentBody"
                rows="2"
                maxlength="1000"
                class="field resize-none"
                placeholder="Add a considered reply…"
                @keydown.ctrl.enter="submitComment"
                @keydown.meta.enter="submitComment"
              />
              <div class="mt-2 flex items-center justify-between">
                <span class="text-xs text-ink-500">{{ commentBody.length }}/1000</span>
                <button
                  type="submit"
                  class="btn-primary px-3.5 py-1.5 text-xs"
                  :disabled="commentSubmitting || !commentBody.trim()"
                >
                  <Loader2 v-if="commentSubmitting" class="h-3.5 w-3.5 animate-spin" />
                  {{ commentSubmitting ? 'Posting…' : 'Comment' }}
                </button>
              </div>
            </div>
          </form>

          <div class="mt-5 space-y-3">
            <div v-if="commentsLoading && comments.length === 0" class="space-y-2">
              <div v-for="n in 3" :key="n" class="flex animate-pulse gap-3">
                <div class="h-8 w-8 rounded-full bg-paper-200" />
                <div class="flex-1 space-y-1.5">
                  <div class="h-2.5 w-28 rounded-full bg-paper-200" />
                  <div class="h-2.5 w-2/3 rounded-full bg-paper-200/80" />
                </div>
              </div>
            </div>

            <p v-else-if="commentsError" class="rounded-xl bg-accent-50 px-3 py-2 text-sm text-accent-700" role="alert">
              {{ commentsError }}
            </p>

            <div
              v-for="comment in comments"
              :key="comment.comment_id"
              class="group flex gap-3 rounded-xl px-1 py-2"
            >
              <RouterLink
                :to="{ name: 'profile', params: { userId: comment.author_id } }"
                class="shrink-0"
              >
                <UserAvatar
                  :name="comment.author?.display_name || `user${comment.author_id}`"
                  :image-url="comment.author?.profile_image_url ?? null"
                  size="sm"
                />
              </RouterLink>
              <div class="min-w-0 flex-1">
                <div class="flex flex-wrap items-baseline gap-x-2">
                  <RouterLink
                    :to="{ name: 'profile', params: { userId: comment.author_id } }"
                    class="text-sm font-semibold text-ink-900 hover:text-accent-600"
                  >
                    {{ comment.author?.display_name || `user${comment.author_id}` }}
                  </RouterLink>
                  <span class="text-xs text-ink-500">@{{ comment.author?.username || 'unknown' }}</span>
                  <span class="text-xs text-ink-400">· {{ timeAgo(comment.created_at) }}</span>
                  <button
                    v-if="canDeleteComment(comment)"
                    type="button"
                    class="ml-auto rounded-full p-1 text-ink-400 opacity-0 transition hover:bg-accent-50 hover:text-accent-600 group-hover:opacity-100 focus-visible:opacity-100"
                    aria-label="Delete comment"
                    @click="deleteComment(comment)"
                  >
                    <Trash2 class="h-3.5 w-3.5" />
                  </button>
                </div>
                <p class="mt-0.5 whitespace-pre-wrap break-words text-sm leading-6 text-ink-700">
                  {{ comment.body }}
                </p>
              </div>
            </div>

            <EmptyState
              v-if="!commentsLoading && comments.length === 0 && !commentsError"
              :icon="CornerDownRight"
              title="No comments yet"
              description="Start the conversation with something useful."
            />

            <button
              v-if="commentsCursor"
              type="button"
              class="btn-quiet w-full text-xs"
              :disabled="commentsLoading"
              @click="loadComments()"
            >
              <Loader2 v-if="commentsLoading" class="h-3.5 w-3.5 animate-spin" />
              {{ commentsLoading ? 'Loading…' : 'Load earlier comments' }}
            </button>
          </div>
        </section>
      </template>
    </div>

    <BaseModal
      :open="deleteOpen"
      title="Delete this post?"
      description="This removes the post, its comments and reactions. This cannot be undone."
      width="sm"
      @close="deleteOpen = false"
    >
      <div class="flex justify-end gap-2">
        <button type="button" class="btn-ghost" @click="deleteOpen = false">Keep post</button>
        <button type="button" class="btn-accent" :disabled="deleting" @click="deletePost">
          <Trash2 class="h-4 w-4" />
          {{ deleting ? 'Deleting…' : 'Delete' }}
        </button>
      </div>
    </BaseModal>
  </AppShell>
</template>
