import type { ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router'
import { homePath, useSession } from './session'
import type { Role } from './session'

/** Chưa đăng nhập -> chuyển tới /login, đăng nhập xong quay lại đúng trang đang mở.
 *  Có `roles` mà vai trò không khớp -> về trang mặc định của vai trò đó. */
export function RequireAuth({ children, roles }: { children: ReactNode; roles?: Role[] }) {
  const session = useSession()
  const location = useLocation()
  if (!session) return <Navigate to="/login" replace state={{ from: location }} />
  const role = session.user.role
  if (roles && (!role || !roles.includes(role))) return <Navigate to={homePath(role)} replace />
  return children
}

/** Workspace management belongs to teachers/admins; students keep their room workflow. */
export function RequireTeacher({ children }: { children: ReactNode }) {
  const session = useSession()
  if (!session) return <Navigate to="/login" replace />
  if (session.user.role === 'student') return <Navigate to="/workspace" replace />
  return children
}

/** "/" -> trang chủ theo vai trò. */
export function HomeRedirect() {
  const session = useSession()
  return <Navigate to={session ? homePath(session.user.role) : '/login'} replace />
}
