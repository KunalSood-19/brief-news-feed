import { test, expect } from '@playwright/test'

function uniqueSuffix() {
  return `${Date.now().toString(36)}${Math.floor(Math.random() * 1e4).toString(36)}`
}

test.describe('Brief critical journeys', () => {
  test('anonymous visitors see the landing page and are asked to sign in', async ({ page }) => {
    await page.goto('/')
    await expect(page.getByRole('heading', { name: /the news, without the noise machine/i })).toBeVisible()
    await expect(page.getByRole('link', { name: /start reading/i })).toBeVisible()

    await page.goto('/settings')
    await expect(page).toHaveURL(/\/login/)
  })

  test('a new reader can register, publish, like and comment', async ({ page }) => {
    const suffix = uniqueSuffix()
    const username = `e2e_${suffix}`
    const body = `An end-to-end post ${suffix}`

    await page.goto('/register')
    await page.getByLabel('Email').fill(`${username}@example.com`)
    await page.getByLabel('Username').fill(username)
    await page.getByLabel('Display name').fill('E2E Reader')
    await page.locator('#new-password').fill('brief-e2e-password-1')
    await page.getByRole('button', { name: /create account/i }).click()

    await expect(page).toHaveURL(/\/$/)
    await expect(page.getByRole('heading', { name: 'Home' })).toBeVisible()

    await page.getByLabel('Post text').fill(body)
    await page.getByRole('button', { name: /^Publish$/ }).click()

    const post = page.locator('article').filter({ hasText: body }).first()
    await expect(post).toBeVisible()

    await post.getByTestId('like-button').click()
    await expect(post.getByTestId('like-button')).toHaveAttribute('aria-pressed', 'true')

    await post.getByRole('link', { name: /comments/ }).click()
    await expect(page.getByRole('heading', { name: 'Comments', exact: true })).toBeVisible()
    await page.getByLabel('Write a comment').fill('A considered reply.')
    await page.getByRole('button', { name: /^Comment$/ }).click()
    await expect(page.getByText('A considered reply.')).toBeVisible()
  })
})
