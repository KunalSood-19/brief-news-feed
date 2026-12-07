import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'

const interactionMocks = vi.hoisted(() => ({
  like: vi.fn(),
  unlike: vi.fn(),
}))
const pushMock = vi.hoisted(() => vi.fn())

vi.mock('@/api/interactions', () => ({
  interactionsApi: {
    like: interactionMocks.like,
    unlike: interactionMocks.unlike,
  },
}))

vi.mock('@/api/posts', () => ({
  postsApi: { remove: vi.fn() },
}))

vi.mock('vue-router', () => ({
  useRouter: () => ({
    push: pushMock,
    currentRoute: { value: { fullPath: '/' } },
  }),
}))

import PostCard from '@/components/PostCard.vue'
import { useAuthStore } from '@/stores/auth'
import type { FeedItem } from '@/types'

const item: FeedItem = {
  post_id: 42,
  body: 'A quiet post about reading.',
  media_url: null,
  created_at: new Date().toISOString(),
  author: {
    user_id: 2,
    username: 'ada',
    display_name: 'Ada Lovelace',
    profile_image_url: null,
  },
  interactions: { likes_count: 2, comments_count: 1, liked_by_me: false },
  is_own: false,
}

function mountCard(overrides: Partial<FeedItem> = {}) {
  const auth = useAuthStore()
  auth.tokenPresent = true
  auth.user = { user_id: 1, username: 'reader', role: 'USER' }
  return mount(PostCard, {
    props: { item: { ...item, ...overrides } },
    global: {
      stubs: {
        RouterLink: { props: ['to'], template: '<a><slot /></a>' },
      },
    },
  })
}

describe('PostCard', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    interactionMocks.like.mockReset()
    interactionMocks.unlike.mockReset()
    pushMock.mockReset()
  })

  it('renders the post body and author', () => {
    const wrapper = mountCard()
    expect(wrapper.text()).toContain('A quiet post about reading.')
    expect(wrapper.text()).toContain('Ada Lovelace')
    expect(wrapper.text()).toContain('@ada')
  })

  it('likes optimistically and confirms the server count', async () => {
    interactionMocks.like.mockResolvedValue({ liked: true, changed: true, likes_count: 3 })
    const wrapper = mountCard()

    await wrapper.get('[data-testid="like-button"]').trigger('click')
    expect(wrapper.text()).toContain('3')
    await flushPromises()

    expect(interactionMocks.like).toHaveBeenCalledWith(42)
    expect(wrapper.emitted('changed')?.[0]).toEqual([
      { likes_count: 3, comments_count: 1, liked_by_me: true },
    ])
  })

  it('rolls back an optimistic like when the API fails', async () => {
    interactionMocks.like.mockRejectedValue(new Error('offline'))
    const wrapper = mountCard()

    await wrapper.get('[data-testid="like-button"]').trigger('click')
    await flushPromises()

    expect(wrapper.text()).toContain('2')
    expect(wrapper.get('[data-testid="like-button"]').attributes('aria-pressed')).toBe('false')
  })

  it('unlikes an already liked post', async () => {
    interactionMocks.unlike.mockResolvedValue({ liked: false, changed: true, likes_count: 1 })
    const wrapper = mountCard({
      interactions: { likes_count: 2, comments_count: 1, liked_by_me: true },
    })

    await wrapper.get('[data-testid="like-button"]').trigger('click')
    await flushPromises()

    expect(interactionMocks.unlike).toHaveBeenCalledWith(42)
    expect(wrapper.text()).toContain('1')
  })
})
