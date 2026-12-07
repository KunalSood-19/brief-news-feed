<script setup lang="ts">
withDefaults(defineProps<{ rows?: number; label?: string }>(), {
  rows: 3,
  label: 'Loading',
})
</script>

<template>
  <div role="status" :aria-label="label" class="space-y-3">
    <div
      v-for="row in rows"
      :key="row"
      class="card animate-pulse p-5"
      :style="{ animationDelay: `${row * 80}ms` }"
    >
      <div class="flex items-center gap-3">
        <div class="h-11 w-11 rounded-full bg-paper-200" />
        <div class="space-y-2">
          <div class="h-3 w-32 rounded-full bg-paper-200" />
          <div class="h-2.5 w-20 rounded-full bg-paper-200/80" />
        </div>
      </div>
      <div class="mt-4 space-y-2">
        <div class="h-3 w-full rounded-full bg-paper-200/90" />
        <div class="h-3 w-11/12 rounded-full bg-paper-200/80" />
        <div class="h-3 w-2/3 rounded-full bg-paper-200/70" />
      </div>
    </div>
    <span class="sr-only">{{ label }}</span>
  </div>
</template>
