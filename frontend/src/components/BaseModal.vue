<script setup lang="ts">
import { onBeforeUnmount, watch } from 'vue'
import { X } from 'lucide-vue-next'

const props = withDefaults(
  defineProps<{
    open: boolean
    title: string
    description?: string
    width?: 'sm' | 'md'
  }>(),
  { description: '', width: 'md' },
)

const emit = defineEmits<{ close: [] }>()

function onKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape') emit('close')
}

watch(
  () => props.open,
  (open) => {
    if (open) {
      document.addEventListener('keydown', onKeydown)
      document.body.style.overflow = 'hidden'
    } else {
      document.removeEventListener('keydown', onKeydown)
      document.body.style.overflow = ''
    }
  },
  { immediate: true },
)

onBeforeUnmount(() => {
  document.removeEventListener('keydown', onKeydown)
  document.body.style.overflow = ''
})
</script>

<template>
  <Teleport to="body">
    <Transition
      enter-active-class="transition duration-200 ease-out"
      enter-from-class="opacity-0"
      leave-active-class="transition duration-150 ease-in"
      leave-to-class="opacity-0"
    >
      <div
        v-if="open"
        class="fixed inset-0 z-50 flex items-end justify-center bg-ink-900/40 p-0 backdrop-blur-sm sm:items-center sm:p-6"
        role="presentation"
        @mousedown.self="emit('close')"
      >
        <div
          class="max-h-[92dvh] w-full overflow-y-auto rounded-t-3xl border border-ink-900/10 bg-paper-50 p-5 shadow-lift sm:rounded-3xl sm:p-6"
          :class="width === 'sm' ? 'sm:max-w-sm' : 'sm:max-w-lg'"
          role="dialog"
          aria-modal="true"
          :aria-label="title"
        >
          <div class="flex items-start justify-between gap-4">
            <div>
              <h2 class="font-display text-xl font-semibold text-ink-900">{{ title }}</h2>
              <p v-if="description" class="mt-1 text-sm leading-6 text-ink-600">
                {{ description }}
              </p>
            </div>
            <button
              type="button"
              class="rounded-full p-1.5 text-ink-500 transition hover:bg-paper-200 hover:text-ink-900"
              aria-label="Close dialog"
              @click="emit('close')"
            >
              <X class="h-5 w-5" />
            </button>
          </div>
          <div class="mt-5">
            <slot />
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>
