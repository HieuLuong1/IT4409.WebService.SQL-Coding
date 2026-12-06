import { isAxiosError } from 'axios'
import { apiClient } from '@/api/client'
import type { AuthUser, Role } from '@/features/auth/session'

/** Khớp các schema trong backend/app/modules/users/schemas.py và admin/schemas.py. */
export type AccountUser = AuthUser
export type Gender = 'Male' | 'Female' | 'Other'

export interface AccountPage {
  items: AccountUser[]
  total: number
}

/** Mật khẩu luôn do backend sinh và gửi thẳng tới email người dùng; Admin không đặt / xem. */
export interface AccountCreateInput {
  /** Giảng viên / Admin. Sinh viên gửi mssv, backend sinh tên đăng nhập + email. */
  username?: string
  mssv?: string
  role: Role
  /** Bắt buộc với giảng viên / Admin (nơi nhận mật khẩu). */
  email?: string
  full_name?: string
  major?: string
  identity_id?: string
  gender?: Gender
}

export interface AccountUpdateInput {
  email?: string | null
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
}

export interface AccountStats {
  total: number
  by_role: Record<Role, number>
  created_last_7_days: number
  recent: AccountUser[]
  /** null khi CSDL chưa có bảng phòng / lượt làm bài. */
  activity: ActivityStats | null
}

export interface SystemLogEntry {
  timestamp: string
  level: 'DEBUG' | 'INFO' | 'WARNING' | 'ERROR' | 'CRITICAL'
  logger: string
  message: string
  event: string | null
  details: Record<string, unknown>
  exception: string | null
}

export interface SystemLogPage {
  available: boolean
  total: number
  items: SystemLogEntry[]
}

/** Kết nối WebSocket của backend đang chạy. */
export interface RealtimeInfo {
  connections: number
  peak_connections: number
  online_students: number
  active_rooms: number
  slow_disconnects: number
  connection_limit: number
  students_per_room_limit: number
  sandbox_concurrent_operations: number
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

/** Đủ 3 lần vi phạm thì bài bị kết thúc và đánh dấu (README). */
export const FLAG_THRESHOLD = 3

export interface AccountQuery {
  role?: Role
  q?: string
  offset?: number
  limit?: number
}

/** Một dòng của "Tạo theo danh sách": tên đăng nhập, họ tên, ngành (SV) / mã GV (GV), email. */
export interface BulkUserRow {
  username: string
  full_name: string
  extra: string
  email: string
}

export interface BulkCreateResult {
  /** Các dòng đã được tạo và đã gửi mật khẩu qua email. */
  created: AccountUser[]
  /** Dòng sai / trùng / gửi email lỗi bị bỏ qua, không ảnh hưởng các dòng khác. */
  errors: { row: number; username: string; errors: string[] }[]
}

/** Khớp MAX_BULK_ROWS ở backend (app/modules/users/schemas.py): Gmail cá nhân gửi tối đa
 *  500 email / 24 giờ, mỗi tài khoản cần 1 email mật khẩu. */
export const MAX_BULK_ROWS = 500

export const adminApi = {
  list: async (params: AccountQuery) =>
    (await apiClient.get<AccountPage>('/users', { params })).data,
  stats: async () => (await apiClient.get<AccountStats>('/users/stats')).data,
  create: async (input: AccountCreateInput) =>
    (await apiClient.post<AccountUser>('/users', input, { timeout: 60_000 })).data,
  update: async (id: number, input: AccountUpdateInput) =>
    (await apiClient.patch<AccountUser>(`/users/${id}`, input)).data,
  bulkCreate: async (role: 'student' | 'teacher', users: BulkUserRow[]) =>
    // Gửi email cho từng người trước khi lưu: 500 dòng có thể mất vài phút -> chờ tối đa 15 phút
    (await apiClient.post<BulkCreateResult>('/users/bulk', { role, users }, { timeout: 900_000 }))
      .data,
  resetPassword: async (id: number) =>
    (await apiClient.post<AccountUser>(`/users/${id}/reset-password`, null, { timeout: 60_000 }))
      .data,
  activity: async (id: number) =>
    (await apiClient.get<UserActivity>(`/admin/users/${id}/activity`)).data,
  realtime: async () => (await apiClient.get<RealtimeInfo>('/admin/realtime')).data,
  logs: async (params: { level?: string; q?: string; limit?: number; offset?: number }) =>
    (await apiClient.get<SystemLogPage>('/admin/logs', { params })).data,
}

export const ATTEMPT_STATUS_LABELS: Record<string, string> = {
  in_progress: 'Đang làm',
  submitted: 'Đã nộp',
  expired: 'Hết giờ',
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
