import { useState } from 'react'
import { Link } from 'react-router'
import { Icon } from '@/components/queryx/Icon'
import { useWorkspace } from '@/hooks/useWorkspace'
import { modeLabels } from './design'
import { dateLabel } from './model'
import { RoomBadge } from './components/RoomBadge'
import { JoinRoomForm } from './components/JoinRoomForm'

export function RoomsWorkspace({ mode }: { mode?: 'practice' | 'exam' }) {
  const { rooms, designs, editRoom, removeRoom, saveRoom, search, refresh, notify, student } =
    useWorkspace()
  const [filter, setFilter] = useState('all')
  const [localSearch, setLocalSearch] = useState('')
  const [visibility, setVisibility] = useState('all')
  const categoryRooms = rooms.filter((r) => student || !mode || designs[r.id]?.mode === mode)
  const filtered = categoryRooms.filter(
    (r) =>
      (filter === 'all' || r.status === filter) &&
      (visibility === 'all' || r.visibility === visibility) &&
      `${r.name} ${r.code} ${designs[r.id]?.topic || ''}`
        .toLowerCase()
        .includes((search || localSearch).toLowerCase()),
  )
  return (
    <>
      <div className="qx-page-heading">
        <div>
          <div className="qx-breadcrumb">
            <b>IT3290</b>
            <span>/</span>Không gian thực hành SQL
          </div>
          <h1>
            {mode === 'exam'
              ? 'Phòng thi'
              : mode === 'practice'
                ? 'Phòng luyện tập'
                : student
                  ? 'Phòng học & Phòng thi'
                  : 'Quản lý phòng học'}
          </h1>
          <p>
            {student
              ? 'Tham gia bằng mã phòng và theo dõi các bài làm của bạn.'
              : 'Quản lý phòng, câu hỏi và kết quả sinh viên.'}
          </p>
        </div>
        <div className="qx-section-line">
          <button className="qx-btn" onClick={() => void refresh().catch(() => {})}>
            Làm mới
          </button>
          {!student && (
            <button className="qx-btn primary" onClick={() => editRoom(undefined, 0, mode)}>
              <Icon name="plus" />
              Tạo phòng mới
            </button>
          )}
        </div>
      </div>
      {student && <JoinRoomForm />}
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
            value: categoryRooms.reduce((n, r) => n + (r.questionCount ?? r.questions.length), 0),
            icon: 'book',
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
          <div className="qx-stat" key={s.label}>
            <div>
              <span>{s.label}</span>
              <strong>{String(s.value).padStart(2, '0')}</strong>
              <small>Dữ liệu PostgreSQL</small>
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
            <p>
              {student
                ? 'Phòng công khai và các phòng bạn đã tham gia.'
                : 'Phân loại theo bản thiết kế trên máy này. Xem Tất cả phòng để tìm phòng chưa phân loại.'}
            </p>
          </div>
          <div className="qx-segmented">
            {[
              ['all', 'Tất cả'],
              ['open', 'Đang mở'],
              ['closed', 'Đã đóng'],
            ].map(([value, label]) => (
              <button
                key={value}
                className={filter === value ? 'active' : ''}
                onClick={() => setFilter(value)}
              >
                {label}
              </button>
            ))}
          </div>
        </div>
        <div className="qx-filters">
          <div className="qx-search-field">
            <Icon name="search" size={17} />
            <input
              aria-label="Lọc danh sách phòng"
              value={localSearch}
              onChange={(e) => setLocalSearch(e.target.value)}
              placeholder="Tìm tên hoặc mã phòng…"
            />
          </div>
          <select
            aria-label="Lọc quyền truy cập"
            value={visibility}
            onChange={(e) => setVisibility(e.target.value)}
          >
            <option value="all">Tất cả quyền truy cập</option>
            <option value="public">Công khai</option>
            <option value="private">Riêng tư</option>
          </select>
          <select
            aria-label="Lọc trạng thái"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
          >
            <option value="all">Tất cả trạng thái</option>
            <option value="open">Đang mở</option>
            <option value="paused">Tạm dừng</option>
            <option value="closed">Đã đóng</option>
          </select>
        </div>
        <div className="qx-room-grid">
          {filtered.map((room) => (
            <article key={room.id} className={`qx-room-card ${room.status}`}>
              <div className="qx-card-top">
                <RoomBadge room={room} />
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
              <div className="qx-theme-symbol theme-3">
                <Icon name="database" size={28} />
              </div>
              <div className="qx-card-tags">
                <span>{room.visibility === 'private' ? 'Riêng tư' : 'Công khai'}</span>
                {!student && (
                  <span className="qx-local-tag">
                    {modeLabels[designs[room.id]?.mode || 'unclassified']}
                    {designs[room.id]?.mode && designs[room.id]?.mode !== 'unclassified'
                      ? ' · bản thiết kế'
                      : ''}
                  </span>
                )}
                {designs[room.id]?.topic && <span>{designs[room.id].topic}</span>}
                <span>{room.duration ? `${room.duration} phút` : 'Không giới hạn thời lượng'}</span>
              </div>
              <Link
                className="qx-card-title"
                to={`/workspace/${student ? 'student' : 'rooms'}/${room.id}`}
              >
                {room.name}
              </Link>
              <p className="qx-card-description">{room.description || 'Chưa có mô tả.'}</p>
              <div className="qx-card-metrics">
                <div>
                  <small>CÂU HỎI</small>
                  <strong>{room.questionCount ?? room.questions.length}</strong>
                </div>
                <div>
                  <small>DATABASE</small>
                  <strong>{room.databases.length}</strong>
                </div>
                <div>
                  <small>BÀI NỘP</small>
                  <strong>{room.submissionCount ?? room.submissions.length}</strong>
                </div>
              </div>
              <div className="qx-card-db">
                <Icon name="users" size={14} />
                {room.memberCount} thành viên
              </div>
              <div className="qx-card-date">Tạo lúc {dateLabel(room.createdAt)}</div>
              <div className="qx-card-actions">
                <Link
                  className="qx-btn"
                  to={`/workspace/${student ? 'student' : 'rooms'}/${room.id}`}
                >
                  {student ? (room.joined ? 'Tiếp tục bài làm' : 'Vào phòng') : 'Quản lý phòng'}
                  <Icon name="arrow" size={14} />
                </Link>
                {!student && (
                  <>
                    <button
                      className="qx-icon-btn"
                      title="Chỉnh sửa phòng"
                      onClick={() => editRoom(room)}
                    >
                      <Icon name="edit" size={16} />
                    </button>
                    <button
                      className="qx-icon-btn"
                      title="Xóa phòng"
                      onClick={() => removeRoom(room.id)}
                    >
                      <Icon name="trash" size={16} />
                    </button>
                  </>
                )}
              </div>
              {!student && (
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
            <p>
              {student
                ? 'Nhập mã phòng ở trên hoặc thay đổi bộ lọc.'
                : 'Tạo phòng mới hoặc thay đổi bộ lọc.'}
            </p>
          </div>
        )}
      </section>
      {!student && (
        <div className="qx-bottom-callout">
          <span className="qx-square soft">
            <Icon name="database" />
          </span>
          <div>
            <h3>Database và câu hỏi theo từng phòng</h3>
            <p>Khai báo schema, nội dung bài toán và SQL tham chiếu của giảng viên.</p>
          </div>
          <Link className="qx-btn" to="/workspace/databases">
            Quản lý database →
          </Link>
        </div>
      )}
    </>
  )
}
