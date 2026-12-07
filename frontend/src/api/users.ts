import { api } from './client'
import type { ProfileMeta, SearchResponse } from '@/types'

export interface UpdateProfilePayload {
  display_name?: string
  bio?: string
  profile_image_id?: string | null
}

export const usersApi = {
  async me(): Promise<ProfileMeta> {
    const { data } = await api.get<ProfileMeta>('/users/me')
    return data
  },

  async updateMe(payload: UpdateProfilePayload): Promise<ProfileMeta> {
    const { data } = await api.patch<ProfileMeta>('/users/me', payload)
    return data
  },

  async get(userId: number): Promise<ProfileMeta> {
    const { data } = await api.get<ProfileMeta>(`/users/${userId}`)
    return data
  },

  async search(query: string, limit = 20): Promise<SearchResponse> {
    const { data } = await api.get<SearchResponse>('/users/search', {
      params: { q: query, limit },
    })
    return data
  },

  async suggestions(limit = 4): Promise<SearchResponse> {
    const { data } = await api.get<SearchResponse>('/users/suggestions', { params: { limit } })
    return data
  },
}
