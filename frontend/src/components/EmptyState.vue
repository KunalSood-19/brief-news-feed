<script setup lang="ts">
import type { Component } from 'vue'

withDefaults(
  defineProps<{
    icon?: Component | null
    title: string
    description?: string
  }>(),
  { icon: null, description: '' },
)
</script>

<template>
  <div class="flex flex-col items-center justify-center px-6 py-14 text-center">
    <span
      v-if="icon"
      class="mb-4 grid h-12 w-12 place-items-center rounded-2xl bg-paper-200/80 text-ink-600"
    >
      <component :is="icon" class="h-6 w-6" />
    </span>
    <h3 class="font-display text-xl font-semibold text-ink-900">{{ title }}</h3>
    <p v-if="description" class="mt-1.5 max-w-sm text-sm leading-6 text-ink-600">
      {{ description }}
    </p>
    <div v-if="$slots.default" class="mt-5">
      <slot />
    </div>
  </div>
</template>
