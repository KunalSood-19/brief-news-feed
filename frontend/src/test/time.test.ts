import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { formatCount, formatDate, timeAgo } from '@/utils/time'

describe('time utilities', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-12-07T12:00:00Z'))
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('formats very recent timestamps as just now', () => {
    expect(timeAgo(new Date('2026-12-07T11:59:40Z'))).toBe('just now')
  })

  it('formats minutes, hours and days relatively', () => {
    expect(timeAgo(new Date('2026-12-07T11:30:00Z'))).toBe('30 minutes ago')
    expect(timeAgo(new Date('2026-12-07T09:00:00Z'))).toBe('3 hours ago')
    expect(timeAgo(new Date('2026-12-05T12:00:00Z'))).toBe('2 days ago')
  })

  it('formats absolute dates', () => {
    expect(formatDate(new Date('2026-12-07T12:00:00Z'))).toContain('2026')
  })

  it('formats counts with compact notation above ten thousand', () => {
    expect(formatCount(null)).toBe('—')
    expect(formatCount(42)).toBe('42')
    expect(formatCount(12345)).toMatch(/12(\.3)?K/)
  })
})
