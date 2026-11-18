import { useEffect, useRef, useState } from 'react'
import { Link, NavLink, Outlet, useNavigate } from 'react-router'
import { Icon } from '@/components/queryx/Icon'
import { clearSession, ROLE_LABELS, useSession } from '@/features/auth/session'
import { useAdminRooms, useAdminStats } from './queries'
import '@/layouts/queryx.css'
import './admin.css'

interface NavItem {
  to: string
  label: string
  icon: string
  end?: boolean
}

const NAV_GROUPS: { title: string; items: NavItem[] }[] = [
  {
    title: 'TỔNG QUAN QUẢN TRỊ',
    items: [{ to: '/admin', label: 'Dashboard toàn hệ thống', icon: 'grid', end: true }],
  },
  {
    title: 'QUẢN LÝ NGƯỜI DÙNG & TÀI KHOẢN',
    items: [
      { to: '/admin/accounts', label: 'Tài khoản & Định danh', icon: 'users' },
      { to: '/admin/import', label: 'Nhập tài khoản hàng loạt', icon: 'user-plus' },
      { to: '/admin/roles', label: 'Vai trò & Quyền hạn', icon: 'shield' },
    ],
  },
  {
    title: 'ĐIỀU HÀNH ĐÀO TẠO & KHẢO THÍ',
    items: [
      { to: '/admin/sessions', label: 'Phiên thi & Phòng lab SQL', icon: 'activity' },
      { to: '/admin/violations', label: 'Nhật ký vi phạm', icon: 'alert' },
    ],
  },
]

export function AdminLayout() {
  const session = useSession()
  const navigate = useNavigate()
  const [mobileMenu, setMobileMenu] = useState(false)
  const [search, setSearch] = useState('')
  const searchInput = useRef<HTMLInputElement>(null)
  const stats = useAdminStats()
  const rooms = useAdminRooms()
  const flagged = stats.data?.activity?.flagged_attempts ?? 0
  const openRooms = rooms.data?.items.filter((room) => ['live', 'practice'].includes(room.phase))
  const live = rooms.data?.items.filter((room) => room.phase === 'live').length ?? 0
  const connected = stats.isSuccess

  // Ctrl+K / ⌘K: tìm tài khoản từ mọi trang quản trị
  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault()
        searchInput.current?.focus()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  return (
    <div className="qx-app qx-admin">
      <aside className={`qx-sidebar ${mobileMenu ? 'mobile-open' : ''}`}>
        <Link to="/admin" className="qx-admin-brand" onClick={() => setMobileMenu(false)}>
          <span className="qx-admin-brand-mark">
            <Icon name="terminal" size={20} />
          </span>
          <span>
            <strong>
              QueryX <small>ADMIN</small>
            </strong>
            <span>SoICT · ĐH Bách khoa Hà Nội</span>
          </span>
        </Link>
        {NAV_GROUPS.map((group) => (
          <div key={group.title} className="qx-admin-nav-group">
            <div className="qx-nav-label">{group.title}</div>
            <nav aria-label={group.title}>
              {group.items.map((item) => (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.end}
                  onClick={() => setMobileMenu(false)}
                >
                  <Icon name={item.icon} />
                  {item.label}
                  {item.to === '/admin/violations' && flagged > 0 && (
                    <span className="qx-nav-count">{flagged}</span>
                  )}
                </NavLink>
              ))}
            </nav>
          </div>
        ))}
        <div className="qx-admin-nav-group">
          <div className="qx-nav-label">KHÔNG GIAN GIẢNG DẠY</div>
          <nav aria-label="Không gian giảng dạy">
            <NavLink to="/workspace" onClick={() => setMobileMenu(false)}>
              <Icon name="book" />
              Phòng, CSDL & câu hỏi
            </NavLink>
          </nav>
        </div>
        <div className="qx-admin-cluster">
          <div>
            <span>CSDL QUERYX · POSTGRESQL</span>
            <b>{rooms.data ? `${rooms.data.items.length} phòng` : '—'}</b>
          </div>
          <p>
            <span className={`qx-dot ${connected ? 'green' : 'amber'}`} />
            {connected
              ? `${openRooms?.length ?? 0} phòng đang mở · ${live} ca thi đang diễn ra`
              : 'Đang kết nối CSDL…'}
          </p>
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
        <header className="qx-topbar qx-admin-topbar">
          <button
            className="qx-icon-btn qx-mobile-toggle"
            aria-label="Mở menu"
            onClick={() => setMobileMenu(!mobileMenu)}
          >
            ☰
          </button>
          <form
            className="qx-admin-search"
            role="search"
            onSubmit={(event) => {
              event.preventDefault()
              const query = search.trim()
              navigate(query ? `/admin/accounts?q=${encodeURIComponent(query)}` : '/admin/accounts')
              setSearch('')
              searchInput.current?.blur()
            }}
          >
            <Icon name="search" size={16} />
            <input
              ref={searchInput}
              aria-label="Tìm tài khoản"
              placeholder="Tìm tài khoản…"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
            <kbd>Ctrl+K</kbd>
          </form>
          <div className={`qx-admin-status ${connected ? 'ok' : stats.isError ? 'down' : ''}`}>
            <span className="qx-dot" />
            <span>
              PostgreSQL ·{' '}
              <b>{connected ? 'Đã kết nối' : stats.isError ? 'Mất kết nối' : 'Đang kết nối'}</b>
            </span>
          </div>
          <Link className="qx-admin-topbtn" to="/admin/violations">
            <Icon name="file" size={16} />
            Nhật ký vi phạm
          </Link>
          <Link
            className="qx-admin-bell"
            to="/admin/violations?flagged=1"
            aria-label={
              flagged ? `${flagged} lượt thi bị đánh dấu vi phạm` : 'Không có cảnh báo vi phạm'
            }
            title={flagged ? `${flagged} lượt thi bị đánh dấu vi phạm` : 'Không có cảnh báo'}
          >
            <Icon name="bell" size={18} />
            {flagged > 0 && <span />}
          </Link>
          <div className="qx-profile qx-admin-profile">
            <div>
              <strong>{session?.user.full_name ?? session?.user.username}</strong>
              <small>{session?.user.role ? ROLE_LABELS[session.user.role] : ''} · SoICT</small>
            </div>
            <span className="qx-admin-avatar" aria-hidden="true">
              <Icon name="user" size={17} />
            </span>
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
        <main className="qx-content qx-admin-content">
          <Outlet />
        </main>
        <footer className="qx-page-footer">
          <span>
            QueryX <b>ADMIN</b> · Think. Query. Conquer.
          </span>
          <span>Tài khoản chỉ do Quản trị viên cấp, không có đăng ký công khai</span>
        </footer>
      </div>
    </div>
  )
}
