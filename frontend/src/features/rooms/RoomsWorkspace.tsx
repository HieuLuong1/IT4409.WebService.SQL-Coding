import { DropdownSelect } from '@/components/queryx/DropdownSelect'
import '@/features/review/review.css'
import '@/styles/catalog.css'
import '@/styles/workspace-catalog.css'
import { useSession } from '@/features/auth/session'
import { useCallback, useEffect, useRef, useState } from 'react'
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
  const canManage = useSession()?.user.role !== 'student'
  const { rooms, designs, editRoom, removeRoom, search, refresh, notify } = useWorkspace()
  const [params, setParams] = useSearchParams()
  const requestedType = params.get('type')
  const activeMode =
    requestedType === 'exam' || requestedType === 'practice' ? requestedType : undefined
  const [filter, setFilter] = useState('all')
  const [localSearch, setLocalSearch] = useState('')
  const [visibility, setVisibility] = useState('all')
  const [databaseCount, setDatabaseCount] = useState<number | null>(null)
  const [databaseError, setDatabaseError] = useState('')
  const databaseRequest = useRef({ latest: 0 })
  const refreshDatabaseCount = useCallback(() => {
    const state = databaseRequest.current
    const request = ++state.latest
    return workspaceApi.databases().then(
      (databases) => {
        if (request !== state.latest) return
        setDatabaseCount(databases.length)
        setDatabaseError('')
      },
      (e) => {
        if (request !== state.latest) return
        setDatabaseCount(null)
        setDatabaseError(apiError(e))
      },
    )
  }, [])
  useEffect(() => {
    const state = databaseRequest.current
    void refreshDatabaseCount()
    return () => {
      state.latest++
    }
  }, [refreshDatabaseCount])
  const categoryRooms = rooms.filter((r) => !activeMode || roomMode(r) === activeMode)
  const filtered = categoryRooms.filter(
    (r) =>
      (filter === 'all' || r.status === filter) &&
      (visibility === 'all' || r.visibility === visibility) &&
      `${r.name} ${r.code} ${designs[r.id]?.topic || ''}`
        .toLowerCase()
        .includes((search || localSearch).toLowerCase()),
  )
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
                void refreshDatabaseCount()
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
          { label: 'TỔNG SỐ PHÒNG', value: categoryRooms.length, icon: 'room' },
          {
            label: 'PHÒNG ĐANG MỞ',
            value: categoryRooms.filter((r) => r.status === 'open').length,
            icon: 'play',
          },
          {
            label: 'SỐ LƯỢNG DB',
            value: databaseCount ?? '—',
            icon: 'database',
            hint: databaseError || 'Tổng số database trong mục DB & Câu hỏi',
          },
          {
            label: 'BÀI NỘP ĐÃ LƯU',
            value: categoryRooms.reduce(
              (n, r) => n + (r.submissionCount ?? r.submissions.length),
              0,
            ),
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
                <span>{rooms.filter((r) => value === 'all' || roomMode(r) === value).length}</span>
              </button>
            ))}
          </div>
        </div>
        <div className="qx-filters rooms-filter">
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
        </div>
        <div className="rm-list workspace-room-list" aria-label="Danh sách phòng">
          {filtered.map((room) => (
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
                      onClick={() => editRoom(room)}
                    >
                      <Icon name="edit" size={16} />
                      Chỉnh sửa
                    </button>
                  )}
                  <Link
                    className="rm-btn primary sm"
                    to={`/workspace/${canManage ? 'rooms' : 'student'}/${room.id}`}
                    onClick={(event) => checkRoomLink(event, room)}
                  >
                    {canManage
                      ? 'Quản lý phòng'
                      : room.status === 'closed'
                        ? 'Phòng đã đóng'
                        : room.joined
                          ? 'Mở bài làm'
                          : 'Vào phòng'}
                    <Icon
                      name={!canManage && room.status === 'closed' ? 'lock' : 'arrow'}
                      size={16}
                    />
                  </Link>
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
        {!filtered.length && (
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
