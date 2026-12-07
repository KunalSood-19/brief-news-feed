<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  Flag,
  Heart,
  MessageCircle,
  MoreHorizontal,
  Pencil,
  Trash2,
} from 'lucide-vue-next'
import type { FeedItem, InteractionSummary } from '@/types'
import { interactionsApi } from '@/api/interactions'
import { postsApi } from '@/api/posts'
import { errorMessage } from '@/api/errors'
import { useAuthStore } from '@/stores/auth'
import { useToastStore } from '@/stores/toast'
import { timeAgo } from '@/utils/time'
import UserAvatar from './UserAvatar.vue'
import MediaImage from './MediaImage.vue'
import ReportDialog from './ReportDialog.vue'
import BaseModal from './BaseModal.vue'

const props = defineProps<{ item: FeedItem; detail?: boolean }>()
const emit = defineEmits<{ deleted: [postId: number]; changed: [interactions: InteractionSummary] }>()

const auth = useAuthStore()
const toast = useToastStore()
const router = useRouter()

const liking = ref(false)
const reportOpen = ref(false)
const confirmOpen = ref(false)
const deleting = ref(false)
const menuOpen = ref(false)
const interactions = ref({ ...props.item.interactions })

watch(
  () => props.item.interactions,
  (value) => {
    interactions.value = { ...value }
  },
  { deep: true },
)

const own = computed(() => props.item.is_own || auth.user?.user_id === props.item.author.user_id)
const profileLink = computed(() => ({
  name: 'profile',
  params: { userId: props.item.author.user_id },
}))
const postLink = computed(() => ({ name: 'post', params: { postId: props.item.post_id } }))

async function toggleLike() {
  if (!auth.isAuthenticated) {
    router.push({ name: 'login', query: { redirect: router.currentRoute.value.fullPath } })
    return
  }
  if (liking.value) return
  liking.value = true
  const wasLiked = interactions.value.liked_by_me
  interactions.value = {
    ...interactions.value,
    liked_by_me: !wasLiked,
    likes_count: Math.max(0, interactions.value.likes_count + (wasLiked ? -1 : 1)),
  }
  try {
    const result = wasLiked
      ? await interactionsApi.unlike(props.item.post_id)
      : await interactionsApi.like(props.item.post_id)
    interactions.value = {
      ...interactions.value,
      liked_by_me: result.liked,
      likes_count: result.likes_count,
    }
    emit('changed', { ...interactions.value })
  } catch (err) {
    interactions.value = { ...interactions.value, liked_by_me: wasLiked }
    interactions.value.likes_count = Math.max(
      0,
      interactions.value.likes_count + (wasLiked ? 1 : -1),
    )
    toast.error(errorMessage(err, 'The reaction could not be saved.'))
  } finally {
    liking.value = false
  }
}

async function removePost() {
  if (deleting.value) return
  deleting.value = true
  try {
    await postsApi.remove(props.item.post_id)
    toast.success('Post deleted.')
    confirmOpen.value = false
    emit('deleted', props.item.post_id)
  } catch (err) {
    toast.error(errorMessage(err, 'The post could not be deleted.'))
  } finally {
    deleting.value = false
  }
}

function openReport() {
  menuOpen.value = false
  if (!auth.isAuthenticated) {
    router.push({ name: 'login', query: { redirect: router.currentRoute.value.fullPath } })
    return
  }
  reportOpen.value = true
}
</script>

<template>
  <article
    class="card group relative p-4 transition hover:border-ink-900/20 sm:p-5"
    :aria-labelledby="`post-${item.post_id}-author`"
  >
    <header class="flex items-start gap-3">
      <RouterLink :to="profileLink" class="shrink-0">
        <UserAvatar
          :name="item.author.display_name"
          :image-url="item.author.profile_image_url"
          size="md"
        />
      </RouterLink>
      <div class="min-w-0 flex-1">
        <div class="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
          <RouterLink
            :to="profileLink"
            :id="`post-${item.post_id}-author`"
            class="truncate font-semibold text-ink-900 hover:text-accent-600"
          >
            {{ item.author.display_name }}
          </RouterLink>
          <RouterLink
            :to="profileLink"
            class="truncate text-sm text-ink-500 hover:text-ink-700"
          >
            @{{ item.author.username }}
          </RouterLink>
          <span class="text-ink-300" aria-hidden="true">·</span>
          <RouterLink :to="postLink" class="text-xs text-ink-500 hover:text-ink-700">
            <time :datetime="item.created_at">{{ timeAgo(item.created_at) }}</time>
          </RouterLink>
        </div>
      </div>

      <div class="relative">
        <button
          type="button"
          class="rounded-full p-1.5 text-ink-500 opacity-70 transition hover:bg-paper-200 hover:text-ink-900 group-hover:opacity-100"
          aria-label="Post options"
          :aria-expanded="menuOpen"
          @click="menuOpen = !menuOpen"
        >
          <MoreHorizontal class="h-5 w-5" />
        </button>
        <Transition
          enter-active-class="transition duration-150 ease-out"
          enter-from-class="-translate-y-1 opacity-0"
          leave-active-class="transition duration-100 ease-in"
          leave-to-class="-translate-y-1 opacity-0"
        >
          <div
            v-if="menuOpen"
            class="absolute right-0 top-full z-10 mt-1 w-44 overflow-hidden rounded-xl border border-ink-900/10 bg-paper-50 p-1 shadow-lift"
            role="menu"
          >
            <RouterLink
              :to="postLink"
              class="flex items-center gap-2 rounded-lg px-2.5 py-2 text-sm text-ink-700 hover:bg-paper-200/80"
              role="menuitem"
              @click="menuOpen = false"
            >
              <MessageCircle class="h-4 w-4" /> Open post
            </RouterLink>
            <RouterLink
              v-if="own"
              :to="postLink"
              class="flex items-center gap-2 rounded-lg px-2.5 py-2 text-sm text-ink-700 hover:bg-paper-200/80"
              role="menuitem"
              @click="menuOpen = false"
            >
              <Pencil class="h-4 w-4" /> Edit post
            </RouterLink>
            <button
              v-if="own"
              type="button"
              class="flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-left text-sm text-accent-700 hover:bg-accent-50"
              role="menuitem"
              @click="menuOpen = false; confirmOpen = true"
            >
              <Trash2 class="h-4 w-4" /> Delete post
            </button>
            <button
              v-if="!own"
              type="button"
              class="flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-left text-sm text-ink-700 hover:bg-paper-200/80"
              role="menuitem"
              @click="openReport"
            >
              <Flag class="h-4 w-4" /> Report post
            </button>
          </div>
        </Transition>
      </div>
    </header>

    <div class="mt-3 pl-0 sm:pl-14">
      <RouterLink v-if="!detail" :to="postLink" class="block">
        <p v-if="item.body" class="prose-brief">{{ item.body }}</p>
      </RouterLink>
      <p v-else-if="item.body" class="prose-brief">{{ item.body }}</p>

      <RouterLink v-if="item.media_url && !detail" :to="postLink" class="mt-3 block">
        <MediaImage
          :src="item.media_url"
          :alt="`Image shared by ${item.author.display_name}`"
          img-class="max-h-[32rem]"
          class="max-h-[32rem] rounded-xl border border-ink-900/10"
        />
      </RouterLink>
      <MediaImage
        v-else-if="item.media_url"
        :src="item.media_url"
        :alt="`Image shared by ${item.author.display_name}`"
        img-class="max-h-[38rem] object-contain bg-paper-100"
        class="mt-3 max-h-[38rem] rounded-xl border border-ink-900/10"
        eager
      />

      <div class="mt-3 flex items-center gap-1 text-sm">
        <button
          type="button"
          class="inline-flex items-center gap-1.5 rounded-full px-2.5 py-1.5 transition hover:bg-accent-50"
          :class="interactions.liked_by_me ? 'text-accent-600' : 'text-ink-600 hover:text-accent-600'"
          :aria-pressed="interactions.liked_by_me"
          :disabled="liking"
          data-testid="like-button"
          @click="toggleLike"
        >
          <Heart class="h-4 w-4" :class="{ 'fill-current': interactions.liked_by_me }" />
          <span class="tabular-nums">{{ interactions.likes_count }}</span>
          <span class="sr-only">likes</span>
        </button>

        <RouterLink
          :to="postLink"
          class="inline-flex items-center gap-1.5 rounded-full px-2.5 py-1.5 text-ink-600 transition hover:bg-paper-200/80 hover:text-ink-900"
        >
          <MessageCircle class="h-4 w-4" />
          <span class="tabular-nums">{{ interactions.comments_count }}</span>
          <span class="sr-only">comments</span>
        </RouterLink>

        <button
          v-if="!own"
          type="button"
          class="ml-auto rounded-full p-2 text-ink-400 opacity-0 transition hover:bg-paper-200 hover:text-accent-600 group-hover:opacity-100 focus-visible:opacity-100"
          aria-label="Report post"
          @click="openReport"
        >
          <Flag class="h-4 w-4" />
        </button>
      </div>
    </div>

    <ReportDialog
      :open="reportOpen"
      :post-id="item.post_id"
      @close="reportOpen = false"
    />

    <BaseModal
      :open="confirmOpen"
      title="Delete this post?"
      description="This removes the post from every feed. This cannot be undone."
      width="sm"
      @close="confirmOpen = false"
    >
      <div class="flex justify-end gap-2">
        <button type="button" class="btn-ghost" @click="confirmOpen = false">Keep post</button>
        <button type="button" class="btn-accent" :disabled="deleting" @click="removePost">
          <Trash2 class="h-4 w-4" />
          {{ deleting ? 'Deleting…' : 'Delete' }}
        </button>
      </div>
    </BaseModal>
  </article>
</template>
