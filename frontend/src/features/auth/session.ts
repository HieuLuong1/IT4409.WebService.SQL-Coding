import { useSyncExternalStore } from 'react'

export type Role = 'admin' | 'teacher' | 'student'

/** Khớp UserRead của backend (app/modules/users/schemas.py). */
export interface AuthUser {
  id: number
  username: string
  email?: string | null
  role: Role | null
  full_name: string | null
  major: string | null
  identity_id: string | null
  gender: string | null
  created_at: string | null
}

export interface Session {
  token: string
  expiresAt: number // epoch ms
  user: AuthUser
}

export const ROLE_LABELS: Record<Role, string> = {
  student: 'Sinh viên',
  teacher: 'Giảng viên',
  admin: 'Quản trị viên',
}

/** Trang mặc định sau khi đăng nhập của từng vai trò. */
export function homePath(role: Role | null | undefined): string {
  return role === 'admin' ? '/admin' : '/workspace'
}

/** Trang chuyển tới sau khi đăng nhập. `fromPath` là trang đang mở lúc bị đẩy về /login —
 *  có thể do NGƯỜI TRƯỚC để lại (vd. sinh viên đăng xuất ở /workspace/quiz). Chỉ quay lại
 *  trang đó khi nó thuộc khu vực của vai trò vừa đăng nhập; nếu không, về trang mặc định. */
export function postLoginPath(role: Role | null | undefined, fromPath: string | null): string {
  const home = homePath(role)
  const isStudentOnlyPath =
    fromPath?.startsWith('/workspace/student') || fromPath?.includes('/student')
  if (
    fromPath &&
    !(role === 'teacher' && isStudentOnlyPath) &&
    (fromPath === home || fromPath.startsWith(`${home}/`) || fromPath.startsWith(`${home}?`))
  ) {
    return fromPath
  }
  return home
}

const KEY = 'queryx.session'
const listeners = new Set<() => void>()
let expiryTimer: ReturnType<typeof setTimeout> | undefined

// Ghi nhớ đăng nhập -> localStorage (giữ sau khi đóng trình duyệt); không -> sessionStorage.
// Truy cập storage có thể ném lỗi (chế độ riêng tư, bị chặn) nên luôn bọc try/catch.
function storages(): Storage[] {
  try {
    return [window.localStorage, window.sessionStorage]
  } catch {
    return []
  }
}

function readStored(): Session | null {
  for (const storage of storages()) {
    try {
      const raw = storage.getItem(KEY)
      if (!raw) continue
      const session = JSON.parse(raw) as Session
      if (session.token && session.expiresAt > Date.now()) return session
      storage.removeItem(KEY)
    } catch {
      /* dữ liệu hỏng -> bỏ qua */
    }
  }
  return null
}

let current: Session | null = readStored()

function setCurrent(session: Session | null) {
  current = session
  clearTimeout(expiryTimer)
  if (session) expiryTimer = setTimeout(clearSession, session.expiresAt - Date.now())
  listeners.forEach((listener) => listener())
}
setCurrent(current)

export function saveSession(session: Session, remember: boolean) {
  const [local, temporary] = storages()
  for (const storage of [local, temporary]) {
    try {
      storage?.removeItem(KEY)
    } catch {
      /* bỏ qua */
    }
  }
  try {
    ;(remember ? local : temporary)?.setItem(KEY, JSON.stringify(session))
  } catch {
    /* không lưu được thì vẫn đăng nhập trong tab này */
  }
  setCurrent(session)
}

export function clearSession() {
  for (const storage of storages()) {
    try {
      storage.removeItem(KEY)
    } catch {
      /* bỏ qua */
    }
  }
  if (current) setCurrent(null)
}

export function getSession(): Session | null {
  return current
}

function subscribe(listener: () => void) {
  listeners.add(listener)
  // Đăng nhập / đăng xuất ở tab khác
  const onStorage = (event: StorageEvent) => {
    if (event.key === KEY) setCurrent(readStored())
  }
  window.addEventListener('storage', onStorage)
  return () => {
    listeners.delete(listener)
    window.removeEventListener('storage', onStorage)
  }
}

export function useSession(): Session | null {
  return useSyncExternalStore(subscribe, getSession, getSession)
}

/** "Nguyễn Thị Oanh" -> "NO"; không có họ tên thì lấy 2 ký tự đầu username. */
export function initials(user: AuthUser): string {
  const words = (user.full_name ?? '').trim().split(/\s+/).filter(Boolean)
  if (words.length === 0) return user.username.slice(0, 2).toUpperCase()
  const first = words[0][0]
  const last = words.length > 1 ? words[words.length - 1][0] : ''
  return (first + last).toUpperCase()
}
