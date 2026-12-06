import { useState } from 'react'
import { Link, NavLink, Outlet, useNavigate } from 'react-router'
import { Icon } from '@/components/queryx/Icon'
import { clearSession, initials, ROLE_LABELS, useSession } from '@/features/auth/session'
import { useAdminStats } from './queries'
import '@/layouts/queryx.css'
import './admin.css'

/** Admin: cấp & quản lý tài khoản, theo dõi toàn bộ thông tin (README, đề bài mục 4c). */
const NAVIGATION = [
  { to: '/admin', label: 'Tổng quan', icon: 'grid', end: true },
  { to: '/admin/accounts', label: 'Tài khoản', icon: 'users' },
  { to: '/admin/logs', label: 'Nhật ký hệ thống', icon: 'list' },
]

/** Khung trang quản trị: dùng chung bố cục và class với không gian giảng dạy (QueryXLayout). */
export function AdminLayout() {
  const session = useSession()
  const navigate = useNavigate()
  const [mobileMenu, setMobileMenu] = useState(false)
  const stats = useAdminStats()

  return (
    <div className="qx-app qx-admin">
      <aside className={`qx-sidebar ${mobileMenu ? 'mobile-open' : ''}`}>
        <Link to="/admin" className="qx-brand" onClick={() => setMobileMenu(false)}>
          <span className="qx-brand-mark">Q</span>
          <div>
            <strong>
              QueryX <small>ADMIN</small>
            </strong>
            <span>HUST · SoICT Portal</span>
          </div>
        </Link>
        <div className="qx-portal">
          <Icon name="shield" size={13} />
          CỔNG QUẢN TRỊ
        </div>
        <div className="qx-nav-label">QUẢN TRỊ HỆ THỐNG</div>
        <nav>
          {NAVIGATION.map((item) => (
            <NavLink key={item.to} to={item.to} end={item.end} onClick={() => setMobileMenu(false)}>
              <Icon name={item.icon} />
              {item.label}
            </NavLink>
          ))}
        </nav>
        <div className="qx-sidebar-bottom">
          <span className={`qx-dot ${stats.isError ? 'amber' : 'green'}`} />
          <strong>QUẢN TRỊ VIÊN</strong>
          <p>Cấp tài khoản và theo dõi hệ thống</p>
          <span>QueryX · SQL Learning Workspace</span>
        </div>
      </aside>
      {mobileMenu && (
        <button
          className="qx-menu-scrim"
          aria-label="Đóng menu"
          onClick={() => setMobileMenu(false)}
        />
      )}
      <div className="qx-main">
        <header className="qx-topbar">
          <button
            className="qx-icon-btn qx-mobile-toggle"
            aria-label="Mở menu"
            onClick={() => setMobileMenu(!mobileMenu)}
          >
            ☰
          </button>
          <span className="qx-admin-spacer" />
          <span className="qx-school">⌂ ĐHBK Hà Nội · SoICT</span>
          <span className="qx-separator" />
          <div className="qx-profile">
            <div>
              <strong>{session?.user.full_name ?? session?.user.username}</strong>
              <small>{session?.user.role ? ROLE_LABELS[session.user.role] : ''}</small>
            </div>
            <span className="qx-avatar">{session ? initials(session.user) : 'AD'}</span>
            <button
              className="qx-icon-btn"
              aria-label="Đăng xuất"
              title="Đăng xuất"
              onClick={() => {
                clearSession()
                navigate('/login', { replace: true })
              }}
            >
              <Icon name="logout" size={17} />
            </button>
          </div>
        </header>
        <main className="qx-content">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
