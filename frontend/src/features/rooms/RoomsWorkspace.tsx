import { Pagination } from 'antd'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { DropdownSelect } from '@/components/queryx/DropdownSelect'
import '@/features/review/review.css'
import '@/styles/catalog.css'
import '@/styles/workspace-catalog.css'
import { useSession } from '@/features/auth/session'
import { useEffect, useState } from 'react'
import type { MouseEvent } from 'react'
import { Link, useSearchParams } from 'react-router'
import { Icon } from '@/components/queryx/Icon'
import { useWorkspace } from '@/features/workspace/useWorkspace'
import { modeLabels } from '@/features/workspace/design'
import { apiError } from '@/api/errors'
import { dateLabel, roomClosedMessage, roomHasEnded, roomMode } from '@/features/workspace/helpers'
import { workspaceApi } from '@/features/workspace/api'
import type { Room } from '@/features/workspace/types'
import { RoomBadge } from './components/RoomBadge'
import { JoinRoomForm } from './components/JoinRoomForm'

export function RoomsWorkspace() {
  const session = useSession()
  const canManage = session?.user.role !== 'student'
  const { editRoom, removeRoom, search, refresh, notify } = useWorkspace()
  const [params, setParams] = useSearchParams()
  const requestedType = params.get('type')
  const activeMode =
    requestedType === 'exam' || requestedType === 'practice' ? requestedType : undefined
  const [filter, setFilter] = useState('all')
  const [localSearch, setLocalSearch] = useState('')
  const [visibility, setVisibility] = useState('all')
  const [pagination, setPagination] = useState({ key: '', page: 1 })
  const [debouncedSearch, setDebouncedSearch] = useState(search || localSearch)
  useEffect(() => {
    const timer = setTimeout(() => setDebouncedSearch((search || localSearch).slice(0, 200)), 250)
    return () => clearTimeout(timer)
  }, [search, localSearch])
  const pageSize = 6
  const filterKey = JSON.stringify([activeMode, filter, visibility, debouncedSearch])
  const page = pagination.key === filterKey ? pagination.page : 1
  const catalog = useQuery({
    queryKey: ['workspace-room-page', session?.user.id, filterKey, page],
    queryFn: ({ signal }) => workspaceApi.roomPage({
      page, search: debouncedSearch, mode: activeMode,
      status: filter === 'all' ? undefined : filter,
      visibility: visibility === 'all' ? undefined : visibility,
    }, signal),
    placeholderData: keepPreviousData,
    retry: false,
    refetchOnWindowFocus: false,
  })
  const [, updateClock] = useState(0)
  useEffect(() => {
    const now = Date.now()
    const deadlines = (catalog.data?.items ?? [])
      .filter((room) => room.status !== 'closed' && room.endsAt)
      .map((room) => Date.parse(room.endsAt!))
      .filter((deadline) => Number.isFinite(deadline) && deadline > now)
    if (!deadlines.length) return
    const timer = setTimeout(() => {
      updateClock((version) => version + 1)
      void catalog.refetch()
    }, Math.min(Math.min(...deadlines) - now + 20, 2_147_483_647))
    return () => clearTimeout(timer)
  }, [catalog.data?.items, catalog.refetch])
  const visibleRooms = (catalog.data?.items ?? []).map((room) =>
    room.status !== 'closed' && roomHasEnded(room, Date.now())
      ? { ...room, status: 'closed' }
      : room,
  )
  const total = catalog.data?.total ?? 0
  const stats = catalog.data?.stats
  const counts = catalog.data?.counts
  const [editingRoomId, setEditingRoomId] = useState<string | null>(null)
  async function editListedRoom(room: Room) {
    if (editingRoomId) return
    setEditingRoomId(room.id)
    try {
      // Thẻ phòng không tải đề; lấy chi tiết trước khi mở form chỉnh sửa.
      editRoom(await workspaceApi.room(room.id, false, false))
    } catch (error) {
      notify(apiError(error))
    } finally {
      setEditingRoomId(null)
    }
  }
  function checkRoomLink(event: MouseEvent<HTMLAnchorElement>, room: Room) {
    if (!canManage && (room.status === 'closed' || roomHasEnded(room, Date.now()))) {
      event.preventDefault()
      notify(roomClosedMessage)
    }
  }
  return (
    <div className="qz-page catalog-page rooms-page workspace-catalog">
      <div className="qc-head workspace-heading">
        <div className="qc-head-top">
          <div className="qc-title">
            <h1>Phòng học</h1>
          </div>
          <div className="qc-head-actions">
            <button
              className="rm-btn soft"
              onClick={() => {
                void refresh().catch(() => {})
              }}
            >
              Làm mới
            </button>
            {canManage && (
              <button className="rm-btn primary" onClick={() => editRoom(undefined, 0, activeMode)}>
                <Icon name="plus" />
                Tạo phòng mới
              </button>
            )}
          </div>
        </div>
      </div>
      {!canManage && <JoinRoomForm />}
      <div className="qx-stats">
        {[
          { label: 'TỔNG SỐ PHÒNG', value: stats?.total ?? '—', icon: 'room' },
          {
            label: 'PHÒNG ĐANG MỞ',
            value: stats?.open ?? '—',
            icon: 'play',
          },
          {
            label: 'SỐ LƯỢNG DB',
            value: stats?.databases ?? '—',
            icon: 'database',
            hint: 'Tổng số database trong mục DB & Câu hỏi',
          },
          {
            label: 'BÀI NỘP ĐÃ LƯU',
            value: stats?.submissions ?? '—',
            icon: 'exam',
          },
        ].map((s) => (
          <div className="qx-stat" key={s.label} title={s.hint}>
            <div>
              <span>{s.label}</span>
              <strong>{s.value}</strong>
            </div>
            <span className="qx-stat-icon">
              <Icon name={s.icon} size={23} />
            </span>
          </div>
        ))}
      </div>
      <section>
        <div className="qx-section-heading">
          <div>
            <h2>
              <span className="qx-heading-line" />
              Phòng học của bạn
            </h2>
          </div>
          <div className="rm-tabs qx-room-types" aria-label="Lọc loại phòng">
            {(
              [
                ['all', 'Tất cả'],
                ['practice', 'Luyện tập'],
                ['exam', 'Phòng thi'],
              ] as const
            ).map(([value, label]) => (
              <button
                key={value}
                aria-pressed={(activeMode || 'all') === value}
                className={`rm-tab ${(activeMode || 'all') === value ? 'active' : ''}`}
                onClick={() =>
                  setParams((previous) => {
                    const next = new URLSearchParams(previous)
                    if (value === 'all') next.delete('type')
                    else next.set('type', value)
                    return next
                  })
                }
              >
                {label}
                <span>{counts?.[value] ?? '—'}</span>
              </button>
            ))}
          </div>
        </div>
        <div className="qx-filters rooms-filter">
          <div className="workspace-room-search-row">
          <div className="qx-search-field">
            <Icon name="search" size={17} />
            <input
              aria-label="Lọc danh sách phòng"
              value={localSearch}
              onChange={(e) => setLocalSearch(e.target.value)}
              placeholder="Tìm tên hoặc mã phòng…"
            />
          </div>
          <DropdownSelect
            aria-label="Lọc quyền truy cập"
            value={visibility}
            onChange={(value) => setVisibility(value)}
          >
            <option value="all">Tất cả quyền truy cập</option>
            <option value="public">Công khai</option>
            <option value="private">Riêng tư</option>
          </DropdownSelect>
          <DropdownSelect
            aria-label="Lọc trạng thái"
            value={filter}
            onChange={(value) => setFilter(value)}
          >
            <option value="all">Tất cả trạng thái</option>
            <option value="open">Đang mở</option>
            <option value="paused">Tạm dừng</option>
            <option value="closed">Đã đóng</option>
          </DropdownSelect>
        {total > 0 && (
          <nav className="workspace-room-pagination" aria-label="Phân trang phòng học">
            <Pagination
              size="small"
              showLessItems
              current={catalog.data?.page ?? page}
              pageSize={pageSize}
              total={total}
              showSizeChanger={false}
              showTotal={(total, range) => `${range[0]}–${range[1]}/${total} phòng`}
              onChange={(nextPage) => setPagination({ key: filterKey, page: nextPage })}
            />
          </nav>
        )}
          </div>
        </div>
        {catalog.isFetching && (
          <p className="qx-muted" role="status">Đang tải phòng…</p>
        )}
        {catalog.isError && (
          <div className="qx-alert error" role="alert">
            {apiError(catalog.error)}
            <button className="qx-btn" onClick={() => void catalog.refetch()}>Thử lại</button>
          </div>
        )}
        <div className="rm-list workspace-room-list" aria-label="Danh sách phòng" aria-busy={catalog.isFetching}>
          {visibleRooms.map((room) => (
            <article key={room.id} className={`rm-chapter workspace-room-row ${room.status}`}>
              <div className="rm-chapter-head">
                <div className="rm-chapter-main">
                  <span className="rm-num">
                    <Icon name="room" size={21} />
                  </span>
                  <div className="rm-chapter-text">
                    <div className="rm-tags">
                      <RoomBadge room={room} />
                      <span className="rm-badge soft">{modeLabels[roomMode(room)]}</span>
                      <span className="rm-mono">
                        {room.visibility === 'private' ? 'Riêng tư' : 'Công khai'}
                      </span>
                      {room.code && (
                        <button
                          className="qx-code-pill"
                          title="Sao chép mã phòng"
                          onClick={() => {
                            void navigator.clipboard
                              .writeText(room.code)
                              .then(() => notify('Đã sao chép mã phòng.'))
                              .catch(() => notify(room.code))
                          }}
                        >
                          {room.code}
                          <Icon name="copy" size={12} />
                        </button>
                      )}
                    </div>
                    <h3>
                      <Link
                        to={`/workspace/${canManage ? 'rooms' : 'student'}/${room.id}`}
                        onClick={(event) => checkRoomLink(event, room)}
                      >
                        {room.name}
                      </Link>
                    </h3>
                    <p className="workspace-room-description">
                      {room.description || 'Chưa có mô tả.'}
                    </p>
                  </div>
                </div>
                <div className="rm-actions workspace-room-actions">
                  {canManage && (
                    <button
                      className="rm-btn soft sm"
                      title="Chỉnh sửa phòng"
                      disabled={editingRoomId === room.id}
                      onClick={() => void editListedRoom(room)}
                    >
                      <Icon name="edit" size={16} />
                      Chỉnh sửa
                    </button>
                  )}
                  {!canManage && room.status === 'closed' ? (
                    <button className="rm-btn sm room-closed" disabled>
                      Phòng đã đóng
                      <Icon name="lock" size={16} />
                    </button>
                  ) : (
                    <Link
                      className="rm-btn primary sm"
                      to={`/workspace/${canManage ? 'rooms' : 'student'}/${room.id}`}
                      onClick={(event) => checkRoomLink(event, room)}
                    >
                      {canManage ? 'Quản lý phòng' : room.joined ? 'Mở bài làm' : 'Vào phòng'}
                      <Icon name="arrow" size={16} />
                    </Link>
                  )}
                  {canManage && (
                    <button
                      className="qx-icon-btn"
                      title="Xóa phòng"
                      aria-label={`Xóa phòng ${room.name}`}
                      onClick={() => removeRoom(room.id)}
                    >
                      <Icon name="trash" size={16} />
                    </button>
                  )}
                </div>
              </div>
              <div className="rm-meta">
                <span>
                  <Icon name="book" size={14} />
                  {room.questionCount ?? room.questions.length} câu hỏi
                </span>
                <span>
                  <Icon name="exam" size={14} />
                  {room.submissionCount ?? room.submissions.length} bài nộp
                </span>
                <span>
                  <Icon name="users" size={14} />
                  {room.memberCount} sinh viên
                </span>
                <span>{room.duration ? `${room.duration} phút` : 'Không giới hạn thời lượng'}</span>
                <span className="workspace-room-created">Tạo lúc {dateLabel(room.createdAt)}</span>
              </div>
            </article>
          ))}
        </div>
        {!catalog.isFetching && !catalog.isError && !total && (
          <div className="qx-panel qx-empty">
            <h3>Chưa có phòng phù hợp</h3>
            <p>
              {canManage
                ? 'Tạo phòng mới hoặc thay đổi bộ lọc.'
                : 'Nhập mã phòng ở trên hoặc thay đổi bộ lọc.'}
            </p>
          </div>
        )}
      </section>
    </div>
  )
}
