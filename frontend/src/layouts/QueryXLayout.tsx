import { useCallback, useEffect, useRef, useState } from 'react'
import { App as AntApp } from 'antd'
import { Link, matchPath, NavLink, Outlet, useLocation, useNavigate } from 'react-router'
import { useRealtimeChannel } from '@/api/realtime'
import { workspaceSocketPath } from '@/api/workspace-realtime'
import type { RoomPresence, WorkspaceEvent } from '@/api/workspace-realtime'
import { Icon } from '@/components/queryx/Icon'
import { RoomEditor } from '@/features/rooms/RoomEditor'
import { apiError, blankRoom, roomHasEnded, roomMode, workspaceApi } from '@/features/rooms/model'
import type { Room } from '@/features/rooms/model'
import type { Workspace } from '@/hooks/useWorkspace'
import { blankDesign } from '@/features/rooms/design'
import { clearSession, initials, ROLE_LABELS, useSession } from '@/features/auth/session'
import type { RoomDesign, RoomMode } from '@/features/rooms/design'
import './queryx.css'

type EditorState = { room: Room; step: number; mode?: RoomMode } | null
const navigation = [
  { to: '/workspace', label: 'Phòng học', icon: 'grid', end: true },
  { to: '/workspace/resources', label: 'DB & Câu hỏi', icon: 'database' },
  { to: '/workspace/statistics', label: 'Điểm & Hoạt động', icon: 'chart' },
  { to: '/workspace/lectures', label: 'Bài giảng', icon: 'play' },
  { to: '/workspace/quiz', label: 'Ôn tập trắc nghiệm', icon: 'check' },
  { to: '/workspace/quiz-sessions', label: 'Log ôn tập', icon: 'clock' },
]

export function QueryXLayout() {
  const [rooms, setRooms] = useState<Room[]>([])
  const [designs, setDesigns] = useState<Record<string, RoomDesign>>({})
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [editor, setEditor] = useState<EditorState>(null)
  const [mobileMenu, setMobileMenu] = useState(false)
  const [search, setSearch] = useState('')
  const [realtimeVersion, setRealtimeVersion] = useState(0)
  const [presence, setPresence] = useState<Record<string, RoomPresence>>({})
  const { message, modal } = AntApp.useApp()
  const session = useSession()
  const location = useLocation()
  const navigate = useNavigate()
  const canManage = session?.user.role !== 'student'
  const standalone = location.pathname === '/workspace/resources'
  const pageSearch =
    standalone ||
    location.pathname === '/workspace/statistics' ||
    location.pathname.startsWith('/workspace/quiz') ||
    location.pathname.startsWith('/workspace/lectures')
  const student = session?.user.role === 'student'
  const roomMatch = matchPath('/workspace/:page/:id', location.pathname)
  const activeRoomId =
    roomMatch && ['rooms', 'student'].includes(roomMatch.params.page || '')
      ? roomMatch.params.id
      : undefined
  const socketRoomId =
    activeRoomId &&
    (canManage || rooms.some((r) => r.id === activeRoomId && r.joined && r.status !== 'closed'))
      ? activeRoomId
      : undefined
  const activeRoomRef = useRef(activeRoomId)
  const refreshTimer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)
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
          const roomId = activeRoomRef.current
          const index = await workspaceApi.rooms()
          const detail =
            roomId && index.some((r) => r.id === roomId) ? await workspaceApi.room(roomId) : null
          const data = detail ? index.map((r) => (r.id === detail.id ? detail : r)) : index
          if (mounted.current && roomId === activeRoomRef.current) {
            setRooms(data)
            setDesigns(
              Object.fromEntries(data.map((r) => [r.id, r.design || blankDesign(roomMode(r))])),
            )
            setError('')
          } else if (mounted.current) {
            state.again = true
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
    return () => {
      mounted.current = false
      clearTimeout(refreshTimer.current)
    }
  }, [refresh])
  useEffect(() => {
    activeRoomRef.current = activeRoomId
    void refresh().catch(() => {})
  }, [activeRoomId, refresh])
  useEffect(() => {
    let nextDeadline = Infinity
    for (const room of rooms) {
      if (room.status === 'closed' || !room.endsAt) continue
      const deadline = Date.parse(room.endsAt)
      if (deadline < nextDeadline) nextDeadline = deadline
    }
    if (!Number.isFinite(nextDeadline)) return

    const delay = Math.min(Math.max(0, nextDeadline - Date.now()), 2_147_483_647)
    const timer = window.setTimeout(() => {
      const now = Date.now()
      setRooms((previous) =>
        previous.map((room) =>
          room.status !== 'closed' && roomHasEnded(room, now)
            ? { ...room, status: 'closed', configuredStatus: room.configuredStatus ?? room.status }
            : room,
        ),
      )
    }, delay)
    return () => window.clearTimeout(timer)
  }, [rooms])
  const connection = useRealtimeChannel<WorkspaceEvent>(
    workspaceSocketPath(socketRoomId),
    (event) => {
      if (event.type === 'error') {
        setError(event.data.message)
        return
      }
      setRealtimeVersion((version) => version + 1)
      if (event.type === 'presence_changed') {
        setPresence((previous) => ({ ...previous, [event.data.roomId]: event.data }))
        return
      }
      if (socketRoomId && event.roomId !== socketRoomId) return
      if (event.type === 'room_deleted') {
        setRooms((previous) => previous.filter((room) => room.id !== event.roomId))
        if (event.roomId === activeRoomId) navigate('/workspace')
      }
      if (event.type === 'room_snapshot' && !refreshState.current.pending) {
        setRooms((previous) =>
          previous.some((room) => room.id === event.data.id)
            ? previous.map((room) => (room.id === event.data.id ? event.data : room))
            : [event.data, ...previous],
        )
      }
      // Sự kiện là thông báo commit; REST/snapshot luôn là nguồn trạng thái mới nhất.
      if (!refreshTimer.current)
        refreshTimer.current = setTimeout(() => {
          refreshTimer.current = undefined
          void refresh().catch(() => {})
        }, 350)
    },
  )
  async function saveRoom(room: Room, design?: RoomDesign) {
    try {
      const saved = await workspaceApi.save(room, design)
      setRooms((previous) =>
        previous.some((r) => r.id === saved.id)
          ? previous.map((r) => (r.id === saved.id ? saved : r))
          : [saved, ...previous],
      )
      if (saved.design) setDesigns((previous) => ({ ...previous, [saved.id]: saved.design! }))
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
      width: 440,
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
          {student ? 'CỔNG SINH VIÊN' : 'CỔNG GIẢNG VIÊN'} <code>POSTGRESQL</code>
        </div>
        <div className="qx-nav-label">
          {student ? 'KHÔNG GIAN HỌC TẬP' : 'KHÔNG GIAN GIẢNG DẠY'}
        </div>
        <nav>
          {navigation
            .filter(
              (item) =>
                (canManage ||
                  !['/workspace/resources', '/workspace/statistics'].includes(item.to)) &&
                // Log ôn tập chỉ dành cho quản trị viên
                (item.to !== '/workspace/quiz-sessions' || session?.user.role === 'admin'),
            )
            .map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) =>
                  isActive ||
                  (item.to === '/workspace' &&
                    /^\/workspace\/(rooms|student)\//.test(location.pathname))
                    ? 'active'
                    : undefined
                }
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
        {session?.user.role === 'admin' && (
          <>
            <div className="qx-nav-label">QUẢN TRỊ HỆ THỐNG</div>
            <nav>
              <NavLink to="/admin" onClick={() => setMobileMenu(false)}>
                <Icon name="shield" />
                Cổng quản trị
              </NavLink>
            </nav>
          </>
        )}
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
          {!pageSearch && (
            <div className="qx-top-search">
              <Icon name="search" size={17} />
              <input
                aria-label={
                  location.pathname === '/workspace/resources'
                    ? 'Tìm kiếm phòng và câu hỏi'
                    : 'Tìm kiếm phòng'
                }
                placeholder={
                  location.pathname === '/workspace/resources'
                    ? 'Tìm phòng hoặc nội dung câu hỏi…'
                    : 'Tìm kiếm tên phòng hoặc mã phòng…'
                }
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value)
                  if (!['/workspace', '/workspace/resources'].includes(location.pathname))
                    navigate('/workspace')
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
          )}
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
          {error && !standalone && (
            <div className="qx-alert error" role="alert">
              {error}
              <button
                className="qx-btn"
                onClick={() => {
                  setLoading(true)
                  void refresh().catch(() => {})
                }}
              >
                Thử lại
              </button>
            </div>
          )}
          {!pageSearch && (error || connection === 'reconnecting' || connection === 'closed') && (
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
          )}
          {loading && !standalone ? (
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
                    canManage && setEditor({ room, step, mode }),
                  notify,
                  refresh,
                  loading,
                  search,
                  student,
                  realtimeVersion,
                  presence,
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
          initialDesign={{
            ...(designs[editor.room.id] || blankDesign()),
            mode: editor.room.id.startsWith('new-')
              ? editor.mode || 'practice'
              : roomMode(editor.room),
          }}
          onClose={() => setEditor(null)}
          onSave={async (room, design) => {
            const success = await saveRoom(room, design)
            if (success) void message.success('Đã lưu phòng.')
            return success
          }}
        />
      )}
    </div>
  )
}
