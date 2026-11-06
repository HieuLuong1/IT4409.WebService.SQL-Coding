import axios from 'axios'
import { clearSession, getSession } from '@/features/auth/session'

// Local: '' -> gọi /api/v1 qua Vite proxy. Production: URL backend từ VITE_API_BASE_URL.
export const API_BASE_URL = `${(import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '')}/api/v1`

export const apiClient = axios.create({ baseURL: API_BASE_URL, timeout: 20_000 })

// Gắn token vào mọi request khi đã đăng nhập
apiClient.interceptors.request.use((config) => {
  const session = getSession()
  if (session) config.headers.Authorization = `Bearer ${session.token}`
  return config
})

// Token hết hạn / không hợp lệ -> xoá phiên; RequireAuth tự chuyển về /login
apiClient.interceptors.response.use(undefined, (error) => {
  if (
    axios.isAxiosError(error) &&
    error.response?.status === 401 &&
    !error.config?.url?.endsWith('/auth/login')
  ) {
    clearSession()
  }
  return Promise.reject(error)
})
