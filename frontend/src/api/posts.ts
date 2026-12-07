import { api } from './client'
import type { PostListResponse, PostOut } from '@/types'

export interface CreatePostPayload {
  body?: string | null
  media_id?: string | null
}

export const postsApi = {
  async create(payload: CreatePostPayload, idempotencyKey: string): Promise<PostOut> {
    const { data } = await api.post<PostOut>('/posts', payload, {
      headers: { 'Idempotency-Key': idempotencyKey },
    })
    return data
  },

  async get(postId: number): Promise<PostOut> {
    const { data } = await api.get<PostOut>(`/posts/${postId}`)
    return data
  },

  async byAuthor(userId: number, cursor?: string | null): Promise<PostListResponse> {
    const { data } = await api.get<PostListResponse>(`/users/${userId}/posts`, {
      params: { limit: 20, cursor: cursor || undefined },
    })
    return data
  },

  async update(postId: number, payload: CreatePostPayload): Promise<PostOut> {
    const { data } = await api.patch<PostOut>(`/posts/${postId}`, payload)
    return data
  },

  async remove(postId: number): Promise<void> {
    await api.delete(`/posts/${postId}`)
  },
}
