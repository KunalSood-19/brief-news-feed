<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { Check, Plus } from 'lucide-vue-next'
import { socialApi } from '@/api/social'
import { errorMessage } from '@/api/errors'
import { useAuthStore } from '@/stores/auth'
import { useToastStore } from '@/stores/toast'

const props = defineProps<{ userId: number; following: boolean; isSelf?: boolean }>()
const emit = defineEmits<{ changed: [following: boolean] }>()

const auth = useAuthStore()
const toast = useToastStore()
const router = useRouter()
const isFollowing = ref(props.following)
const busy = ref(false)

async function toggle() {
  if (!auth.isAuthenticated) {
    router.push({ name: 'login', query: { redirect: router.currentRoute.value.fullPath } })
    return
  }
  if (busy.value) return
  busy.value = true
  try {
    const result = isFollowing.value
      ? await socialApi.unfollow(props.userId)
      : await socialApi.follow(props.userId)
    isFollowing.value = result.following
    emit('changed', result.following)
  } catch (err) {
    toast.error(errorMessage(err, 'The follow could not be updated.'))
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <button
    v-if="!isSelf"
    type="button"
    class="btn text-xs"
    :class="
      isFollowing
        ? 'border border-ink-900/15 bg-transparent text-ink-700 hover:border-accent-500/50 hover:text-accent-700'
        : 'bg-ink-900 text-paper-50 hover:bg-ink-800'
    "
    :disabled="busy"
    :aria-pressed="isFollowing"
    data-testid="follow-button"
    @click.stop.prevent="toggle"
  >
    <Check v-if="isFollowing" class="h-3.5 w-3.5" />
    <Plus v-else class="h-3.5 w-3.5" />
    {{ isFollowing ? 'Following' : 'Follow' }}
  </button>
</template>
