import { api } from './client'
import type {
  ActionListResponse,
  ModerationAction,
  ReportListResponse,
  ReportOut,
} from '@/types'

export type ReportReason =
  | 'SPAM'
  | 'HARASSMENT'
  | 'HATE'
  | 'VIOLENCE'
  | 'MISINFORMATION'
  | 'OTHER'

export type ResolutionAction = 'HIDE' | 'RESTORE' | 'DISMISS'

export const moderationApi = {
  async report(postId: number, reason: ReportReason, details = ''): Promise<ReportOut> {
    const { data } = await api.post<ReportOut>('/reports', { post_id: postId, reason, details })
    return data
  },

  async reports(
    status: 'PENDING' | 'RESOLVED' | 'DISMISSED' | 'ALL' = 'PENDING',
    cursor?: string | null,
  ): Promise<ReportListResponse> {
    const { data } = await api.get<ReportListResponse>('/moderation/reports', {
      params: { status, limit: 20, cursor: cursor || undefined },
    })
    return data
  },

  async resolve(reportId: number, action: ResolutionAction, reason: string): Promise<ReportOut> {
    const { data } = await api.post<ReportOut>(`/moderation/reports/${reportId}/resolve`, {
      action,
      reason,
    })
    return data
  },

  async hide(postId: number, reason: string): Promise<ModerationAction> {
    const { data } = await api.post<ModerationAction>(`/moderation/posts/${postId}/hide`, {
      reason,
    })
    return data
  },

  async restore(postId: number, reason: string): Promise<ModerationAction> {
    const { data } = await api.post<ModerationAction>(`/moderation/posts/${postId}/restore`, {
      reason,
    })
    return data
  },

  async actions(cursor?: string | null): Promise<ActionListResponse> {
    const { data } = await api.get<ActionListResponse>('/moderation/actions', {
      params: { limit: 20, cursor: cursor || undefined },
    })
    return data
  },
}
