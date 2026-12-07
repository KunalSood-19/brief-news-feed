<script setup lang="ts">
import { Compass } from 'lucide-vue-next'
import AppShell from '@/components/AppShell.vue'
import EmptyState from '@/components/EmptyState.vue'
</script>

<template>
  <AppShell>
    <div class="card mx-auto mt-10 max-w-xl">
      <EmptyState
        :icon="Compass"
        title="This page is not in the paper"
        description="The link may be mistyped, or the page may have moved. The feed is still where you left it."
      >
        <RouterLink to="/" class="btn-primary">Back to the feed</RouterLink>
      </EmptyState>
    </div>
  </AppShell>
</template>
