<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { ImagePlus, Loader2, Send, X } from 'lucide-vue-next'
import { mediaApi } from '@/api/media'
import { postsApi } from '@/api/posts'
import { errorMessage } from '@/api/errors'
import { useAuthStore } from '@/stores/auth'
import { useToastStore } from '@/stores/toast'
import type { MediaOut, PostOut } from '@/types'
import UserAvatar from './UserAvatar.vue'

const props = defineProps<{ prefill?: string | null }>()
const emit = defineEmits<{ created: [post: PostOut, media: MediaOut | null]; clearPrefill: [] }>()

const auth = useAuthStore()
const toast = useToastStore()

const body = ref('')

watch(
  () => props.prefill,
  (val) => {
    if (val) {
      body.value = val.slice(0, 1000)
      emit('clearPrefill')
    }
  },
)
const file = ref<File | null>(null)
const preview = ref<string | null>(null)
const uploading = ref(false)
const publishing = ref(false)
const error = ref<string | null>(null)

let pendingKey: string | null = null
let pendingSignature = ''

const maxLength = 1000
const remaining = computed(() => maxLength - body.value.length)
const canPublish = computed(
  () => (body.value.trim().length > 0 || Boolean(file.value)) && !publishing.value,
)
const avatarUrl = computed(() => auth.profile?.profile_image_url ?? null)
const displayName = computed(() => auth.profile?.display_name || auth.user?.username || 'You')

function revokePreview() {
  if (preview.value) {
    URL.revokeObjectURL(preview.value)
    preview.value = null
  }
}

function chooseFile(event: Event) {
  const input = event.target as HTMLInputElement
  const selected = input.files?.[0] ?? null
  input.value = ''
  if (!selected) return
  if (!selected.type.startsWith('image/')) {
    error.value = 'Choose a JPEG, PNG or WebP image.'
    return
  }
  if (selected.size > 8 * 1024 * 1024) {
    error.value = 'Images must be 8 MB or smaller.'
    return
  }
  revokePreview()
  file.value = selected
  preview.value = URL.createObjectURL(selected)
  error.value = null
}

function removeImage() {
  revokePreview()
  file.value = null
}

async function publish() {
  if (!canPublish.value) return
  publishing.value = true
  error.value = null
  let uploaded: MediaOut | null = null
  try {
    if (file.value) {
      uploading.value = true
      uploaded = await mediaApi.upload(file.value, 'POST')
    }
    const trimmed = body.value.trim()
    const signature = `${trimmed}::${uploaded?.media_id ?? ''}`
    if (!pendingKey || pendingSignature !== signature) {
      pendingKey = crypto.randomUUID()
      pendingSignature = signature
    }
    const post = await postsApi.create(
      { body: trimmed || null, media_id: uploaded?.media_id ?? null },
      pendingKey,
    )
    emit('created', post, uploaded)
    toast.success('Published to your feed.')
    body.value = ''
    removeImage()
    pendingKey = null
    pendingSignature = ''
  } catch (err) {
    if (uploaded) {
      mediaApi.remove(uploaded.media_id).catch(() => undefined)
    }
    error.value = errorMessage(err, 'Your post could not be published.')
  } finally {
    uploading.value = false
    publishing.value = false
  }
}

onBeforeUnmount(revokePreview)
</script>

<template>
  <section class="card p-4 sm:p-5" aria-label="Write a post">
    <div class="flex gap-3">
      <UserAvatar :name="displayName" :image-url="avatarUrl" size="md" class="mt-0.5" />
      <div class="min-w-0 flex-1">
        <label for="composer-body" class="sr-only">Post text</label>
        <textarea
          id="composer-body"
          v-model="body"
          rows="3"
          :maxlength="maxLength"
          class="w-full resize-none border-0 bg-transparent p-0 text-[16px] leading-7 text-ink-900 outline-none placeholder:text-ink-500/70"
          placeholder="Share breaking news or a considered thought…"
          @keydown.ctrl.enter="publish"
          @keydown.meta.enter="publish"
        />

        <div v-if="preview" class="relative mt-2 overflow-hidden rounded-xl border border-ink-900/10">
          <img :src="preview" alt="Selected image preview" class="max-h-72 w-full object-cover" />
          <button
            type="button"
            class="absolute right-2 top-2 rounded-full bg-ink-900/70 p-1.5 text-white transition hover:bg-ink-900"
            aria-label="Remove image"
            @click="removeImage"
          >
            <X class="h-4 w-4" />
          </button>
        </div>

        <p v-if="error" class="mt-2 rounded-lg bg-accent-50 px-2.5 py-1.5 text-sm text-accent-700" role="alert">
          {{ error }}
        </p>

        <div class="mt-3 flex items-center justify-between gap-2 border-t border-ink-900/10 pt-3">
          <div class="flex items-center gap-2">
            <label
              class="btn-quiet cursor-pointer px-2.5 py-1.5"
              :class="{ 'pointer-events-none opacity-50': uploading || publishing }"
            >
              <ImagePlus class="h-4 w-4" />
              <span class="hidden sm:inline">Image</span>
              <input
                type="file"
                accept="image/jpeg,image/png,image/webp"
                class="sr-only"
                :disabled="uploading || publishing"
                @change="chooseFile"
              />
            </label>
            <span class="text-xs text-ink-500" :class="{ 'text-accent-600': remaining < 50 }">
              {{ remaining }}
            </span>
          </div>
          <button type="button" class="btn-primary" :disabled="!canPublish" @click="publish">
            <Loader2 v-if="publishing" class="h-4 w-4 animate-spin" />
            <Send v-else class="h-4 w-4" />
            {{ uploading ? 'Uploading…' : publishing ? 'Publishing…' : 'Publish' }}
          </button>
        </div>
      </div>
    </div>
  </section>
</template>
