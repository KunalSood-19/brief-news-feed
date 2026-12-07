<script setup lang="ts">
import { onBeforeUnmount, ref, watch } from 'vue'
import { ImageOff, Loader2 } from 'lucide-vue-next'
import { api } from '@/api/client'
import { getAccessToken } from '@/api/token'

const props = withDefaults(
  defineProps<{
    src: string
    alt: string
    imgClass?: string
    eager?: boolean
  }>(),
  { imgClass: '', eager: false },
)

const objectUrl = ref<string | null>(null)
const loading = ref(true)
const failed = ref(false)
let requestId = 0

function cleanup() {
  if (objectUrl.value) {
    URL.revokeObjectURL(objectUrl.value)
    objectUrl.value = null
  }
}

async function load() {
  const current = ++requestId
  cleanup()
  failed.value = false
  if (!props.src.startsWith('/api/v1/media/')) {
    objectUrl.value = props.src
    loading.value = false
    return
  }
  loading.value = true
  try {
    const response = await api.get(props.src.replace('/api/v1', ''), {
      responseType: 'blob',
      timeout: 20000,
    })
    if (current !== requestId) return
    objectUrl.value = URL.createObjectURL(response.data as Blob)
  } catch {
    if (current === requestId) failed.value = true
  } finally {
    if (current === requestId) loading.value = false
  }
}

watch(() => [props.src, getAccessToken()], load, { immediate: true })
onBeforeUnmount(() => {
  requestId++
  cleanup()
})
</script>

<template>
  <div class="relative overflow-hidden bg-paper-200/70">
    <div
      v-if="loading"
      class="absolute inset-0 grid place-items-center text-ink-500"
      aria-hidden="true"
    >
      <Loader2 class="h-6 w-6 animate-spin" />
    </div>
    <div
      v-else-if="failed"
      class="absolute inset-0 grid place-items-center gap-2 text-ink-500"
      role="img"
      :aria-label="`${alt} could not be loaded`"
    >
      <ImageOff class="h-6 w-6" />
    </div>
    <img
      v-if="objectUrl && !failed"
      :src="objectUrl"
      :alt="alt"
      :loading="eager ? 'eager' : 'lazy'"
      decoding="async"
      class="h-full w-full object-cover"
      :class="[imgClass, { 'opacity-0': loading }]"
      @load="loading = false"
      @error="failed = true"
    />
  </div>
</template>
