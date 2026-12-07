<script setup lang="ts">
import { CheckCircle2, Info, X, XCircle } from 'lucide-vue-next'
import { useToastStore } from '@/stores/toast'

const toast = useToastStore()

const icons = {
  success: CheckCircle2,
  error: XCircle,
  info: Info,
}
</script>

<template>
  <div
    class="pointer-events-none fixed inset-x-0 bottom-4 z-50 flex flex-col items-center gap-2 px-4 sm:bottom-6"
    aria-live="polite"
  >
    <TransitionGroup
      enter-active-class="transition duration-300 ease-out"
      enter-from-class="translate-y-3 opacity-0"
      enter-to-class="translate-y-0 opacity-100"
      leave-active-class="transition duration-200 ease-in"
      leave-from-class="opacity-100"
      leave-to-class="opacity-0"
    >
      <div
        v-for="item in toast.items"
        :key="item.id"
        class="pointer-events-auto flex w-full max-w-md items-start gap-3 rounded-2xl border border-ink-900/10 bg-ink-900 px-4 py-3 text-paper-50 shadow-lift"
      >
        <component
          :is="icons[item.tone]"
          class="mt-0.5 h-5 w-5 shrink-0"
          :class="{
            'text-sage-500': item.tone === 'success',
            'text-accent-500': item.tone === 'error',
            'text-gold': item.tone === 'info',
          }"
        />
        <p class="flex-1 text-sm leading-6">{{ item.message }}</p>
        <button
          type="button"
          class="rounded-full p-1 text-paper-300 transition hover:bg-white/10 hover:text-white"
          aria-label="Dismiss notification"
          @click="toast.remove(item.id)"
        >
          <X class="h-4 w-4" />
        </button>
      </div>
    </TransitionGroup>
  </div>
</template>
