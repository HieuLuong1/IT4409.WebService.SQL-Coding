import { isAxiosError } from 'axios'
import { apiClient } from '@/api/client'
import type { AuthUser, Role } from '@/features/auth/session'

/** Khớp các schema trong backend/app/modules/users/schemas.py. */
export type AccountUser = AuthUser
export type Gender = 'Male' | 'Female' | 'Other'

export interface AccountCreated extends AccountUser {
  /** Chỉ có khi hệ thống tự sinh / cấp lại mật khẩu; hiển thị đúng một lần. */
  initial_password: string | null
}

export interface AccountPage {
  items: AccountUser[]
  total: number
}

export interface AccountCreateInput {
  username: string
  role: Role
  password?: string
  full_name?: string
  major?: string
  identity_id?: string
  gender?: Gender
}

export interface AccountUpdateInput {
  full_name?: string
  major?: string | null
  identity_id?: string | null
  gender?: Gender | null
}

export interface ActivityStats {
  rooms: number
  open_rooms: number
  private_rooms: number
  attempts: number
  attempts_in_progress: number
  flagged_attempts: number
  submissions: number
  correct_submissions: number
  /** 24 phần tử: số bài nộp mỗi giờ, phần tử cuối là giờ hiện tại. */
  hourly_submissions: number[]
}

export interface AccountStats {
  total: number
  by_role: Record<Role, number>
  created_last_7_days: number
  recent: AccountUser[]
  students_by_major: { major: string; count: number }[]
  /** null khi CSDL chưa có bảng phòng / lượt làm bài. */
  activity: ActivityStats | null
}

/** live: đang diễn ra · upcoming: sắp diễn ra · ended: đã kết thúc · practice: luyện tập. */
export type RoomPhase = 'live' | 'upcoming' | 'ended' | 'practice' | 'closed'

export interface AdminRoom {
  id: number
  code: string
  title: string
  description: string | null
  visibility: string | null
  status: string | null
  kind: 'exam' | 'practice'
  phase: RoomPhase
  duration: number | null
  start_time: string | null
  end_time: string | null
  created_at: string | null
  database_name: string | null
  question_count: number
  member_count: number
  attempts: number
  attempts_in_progress: number
  attempts_submitted: number
  violation_attempts: number
  flagged_attempts: number
  submissions: number
  correct_submissions: number
  last_activity_at: string | null
}

export interface RoomOverview {
  available: boolean
  items: AdminRoom[]
}

export interface ViolationItem {
  attempt_id: number
  room_id: number
  room_code: string
  room_title: string
  user_id: number
  username: string
  full_name: string | null
  violation_count: number
  status: string | null
  start_at: string | null
  end_at: string | null
  total_score: number | null
}

export interface ViolationPage {
  available: boolean
  total: number
  items: ViolationItem[]
}

export interface UserActivity {
  available: boolean
  rooms: { room_id: number; code: string; title: string; joined_at: string | null }[]
  attempts: {
    attempt_id: number
    room_id: number
    room_code: string
    room_title: string
    status: string | null
    start_at: string | null
    total_score: number | null
    violation_count: number
  }[]
}

export interface ViolationQuery {
  room_id?: number
  min_count?: number
  offset?: number
  limit?: number
}

/** Đủ 3 lần vi phạm thì bài bị kết thúc và đánh dấu (README). */
export const FLAG_THRESHOLD = 3

export interface BulkRowResult {
  row: number
  username: string | null
  role: string | null
  full_name: string | null
  errors: string[]
}

export interface BulkCreateResult {
  rows: BulkRowResult[]
  valid: number
  invalid: number
  created: AccountCreated[]
}

export interface AccountQuery {
  role?: Role
  q?: string
  offset?: number
  limit?: number
}

export const MAX_BULK_ROWS = 300

export const adminApi = {
  list: async (params: AccountQuery) =>
    (await apiClient.get<AccountPage>('/users', { params })).data,
  stats: async () => (await apiClient.get<AccountStats>('/users/stats')).data,
  create: async (input: AccountCreateInput) =>
    (await apiClient.post<AccountCreated>('/users', input)).data,
  update: async (id: number, input: AccountUpdateInput) =>
    (await apiClient.patch<AccountUser>(`/users/${id}`, input)).data,
  resetPassword: async (id: number) =>
    (await apiClient.post<AccountCreated>(`/users/${id}/reset-password`)).data,
  bulk: async (users: Record<string, string>[], dryRun: boolean, roomId?: number | null) =>
    (
      await apiClient.post<BulkCreateResult>(
        '/users/bulk',
        { users, room_id: roomId ?? null },
        { params: { dry_run: dryRun }, timeout: 120_000 },
      )
    ).data,
  rooms: async () => (await apiClient.get<RoomOverview>('/admin/rooms')).data,
  violations: async (params: ViolationQuery) =>
    (await apiClient.get<ViolationPage>('/admin/violations', { params })).data,
  activity: async (id: number) =>
    (await apiClient.get<UserActivity>(`/admin/users/${id}/activity`)).data,
}

export const ATTEMPT_STATUS_LABELS: Record<string, string> = {
  in_progress: 'Đang làm',
  submitted: 'Đã nộp',
  expired: 'Hết giờ',
}

export function formatTime(value: string | null): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  return date.toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' })
}

/** Số phút từ giờ đến mốc thời gian (âm nếu đã qua). */
export function minutesUntil(value: string | null, now = Date.now()): number | null {
  if (!value) return null
  const time = new Date(value).getTime()
  return Number.isNaN(time) ? null : Math.round((time - now) / 60_000)
}

export function formatDuration(minutes: number): string {
  const abs = Math.abs(minutes)
  if (abs < 60) return `${abs} phút`
  if (abs < 60 * 48)
    return `${Math.floor(abs / 60)} giờ ${abs % 60 ? `${abs % 60} phút` : ''}`.trim()
  return `${Math.round(abs / 1440)} ngày`
}

export const GENDER_LABELS: Record<Gender, string> = {
  Male: 'Nam',
  Female: 'Nữ',
  Other: 'Khác',
}

/** Lỗi từ API -> câu tiếng Việt hiển thị cho Admin. */
export function adminError(error: unknown): string {
  if (isAxiosError(error)) {
    if (!error.response) return 'Không kết nối được máy chủ. Kiểm tra backend đang chạy.'
    const detail = error.response.data?.detail
    if (typeof detail === 'string') return detail
    if (Array.isArray(detail) && detail.length > 0) {
      const first = detail[0] as { msg?: string }
      return (first.msg ?? 'Dữ liệu không hợp lệ').replace(/^Value error, /, '')
    }
    if (error.response.status === 403) return 'Chỉ Quản trị viên được thực hiện thao tác này.'
  }
  return 'Có lỗi xảy ra. Vui lòng thử lại.'
}

export function formatDate(value: string | null, withTime = false): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  return date.toLocaleString('vi-VN', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    ...(withTime ? { hour: '2-digit', minute: '2-digit' } : {}),
  })
}
