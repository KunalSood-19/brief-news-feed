const relative = new Intl.RelativeTimeFormat(undefined, { numeric: 'auto' })

export function timeAgo(input: string | Date): string {
  const date = input instanceof Date ? input : new Date(input)
  const seconds = Math.round((date.getTime() - Date.now()) / 1000)
  const absolute = Math.abs(seconds)
  if (absolute < 45) return 'just now'
  if (absolute < 90) return relative.format(Math.round(seconds / 60), 'minute')
  if (absolute < 3600) return relative.format(Math.round(seconds / 60), 'minute')
  if (absolute < 86400) return relative.format(Math.round(seconds / 3600), 'hour')
  if (absolute < 604800) return relative.format(Math.round(seconds / 86400), 'day')
  if (absolute < 2629800) return relative.format(Math.round(seconds / 604800), 'week')
  if (absolute < 31557600) return relative.format(Math.round(seconds / 2629800), 'month')
  return relative.format(Math.round(seconds / 31557600), 'year')
}

export function formatDate(input: string | Date): string {
  const date = input instanceof Date ? input : new Date(input)
  return new Intl.DateTimeFormat(undefined, {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  }).format(date)
}

export function formatCount(value: number | null | undefined): string {
  if (value === null || value === undefined) return '—'
  return new Intl.NumberFormat(undefined, {
    notation: value >= 10000 ? 'compact' : 'standard',
    maximumFractionDigits: 1,
  }).format(value)
}
