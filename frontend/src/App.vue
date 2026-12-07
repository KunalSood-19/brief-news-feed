<script setup lang="ts">
import { onBeforeUnmount, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import ToastHost from '@/components/ToastHost.vue'

const auth = useAuthStore()
const router = useRouter()

function onSessionExpired() {
  auth.clearLocal()
  if (router.currentRoute.value.meta.requiresAuth) {
    router.push({ name: 'login', query: { expired: '1' } })
  }
}

onMounted(() => window.addEventListener('brief:session-expired', onSessionExpired))
onBeforeUnmount(() => window.removeEventListener('brief:session-expired', onSessionExpired))
</script>

<template>
  <RouterView />
  <ToastHost />
</template>
