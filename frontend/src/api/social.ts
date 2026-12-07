import { api } from './client'

export interface RelationshipStatus {
  following: boolean
  followed_by: boolean
  blocked_by_me: boolean
  blocked_me: boolean
}

export interface FollowUser {
  user_id: number
  username: string
  display_name: string
  profile_image_url: string | null
}

export interface FollowItem {
  user: FollowUser
  followed_at: string
}

export interface FollowListResponse {
  items: FollowItem[]
  next_cursor: string | null
}

export interface BlockItem {
  user: FollowUser
  blocked_at: string
}

export interface BlockListResponse {
  items: BlockItem[]
  next_cursor: string | null
}

export const socialApi = {
  async follow(userId: number): Promise<{ following: boolean; changed: boolean }> {
    const { data } = await api.put(`/follows/${userId}`)
    return data
  },

  async unfollow(userId: number): Promise<{ following: boolean; changed: boolean }> {
    const { data } = await api.delete(`/follows/${userId}`)
    return data
  },

  async block(userId: number): Promise<{ blocked: boolean; changed: boolean }> {
    const { data } = await api.put(`/blocks/${userId}`)
    return data
  },

  async unblock(userId: number): Promise<{ blocked: boolean; changed: boolean }> {
    const { data } = await api.delete(`/blocks/${userId}`)
    return data
  },

  async relationship(userId: number): Promise<RelationshipStatus> {
    const { data } = await api.get<RelationshipStatus>(`/follows/${userId}`)
    return data
  },

  async followers(userId: number, cursor?: string | null): Promise<FollowListResponse> {
    const { data } = await api.get<FollowListResponse>(`/users/${userId}/followers`, {
      params: { limit: 20, cursor: cursor || undefined },
    })
    return data
  },

  async following(userId: number, cursor?: string | null): Promise<FollowListResponse> {
    const { data } = await api.get<FollowListResponse>(`/users/${userId}/following`, {
      params: { limit: 20, cursor: cursor || undefined },
    })
    return data
  },

  async blocks(): Promise<BlockListResponse> {
    const { data } = await api.get<BlockListResponse>('/blocks', { params: { limit: 50 } })
    return data
  },
}
