import { api } from './client'
import type {
  CommentListResponse,
  CommentOut,
  InteractionSummary,
  LikeResponse,
} from '@/types'

export const interactionsApi = {
  async like(postId: number): Promise<LikeResponse> {
    const { data } = await api.put<LikeResponse>(`/posts/${postId}/like`)
    return data
  },

  async unlike(postId: number): Promise<LikeResponse> {
    const { data } = await api.delete<LikeResponse>(`/posts/${postId}/like`)
    return data
  },

  async summary(postId: number): Promise<InteractionSummary> {
    const { data } = await api.get<InteractionSummary>(`/posts/${postId}/interactions`)
    return data
  },

  async comments(postId: number, cursor?: string | null): Promise<CommentListResponse> {
    const { data } = await api.get<CommentListResponse>(`/posts/${postId}/comments`, {
      params: { limit: 20, cursor: cursor || undefined },
    })
    return data
  },

  async createComment(postId: number, body: string): Promise<CommentOut> {
    const { data } = await api.post<CommentOut>(`/posts/${postId}/comments`, { body })
    return data
  },

  async deleteComment(commentId: number): Promise<void> {
    await api.delete(`/comments/${commentId}`)
  },
}
