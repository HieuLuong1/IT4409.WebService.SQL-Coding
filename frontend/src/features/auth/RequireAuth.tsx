import type { ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router'
import { useSession } from './session'

/** Chưa đăng nhập -> chuyển tới /login, đăng nhập xong quay lại đúng trang đang mở. */
export function RequireAuth({ children }: { children: ReactNode }) {
  const session = useSession()
  const location = useLocation()
  if (!session) return <Navigate to="/login" replace state={{ from: location }} />
  return children
}

/** Workspace management belongs to teachers/admins; students keep their room workflow. */
export function RequireTeacher({ children }: { children: ReactNode }) {
  const session = useSession()
  if (!session) return <Navigate to="/login" replace />
  if (session.user.role === 'student') return <Navigate to="/workspace" replace />
  return children
}
