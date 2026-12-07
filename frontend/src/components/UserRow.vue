<script setup lang="ts">
import type { SearchResult } from '@/types'
import UserAvatar from './UserAvatar.vue'
import FollowButton from './FollowButton.vue'

defineProps<{ user: SearchResult }>()
const emit = defineEmits<{ changed: [] }>()

function onFollow() {
  emit('changed')
}
</script>

<template>
  <div class="flex items-center gap-3 rounded-xl px-2 py-2 transition hover:bg-paper-200/50">
    <RouterLink
      :to="{ name: 'profile', params: { userId: user.user_id } }"
      class="shrink-0"
      :aria-label="`Open ${user.display_name}'s profile`"
    >
      <UserAvatar :name="user.display_name" :image-url="user.profile_image_url" size="sm" />
    </RouterLink>
    <div class="min-w-0 flex-1">
      <RouterLink
        :to="{ name: 'profile', params: { userId: user.user_id } }"
        class="block truncate text-sm font-semibold text-ink-900 hover:text-accent-600"
      >
        {{ user.display_name }}
      </RouterLink>
      <p class="truncate text-xs text-ink-500">@{{ user.username }}</p>
      <p v-if="user.bio" class="mt-0.5 line-clamp-1 text-xs text-ink-600">{{ user.bio }}</p>
    </div>
    <FollowButton
      :user-id="user.user_id"
      :following="user.following"
      :is-self="user.is_self"
      @changed="onFollow"
    />
  </div>
</template>
