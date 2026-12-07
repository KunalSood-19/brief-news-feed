<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { LogOut, Menu, Search, Settings, ShieldCheck, User, X } from 'lucide-vue-next'
import { useAuthStore } from '@/stores/auth'
import { useFeedStore } from '@/stores/feed'
import UserAvatar from './UserAvatar.vue'

const auth = useAuthStore()
const feed = useFeedStore()
const router = useRouter()
const route = useRoute()

const menuOpen = ref(false)
const searchOpen = ref(false)
const query = ref('')

watch(
  () => route.fullPath,
  () => {
    menuOpen.value = false
    searchOpen.value = false
  },
)

const avatarUrl = computed(() => auth.profile?.profile_image_url ?? null)
const displayName = computed(
  () => auth.profile?.display_name || auth.user?.username || 'Reader',
)

function submitSearch() {
  const value = query.value.trim()
  if (!value) return
  router.push({ name: 'search', query: { q: value } })
  searchOpen.value = false
}

async function signOut() {
  await auth.logout()
  feed.reset()
  router.push({ name: 'home' })
}
</script>

<template>
  <div class="min-h-dvh">
    <header
      class="sticky top-0 z-40 border-b border-ink-900/10 bg-paper-100/85 backdrop-blur-md"
    >
      <div class="mx-auto flex h-16 max-w-6xl items-center gap-3 px-4 sm:px-6">
        <RouterLink to="/" class="group flex items-center gap-2.5" aria-label="Brief home">
          <span
            class="grid h-9 w-9 place-items-center rounded-xl bg-ink-900 font-display text-xl font-semibold leading-none text-paper-50 transition group-hover:bg-accent-600"
          >
            B
          </span>
          <span class="hidden font-display text-2xl font-semibold tracking-tight sm:block">
            Brief
          </span>
        </RouterLink>

        <nav class="ml-2 hidden items-center gap-1 text-sm font-medium text-ink-600 md:flex">
          <RouterLink
            to="/"
            class="rounded-full px-3.5 py-2 transition hover:bg-paper-200/80 hover:text-ink-900"
            active-class="bg-paper-200/80 text-ink-900"
            exact-active-class="bg-paper-200/80 text-ink-900"
          >
            Feed
          </RouterLink>
          <RouterLink
            to="/search"
            class="rounded-full px-3.5 py-2 transition hover:bg-paper-200/80 hover:text-ink-900"
            active-class="bg-paper-200/80 text-ink-900"
          >
            Discover
          </RouterLink>
          <RouterLink
            v-if="auth.isModerator"
            to="/moderation"
            class="inline-flex items-center gap-1.5 rounded-full px-3.5 py-2 transition hover:bg-paper-200/80 hover:text-ink-900"
            active-class="bg-paper-200/80 text-ink-900"
          >
            <ShieldCheck class="h-4 w-4" />
            Moderation
          </RouterLink>
        </nav>

        <div class="ml-auto flex items-center gap-2">
          <form
            class="hidden items-center gap-2 rounded-full border border-ink-900/15 bg-paper-50/80 px-3 py-1.5 transition focus-within:border-accent-500/60 lg:flex"
            role="search"
            @submit.prevent="submitSearch"
          >
            <Search class="h-4 w-4 text-ink-500" />
            <input
              v-model="query"
              type="search"
              placeholder="Search people"
              aria-label="Search people"
              class="w-40 bg-transparent text-sm text-ink-900 outline-none placeholder:text-ink-500/70"
            />
          </form>

          <button
            type="button"
            class="btn-quiet px-2.5 py-2 lg:hidden"
            aria-label="Search"
            @click="searchOpen = !searchOpen"
          >
            <Search class="h-5 w-5" />
          </button>

          <template v-if="auth.isAuthenticated">
            <div class="relative">
              <button
                type="button"
                class="flex items-center gap-2 rounded-full border border-transparent p-1 pr-2 transition hover:border-ink-900/10 hover:bg-paper-200/60"
                :aria-expanded="menuOpen"
                aria-haspopup="menu"
                @click="menuOpen = !menuOpen"
              >
                <UserAvatar :name="displayName" :image-url="avatarUrl" size="sm" />
                <span class="hidden max-w-28 truncate text-sm font-medium sm:block">
                  {{ displayName }}
                </span>
                <Menu class="hidden h-4 w-4 text-ink-500 sm:block" />
              </button>

              <Transition
                enter-active-class="transition duration-150 ease-out"
                enter-from-class="-translate-y-1 opacity-0"
                leave-active-class="transition duration-100 ease-in"
                leave-to-class="-translate-y-1 opacity-0"
              >
                <div
                  v-if="menuOpen"
                  class="absolute right-0 top-full mt-2 w-56 overflow-hidden rounded-2xl border border-ink-900/10 bg-paper-50 p-1.5 shadow-lift"
                  role="menu"
                >
                  <RouterLink
                    :to="{ name: 'profile', params: { userId: auth.user?.user_id } }"
                    class="flex items-center gap-2.5 rounded-xl px-3 py-2 text-sm text-ink-700 transition hover:bg-paper-200/80"
                    role="menuitem"
                  >
                    <User class="h-4 w-4" /> Your profile
                  </RouterLink>
                  <RouterLink
                    to="/settings"
                    class="flex items-center gap-2.5 rounded-xl px-3 py-2 text-sm text-ink-700 transition hover:bg-paper-200/80"
                    role="menuitem"
                  >
                    <Settings class="h-4 w-4" /> Settings
                  </RouterLink>
                  <RouterLink
                    v-if="auth.isModerator"
                    to="/moderation"
                    class="flex items-center gap-2.5 rounded-xl px-3 py-2 text-sm text-ink-700 transition hover:bg-paper-200/80"
                    role="menuitem"
                  >
                    <ShieldCheck class="h-4 w-4" /> Moderation queue
                  </RouterLink>
                  <div class="my-1 border-t border-ink-900/10" />
                  <button
                    type="button"
                    class="flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-left text-sm text-accent-700 transition hover:bg-accent-50"
                    role="menuitem"
                    @click="signOut"
                  >
                    <LogOut class="h-4 w-4" /> Sign out
                  </button>
                </div>
              </Transition>
            </div>
          </template>
          <template v-else>
            <RouterLink to="/login" class="btn-ghost hidden sm:inline-flex">Sign in</RouterLink>
            <RouterLink to="/register" class="btn-primary">Join Brief</RouterLink>
          </template>
        </div>
      </div>

      <div v-if="searchOpen" class="border-t border-ink-900/10 px-4 py-3 lg:hidden">
        <form class="flex items-center gap-2" role="search" @submit.prevent="submitSearch">
          <div
            class="flex flex-1 items-center gap-2 rounded-full border border-ink-900/15 bg-paper-50 px-3 py-2"
          >
            <Search class="h-4 w-4 text-ink-500" />
            <input
              v-model="query"
              type="search"
              placeholder="Search people"
              aria-label="Search people"
              class="w-full bg-transparent text-sm outline-none placeholder:text-ink-500/70"
            />
          </div>
          <button type="submit" class="btn-primary">Search</button>
          <button type="button" class="btn-quiet px-2" aria-label="Close search" @click="searchOpen = false">
            <X class="h-5 w-5" />
          </button>
        </form>
      </div>
    </header>

    <main class="mx-auto w-full max-w-6xl px-4 pb-20 pt-6 sm:px-6 sm:pt-8">
      <slot />
    </main>

    <footer class="border-t border-ink-900/10 py-8">
      <div
        class="mx-auto flex max-w-6xl flex-col gap-2 px-4 text-xs text-ink-500 sm:flex-row sm:items-center sm:justify-between sm:px-6"
      >
        <p class="font-display text-base text-ink-700">Brief — a quieter social feed.</p>
        <p>Built as an eight-service reference platform. No tracking, no infinite noise.</p>
      </div>
    </footer>
  </div>
</template>
