import { isAxiosError } from 'axios'
import { apiClient } from '@/api/client'
import type { AuthUser, Role } from './session'

export interface LoginInput {
  username: string
  password: string
  role: Role
  remember: boolean
}

export interface LoginResponse {
  access_token: string
  token_type: 'bearer'
  expires_in: number
  user: AuthUser
}

export const authApi = {
  login: async (input: LoginInput) =>
    (await apiClient.post<LoginResponse>('/auth/login', input)).data,
  me: async () => (await apiClient.get<AuthUser>('/auth/me')).data,
  changePassword: async (input: ChangePasswordInput) => {
    await apiClient.post('/auth/change-password', input)
  },
  forgotPassword: async (username: string) =>
    (await apiClient.post<{ detail: string }>('/auth/forgot-password', { username })).data,
}

/** Thông báo lỗi tiếng Việt cho popup "Quên mật khẩu". */
export function forgotPasswordErrorMessage(error: unknown): string {
  if (isAxiosError(error)) {
    if (!error.response) return 'Không kết nối được máy chủ.'
    const detail = error.response.data?.detail
    if (typeof detail === 'string') return detail
  }
  return 'Chưa gửi được. Vui lòng thử lại.'
}

export interface ChangePasswordInput {
  current_password: string
  new_password: string
}

/** Thông báo lỗi tiếng Việt cho form đổi mật khẩu. */
export function changePasswordErrorMessage(error: unknown): string {
  if (isAxiosError(error)) {
    if (!error.response) return 'Không kết nối được máy chủ.'
    const detail = error.response.data?.detail
    if (error.response.status === 400 && typeof detail === 'string') return detail
    if (error.response.status === 422) return 'Mật khẩu mới cần 8–128 ký tự.'
    if (error.response.status === 401) return 'Phiên đăng nhập đã hết hạn.'
  }
  return 'Không đổi được mật khẩu. Vui lòng thử lại.'
}

/** Thông báo lỗi tiếng Việt cho màn hình đăng nhập. */
export function loginErrorMessage(error: unknown): string {
  if (isAxiosError(error)) {
    if (!error.response)
      return 'Không kết nối được máy chủ. Kiểm tra backend đang chạy rồi thử lại.'
    const detail = error.response.data?.detail
    if (error.response.status === 401 && typeof detail === 'string') return detail
    if (error.response.status === 422) return 'Vui lòng nhập đầy đủ tên đăng nhập và mật khẩu.'
  }
  return 'Đăng nhập không thành công. Vui lòng thử lại sau.'
}
