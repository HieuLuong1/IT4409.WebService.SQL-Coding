import { useState } from 'react'
import type { ReactNode } from 'react'
import { Link, NavLink, useNavigate } from 'react-router'
import { Icon } from '@/components/queryx/Icon'
import { AccountMenu } from '@/features/auth/AccountMenu'
import { clearSession } from '@/features/auth/session'
import './queryx.css'

export interface ShellNavItem {
  to: string
  label: ReactNode
  icon: string
  end?: boolean
  /** Ghi đè trạng thái active của NavLink (vd. trang con của "Phòng học"). */
  active?: boolean
}

export interface ShellSection {
  label: string
  items: ShellNavItem[]
}

interface AppShellProps {
  /** Trang chủ của vai trò: logo dẫn về đây. */
  home: string
  /** Nhãn cạnh chữ QueryX (ADMIN, EDU…). */
  badge: string
  sections: ShellSection[]
  /** Phần bên trái top bar (vd. ô tìm kiếm). Cụm tài khoản luôn nằm sát phải. */
  topbarStart?: ReactNode
  account: { fallbackName: string; fallbackInitials: string }
  showLogout?: boolean
  className?: string
  onNavigate?: () => void
  /** Hiển thị ngoài khung (modal, editor…). */
  overlay?: ReactNode
  children: ReactNode
}

/** Khung chung của admin, giảng viên và sinh viên: sidebar và top bar. */
export function AppShell({
  home,
  badge,
  sections,
  topbarStart,
  account,
  showLogout = true,
  className,
  onNavigate,
  overlay,
  children,
}: AppShellProps) {
  const navigate = useNavigate()
  const [mobileMenu, setMobileMenu] = useState(false)
  const close = () => {
    setMobileMenu(false)
    onNavigate?.()
  }

  return (
    <div className={className ? `qx-app ${className}` : 'qx-app'}>
      <aside className={`qx-sidebar ${mobileMenu ? 'mobile-open' : ''}`}>
        <Link to={home} className="qx-brand" onClick={() => setMobileMenu(false)}>
          <span className="qx-brand-mark">Q</span>
          <div>
            <strong>
              QueryX <small>{badge}</small>
            </strong>
          </div>
        </Link>
        {sections.map((section) => (
          <div key={section.label}>
            <div className="qx-nav-label">{section.label}</div>
            <nav>
              {section.items.map((item) => (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.end}
                  className={({ isActive }) => ((item.active ?? isActive) ? 'active' : undefined)}
                  onClick={close}
                >
                  <Icon name={item.icon} />
                  {item.label}
                </NavLink>
              ))}
            </nav>
          </div>
        ))}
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
          {topbarStart}
          <div className="qx-topbar-account">
            <span className="qx-separator" />
            <div className="qx-profile">
              <AccountMenu
                fallbackName={account.fallbackName}
                fallbackInitials={account.fallbackInitials}
              />
              {showLogout && (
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
              )}
            </div>
          </div>
        </header>
        <main className="qx-content">{children}</main>
      </div>
      {overlay}
    </div>
  )
}
