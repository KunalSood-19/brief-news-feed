import axios from 'axios'
import type { ErrorEnvelope } from '@/types'

export function errorMessage(error: unknown, fallback = 'Something went wrong. Please try again.'): string {
  if (axios.isAxiosError(error)) {
    const data = error.response?.data as ErrorEnvelope | undefined
    if (data?.error?.message) return data.error.message
    if (error.code === 'ECONNABORTED') return 'The request took too long. Please try again.'
    if (!error.response) return 'The service is unreachable. Check your connection and retry.'
  }
  if (error instanceof Error && error.message) return error.message
  return fallback
}

export function errorDetails(error: unknown): string[] {
  if (axios.isAxiosError(error)) {
    const data = error.response?.data as ErrorEnvelope | undefined
    const details = data?.error?.details
    if (Array.isArray(details)) {
      return details
        .map((item) => {
          if (typeof item === 'string') return item
          if (item && typeof item === 'object' && 'message' in item) {
            return String((item as { message: unknown }).message)
          }
          return ''
        })
        .filter(Boolean)
    }
  }
  return []
}

export function errorCode(error: unknown): string | null {
  if (axios.isAxiosError(error)) {
    const data = error.response?.data as ErrorEnvelope | undefined
    return data?.error?.code ?? null
  }
  return null
}
