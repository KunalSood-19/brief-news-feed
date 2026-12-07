import { api } from './client'
import type { FeedResponse, LiveNewsResponse } from '@/types'

export type NewsCategory = 'all' | 'world' | 'tech' | 'business' | 'science'

export const feedApi = {
  async home(cursor?: string | null, limit = 20): Promise<FeedResponse> {
    const { data } = await api.get<FeedResponse>('/feed/home', {
      params: { limit, cursor: cursor || undefined },
    })
    return data
  },

  async news(category: NewsCategory = 'all', limit = 15): Promise<LiveNewsResponse> {
    const { data } = await api.get<LiveNewsResponse>('/feed/news', {
      params: { category, limit },
    })
    return data
  },
}
