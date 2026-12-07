export interface UserSummary {
  user_id: number
  username: string
  role: string
}

export interface AuthResponse {
  access_token: string
  token_type: string
  expires_in: number
  user: UserSummary
}

export interface RegisterResult {
  status: 'authenticated' | 'verification_required'
  email: string
  access_token?: string | null
  token_type: string
  expires_in?: number | null
  user?: UserSummary | null
}

export interface AccountInfo {
  user_id: number
  username: string
  email: string
  role: string
  account_status: string
  email_verified: boolean
  created_at: string
}

export interface SessionInfo {
  token_id: number
  created_at: string
  expires_at: string
  user_agent: string | null
  current: boolean
}

export interface ProfileOut {
  user_id: number
  username: string
  display_name: string
  bio: string
  profile_image_id: string | null
  profile_image_url: string | null
  created_at: string
  updated_at: string
}

export interface ProfileMeta extends ProfileOut {
  followers_count: number | null
  following_count: number | null
  is_self: boolean
  following: boolean
  followed_by: boolean
  blocked_by_me: boolean
  blocked_me: boolean
}

export interface SearchResult {
  user_id: number
  username: string
  display_name: string
  bio: string
  profile_image_url: string | null
  following: boolean
  is_self: boolean
}

export interface SearchResponse {
  items: SearchResult[]
}

export interface AuthorSummary {
  user_id: number
  username: string
  display_name: string
  profile_image_url: string | null
}

export interface PostOut {
  post_id: number
  author_id: number
  body: string | null
  media_id: string | null
  media_url: string | null
  status: string
  created_at: string
  updated_at: string
}

export interface PostListResponse {
  items: PostOut[]
  next_cursor: string | null
}

export interface InteractionSummary {
  likes_count: number
  comments_count: number
  liked_by_me: boolean
}

export interface FeedItem {
  post_id: number
  body: string | null
  media_url: string | null
  created_at: string
  author: AuthorSummary
  interactions: InteractionSummary
  is_own: boolean
}

export interface FeedResponse {
  items: FeedItem[]
  next_cursor: string | null
  cache_hit: boolean
}

export interface CommentOut {
  comment_id: number
  post_id: number
  author_id: number
  body: string
  status: string
  created_at: string
  updated_at: string
  author: AuthorSummary | null
}

export interface CommentListResponse {
  items: CommentOut[]
  next_cursor: string | null
}

export interface LikeResponse {
  liked: boolean
  changed: boolean
  likes_count: number
}

export interface MediaOut {
  media_id: string
  owner_id: number
  purpose: string
  status: string
  post_id: number | null
  width: number
  height: number
  size_bytes: number
  content_type: string
  url: string
  created_at: string
  updated_at: string
}

export interface PostSnapshot {
  post_id: number
  author_id: number
  body: string | null
  media_url: string | null
  created_at: string
}

export interface ReportOut {
  report_id: number
  reporter_id: number
  reporter: AuthorSummary | null
  post_id: number
  reason: string
  details: string
  status: string
  resolution: string | null
  resolved_by: number | null
  resolved_at: string | null
  post: PostSnapshot | null
  created_at: string
  updated_at: string
}

export interface ReportListResponse {
  items: ReportOut[]
  next_cursor: string | null
}

export interface ModerationAction {
  action_id: number
  report_id: number | null
  post_id: number
  actor_id: number
  actor: AuthorSummary | null
  action: string
  reason: string
  created_at: string
}

export interface ActionListResponse {
  items: ModerationAction[]
  next_cursor: string | null
}

export interface ErrorEnvelope {
  error: {
    code: string
    message: string
    details?: unknown
  }
  request_id: string
}

export interface LiveNewsItem {
  id: string
  title: string
  summary: string
  url: string
  source: string
  category: string
  published_at: string
}

export interface LiveNewsResponse {
  items: LiveNewsItem[]
  category: string
  fetched_at: string
  live: boolean
}
