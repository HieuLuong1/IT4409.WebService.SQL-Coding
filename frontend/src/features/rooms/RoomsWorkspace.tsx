import { DropdownSelect } from '@/components/queryx/DropdownSelect'
import '@/features/review/review.css'
import '@/features/content/catalog.css'
import { useSession } from '@/features/auth/session'
import { useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { Icon } from '@/components/queryx/Icon'
import { useWorkspace } from '@/hooks/useWorkspace'
import { modeLabels } from './design'
import { dateLabel, roomMode } from './model'
import { RoomBadge } from './components/RoomBadge'

export function RoomsWorkspace() {
  const canManage = useSession()?.user.role !== 'student'
  const { rooms, designs, editRoom, removeRoom, saveRoom, search, refresh, notify } = useWorkspace()
  const [params, setParams] = useSearchParams()
  const requestedType = params.get('type')
  const activeMode =
    requestedType === 'exam' || requestedType === 'practice' ? requestedType : undefined
  const [filter, setFilter] = useState('all')
  const [localSearch, setLocalSearch] = useState('')
  const [visibility, setVisibility] = useState('all')
  const categoryRooms = rooms.filter((r) => !activeMode || roomMode(r) === activeMode)
  const filtered = categoryRooms.filter(
    (r) =>
      (filter === 'all' || r.status === filter) &&
      (visibility === 'all' || r.visibility === visibility) &&
      `${r.name} ${r.code} ${designs[r.id]?.topic || ''}`
        .toLowerCase()
        .includes((search || localSearch).toLowerCase()),
  )
  return (
    <div className="qz-page catalog-page rooms-page">
      <div className="qc-head qc-head-top">
        <div className="qc-title">
          <h1>Phòng học</h1>
        </div>
        <div className="qx-section-line">
          <button className="qx-btn" onClick={() => void refresh().catch(() => {})}>
            Làm mới
          </button>
          {canManage && (
            <button className="qx-btn primary" onClick={() => editRoom(undefined, 0, activeMode)}>
              <Icon name="plus" />
              Tạo phòng mới
            </button>
          )}
        </div>
      </div>
      <div className="qx-stats">
        {[
          { label: 'TỔNG SỐ PHÒNG', value: categoryRooms.length, icon: 'room' },
          {
            label: 'PHÒNG ĐANG MỞ',
            value: categoryRooms.filter((r) => r.status === 'open').length,
            icon: 'play',
          },
          {
            label: 'CÂU HỎI SQL',
            value: categoryRooms.reduce((n, r) => n + r.questions.length, 0),
            icon: 'book',
          },
          {
            label: 'BÀI NỘP ĐÃ LƯU',
            value: categoryRooms.reduce((n, r) => n + r.submissions.length, 0),
            icon: 'exam',
          },
        ].map((s) => (
          <div className="qx-stat" key={s.label}>
            <div>
              <span>{s.label}</span>
              <strong>{String(s.value).padStart(2, '0')}</strong>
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
              Phòng học của bạn <small>{categoryRooms.length}</small>
            </h2>
          </div>
          <div className="qx-segmented qx-room-types" aria-label="Lọc loại phòng">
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
                className={(activeMode || 'all') === value ? 'active' : ''}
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
        <div className="qx-room-grid">
          {filtered.map((room) => (
            <article key={room.id} className={`qx-room-card ${room.status}`}>
              <div className="qx-card-top">
                <RoomBadge room={room} />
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
              </div>
              <div className="qx-theme-symbol theme-3">
                <Icon name="database" size={28} />
              </div>
              <div className="qx-card-tags">
                <span>{room.visibility === 'private' ? 'Riêng tư' : 'Công khai'}</span>
                <span className="qx-local-tag">{modeLabels[roomMode(room)]}</span>
                <span>{room.duration ? `${room.duration} phút` : 'Không giới hạn thời lượng'}</span>
              </div>
              <Link className="qx-card-title" to={`/workspace/rooms/${room.id}`}>
                {room.name}
              </Link>
              <p className="qx-card-description">{room.description || 'Chưa có mô tả.'}</p>
              <div className="qx-card-metrics">
                <div>
                  <small>CÂU HỎI</small>
                  <strong>{room.questions.length}</strong>
                </div>
                <div>
                  <small>DATABASE</small>
                  <strong>{room.databases.length}</strong>
                </div>
                <div>
                  <small>BÀI NỘP</small>
                  <strong>{room.submissions.length}</strong>
                </div>
              </div>
              <div className="qx-card-db">
                <Icon name="users" size={14} />
                {room.memberCount} thành viên
              </div>
              <div className="qx-card-date">Tạo lúc {dateLabel(room.createdAt)}</div>
              <div className="qx-card-actions">
                <Link className="qx-btn" to={`/workspace/rooms/${room.id}`}>
                  {canManage ? 'Quản lý phòng' : 'Xem phòng'}
                  <Icon name="arrow" size={14} />
                </Link>
                {canManage && (
                  <button
                    className="qx-icon-btn"
                    title="Chỉnh sửa phòng"
                    onClick={() => editRoom(room)}
                  >
                    <Icon name="edit" size={16} />
                  </button>
                )}
                {canManage && (
                  <button
                    className="qx-icon-btn"
                    title="Xóa phòng"
                    onClick={() => removeRoom(room.id)}
                  >
                    <Icon name="trash" size={16} />
                  </button>
                )}
              </div>
              {canManage && (
                <button
                  className="qx-card-status-action"
                  onClick={() => {
                    void saveRoom({ ...room, status: room.status === 'open' ? 'paused' : 'open' })
                  }}
                >
                  {room.status === 'open' ? 'Tạm dừng phòng' : 'Mở lại phòng'}
                </button>
              )}
            </article>
          ))}
        </div>
        {!filtered.length && (
          <div className="qx-panel qx-empty">
            <h3>Chưa có phòng phù hợp</h3>
            <p>Tạo phòng mới hoặc thay đổi bộ lọc.</p>
          </div>
        )}
      </section>
    </div>
  )
}
