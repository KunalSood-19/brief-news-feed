import { beforeEach, describe, expect, it, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'

const socialMocks = vi.hoisted(() => ({
  follow: vi.fn(),
  unfollow: vi.fn(),
}))

const pushMock = vi.hoisted(() => vi.fn())

vi.mock('@/api/social', () => ({
  socialApi: {
    follow: socialMocks.follow,
    unfollow: socialMocks.unfollow,
  },
}))

vi.mock('vue-router', () => ({
  useRouter: () => ({
    push: pushMock,
    currentRoute: { value: { fullPath: '/' } },
  }),
}))

import FollowButton from '@/components/FollowButton.vue'
import { useAuthStore } from '@/stores/auth'

function signIn() {
  const auth = useAuthStore()
  auth.tokenPresent = true
  auth.user = { user_id: 1, username: 'reader', role: 'USER' }
}

describe('FollowButton', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    socialMocks.follow.mockReset()
    socialMocks.unfollow.mockReset()
    pushMock.mockReset()
  })

  it('follows a user and updates its state', async () => {
    signIn()
    socialMocks.follow.mockResolvedValue({ following: true, changed: true })
    const wrapper = mount(FollowButton, {
      props: { userId: 7, following: false },
    })
    expect(wrapper.text()).toContain('Follow')

    await wrapper.get('[data-testid="follow-button"]').trigger('click')
    await flushPromises()

    expect(socialMocks.follow).toHaveBeenCalledWith(7)
    expect(wrapper.text()).toContain('Following')
    expect(wrapper.emitted('changed')?.[0]).toEqual([true])
  })

  it('unfollows a user and handles API failures', async () => {
    signIn()
    socialMocks.unfollow.mockRejectedValue(new Error('offline'))
    const wrapper = mount(FollowButton, {
      props: { userId: 9, following: true },
    })
    await wrapper.get('[data-testid="follow-button"]').trigger('click')
    await flushPromises()

    expect(socialMocks.unfollow).toHaveBeenCalledWith(9)
    expect(wrapper.text()).toContain('Following')
    expect(wrapper.emitted('changed')).toBeUndefined()
  })

  it('redirects anonymous readers to sign in', async () => {
    const wrapper = mount(FollowButton, {
      props: { userId: 3, following: false },
    })
    await wrapper.get('[data-testid="follow-button"]').trigger('click')
    expect(pushMock).toHaveBeenCalledWith({ name: 'login', query: { redirect: '/' } })
    expect(socialMocks.follow).not.toHaveBeenCalled()
  })

  it('hides itself on the viewer own profile', () => {
    signIn()
    const wrapper = mount(FollowButton, {
      props: { userId: 1, following: false, isSelf: true },
    })
    expect(wrapper.find('[data-testid="follow-button"]').exists()).toBe(false)
  })
})
