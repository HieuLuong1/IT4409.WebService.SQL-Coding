import { useCallback, useEffect, useRef, useState } from 'react'
import { App as AntApp } from 'antd'
import { Link, matchPath, NavLink, Outlet, useLocation, useNavigate } from 'react-router'
import { useRealtimeChannel } from '@/api/realtime'
import { workspaceSocketPath } from '@/api/workspace-realtime'
import type { WorkspaceEvent } from '@/api/workspace-realtime'
import { Icon } from '@/components/queryx/Icon'
import { RoomEditor } from '@/features/rooms/RoomEditor'
import { apiError, blankRoom, workspaceApi } from '@/features/rooms/model'
import type { Room } from '@/features/rooms/model'
import type { Workspace } from '@/hooks/useWorkspace'
import { blankDesign, DESIGN_KEY, readDesigns } from '@/features/rooms/design'
import { clearSession, initials, ROLE_LABELS, useSession } from '@/features/auth/session'
import type { RoomDesign, RoomMode } from '@/features/rooms/design'
import './queryx.css'

type EditorState = { room: Room; step: number; mode?: RoomMode } | null
const navigation = [
  { to: '/workspace', label: 'Tất cả phòng', icon: 'grid', end: true },
  { to: '/workspace/practice', label: 'Phòng luyện tập', icon: 'room' },
  { to: '/workspace/exams', label: 'Phòng thi', icon: 'exam' },
  { to: '/workspace/databases', label: 'CSDL & Dữ liệu mẫu', icon: 'database' },
  { to: '/workspace/questions', label: 'Ngân hàng câu hỏi', icon: 'book' },
  { to: '/workspace/lectures', label: 'Bài giảng', icon: 'play' },
  { to: '/workspace/quiz', label: 'Ôn tập trắc nghiệm', icon: 'check' },
]

export function QueryXLayout() {
  const [rooms, setRooms] = useState<Room[]>([])
  const [designs, setDesigns] = useState(readDesigns)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [editor, setEditor] = useState<EditorState>(null)
  const [mobileMenu, setMobileMenu] = useState(false)
  const [search, setSearch] = useState('')
  const { message, modal } = AntApp.useApp()
  const session = useSession()
  const location = useLocation()
  const navigate = useNavigate()
  const student = location.pathname.includes('/student/')
  const roomMatch = matchPath('/workspace/:page/:id', location.pathname)
  const activeRoomId =
    roomMatch && ['rooms', 'student'].includes(roomMatch.params.page || '')
      ? roomMatch.params.id
      : undefined
  const mounted = useRef(false)
  const refreshState = useRef<{ pending: Promise<void> | null; again: boolean }>({
    pending: null,
    again: false,
  })
  const notify = (text: string) => {
    void message.info(text)
  }
  const refresh = useCallback((): Promise<void> => {
    const state = refreshState.current
    state.again = true
    if (state.pending) return state.pending
    // Nếu có commit mới khi GET đang chạy, đọc lại sau GET đó để tránh ghi đè dữ liệu mới.
    state.pending = (async () => {
      try {
        do {
          state.again = false
          const data = await workspaceApi.rooms()
          if (mounted.current) {
            setRooms(data)
            setError('')
          }
        } while (state.again && mounted.current)
      } catch (error) {
        if (mounted.current) setError(apiError(error))
        throw error
      } finally {
        state.pending = null
        if (mounted.current) setLoading(false)
      }
    })()
    return state.pending
  }, [])
  useEffect(() => {
    mounted.current = true
    void refresh().catch(() => { })
    return () => {
      mounted.current = false
    }
  }, [refresh])
  const connection = useRealtimeChannel<WorkspaceEvent>(
    workspaceSocketPath(activeRoomId),
    (event) => {
      if (event.type === 'error') {
        setError(event.data.message)
        return
      }
      if (activeRoomId && event.roomId !== activeRoomId) return
      if (event.type === 'room_snapshot' && !refreshState.current.pending) {
        setRooms((previous) =>
          previous.some((room) => room.id === event.data.id)
            ? previous.map((room) => (room.id === event.data.id ? event.data : room))
            : [event.data, ...previous],
        )
      }
      // Sự kiện là thông báo commit; REST/snapshot luôn là nguồn trạng thái mới nhất.
      void refresh().catch(() => { })
    },
  )
  async function saveRoom(room: Room, design?: RoomDesign) {
    try {
      const saved = await workspaceApi.save(room)
      setRooms((previous) =>
        previous.some((r) => r.id === saved.id)
          ? previous.map((r) => (r.id === saved.id ? saved : r))
          : [saved, ...previous],
      )
      if (design) {
        const next = { ...designs, [saved.id]: design }
        setDesigns(next)
        try {
          localStorage.setItem(DESIGN_KEY, JSON.stringify(next))
        } catch {
          void message.warning(
            'Phòng đã lưu vào PostgreSQL, nhưng bản thiết kế chỉ giữ được trong phiên này. Hãy xuất bản thiết kế để tránh mất khi tải lại.',
          )
        }
      }
      setError('')
      return true
    } catch (error) {
      setError(apiError(error))
      void message.error(apiError(error))
      return false
    }
  }
  function removeRoom(id: string) {
    modal.confirm({
      centered: true,
      className: 'qx-confirm-modal',
      title: 'Xóa phòng này?',
      content:
        'Xóa phòng khỏi PostgreSQL. Phòng đã có lượt làm bài sẽ được giữ lại; hãy đóng phòng thay vì xóa.',
      okText: 'Xóa phòng',
      cancelText: 'Giữ lại',
      okButtonProps: { danger: true },
      onOk: async () => {
        try {
          await workspaceApi.remove(id)
          setRooms((previous) => previous.filter((room) => room.id !== id))
          const next = { ...designs }
          delete next[id]
          setDesigns(next)
          try {
            localStorage.setItem(DESIGN_KEY, JSON.stringify(next))
          } catch {
            /* stale metadata cannot restore a deleted room */
          }
          void message.success('Đã xóa phòng.')
        } catch (error) {
          void message.error(apiError(error))
          throw error
        }
      },
    })
  }
  return (
    <div className="qx-app">
      <aside className={`qx-sidebar ${mobileMenu ? 'mobile-open' : ''}`}>
        <Link to="/workspace" className="qx-brand" onClick={() => setMobileMenu(false)}>
          <span className="qx-brand-mark">Q</span>
          <div>
            <strong>
              QueryX <small>EDU</small>
            </strong>
            <span>HUST · SoICT Portal</span>
          </div>
        </Link>
        <div className="qx-portal">
          <Icon name="settings" size={13} />
          CỔNG GIẢNG VIÊN <code>POSTGRESQL</code>
        </div>
        <div className="qx-nav-label">KHÔNG GIAN GIẢNG DẠY</div>
        <nav>
          {navigation.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              onClick={() => {
                setMobileMenu(false)
                setSearch('')
              }}
            >
              <Icon name={item.icon} />
              {item.label}
            </NavLink>
          ))}
        </nav>
        <div className="qx-sidebar-bottom">
          <span className={`qx-dot ${error ? 'amber' : 'green'}`} />
          <strong>KHÔNG GIAN THỰC HÀNH</strong>
          <p>Quản lý phòng và bài nộp SQL</p>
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
          <div className="qx-top-search">
            <Icon name="search" size={17} />
            <input
              aria-label="Tìm kiếm phòng"
              placeholder="Tìm kiếm tên phòng hoặc mã phòng…"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value)
                if (location.pathname !== '/workspace') navigate('/workspace')
              }}
            />
            {search && (
              <button
                className="qx-icon-btn"
                aria-label="Xóa tìm kiếm"
                onClick={() => setSearch('')}
              >
                <Icon name="close" size={14} />
              </button>
            )}
          </div>
          <span className="qx-school">⌂ ĐHBK Hà Nội · SoICT</span>
          <span className="qx-separator" />
          <div className="qx-profile">
            <div>
              <strong>
                {session?.user.full_name ?? session?.user.username ?? 'QueryX Workspace'}
              </strong>
              <small>
                {session?.user.role ? ROLE_LABELS[session.user.role] : 'Môi trường phát triển'}
              </small>
            </div>
            <span className="qx-avatar">{session ? initials(session.user) : 'QX'}</span>
            {session && (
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
        </header>
        <main className="qx-content">
          {error && (
            <div className="qx-alert error" role="alert">
              {error}
              <button
                className="qx-btn"
                onClick={() => {
                  setLoading(true)
                  void refresh().catch(() => { })
                }}
              >
                Thử lại
              </button>
            </div>
          )}
          <div className="qx-connection-status">
            <span
              className={`qx-dot ${loading || error || connection !== 'open' ? 'amber' : 'green'}`}
            />
            {loading
              ? 'Đang tải dữ liệu…'
              : error
                ? 'Chưa thể đồng bộ dữ liệu'
                : connection === 'open'
                  ? 'Dữ liệu đã đồng bộ · Đang nhận cập nhật trực tiếp'
                  : connection === 'closed'
                    ? 'Kết nối trực tiếp đã đóng · Tải lại trang để kết nối lại'
                    : connection === 'reconnecting'
                      ? 'Đang kết nối lại · Dữ liệu sẽ được đồng bộ khi kết nối phục hồi'
                      : 'Đang kết nối cập nhật trực tiếp…'}
          </div>
          {loading ? (
            <div className="qx-panel qx-empty" role="status">
              Đang tải dữ liệu PostgreSQL…
            </div>
          ) : (
            <Outlet
              context={
                {
                  rooms,
                  designs,
                  saveRoom,
                  removeRoom,
                  editRoom: (room = blankRoom(), step = 0, mode?: RoomMode) =>
                    setEditor({ room, step, mode }),
                  notify,
                  refresh,
                  loading,
                  search,
                  student,
                } satisfies Workspace
              }
            />
          )}
        </main>
        <footer className="qx-page-footer">
          <span>
            QueryX <b>EDU</b> · Think. Query. Conquer.
          </span>
          <span>Không gian học SQL dành cho lớp học</span>
        </footer>
      </div>
      {editor && (
        <RoomEditor
          initial={editor.room}
          initialStep={editor.step}
          initialDesign={
            designs[editor.room.id] ||
            blankDesign(
              editor.mode || (editor.room.id.startsWith('new-') ? 'practice' : 'unclassified'),
            )
          }
          onClose={() => setEditor(null)}
          onSave={async (room, design) => {
            const success = await saveRoom(room, design)
            if (success)
              void message.success(
                'Đã lưu dữ liệu phòng vào PostgreSQL; bản thiết kế bổ sung lưu trên máy này.',
              )
            return success
          }}
        />
      )}
    </div>
  )
}
