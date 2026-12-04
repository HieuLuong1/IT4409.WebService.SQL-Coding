import { RoomConsole } from '@/features/teaching/RoomConsole'
import '@/features/teaching/teaching.css'
import { Link, useParams, useSearchParams } from 'react-router'
import { Icon } from '@/components/queryx/Icon'
import { useWorkspace } from '@/hooks/useWorkspace'
import { ExpectedResult } from '@/features/databases/ExpectedResult'
import { useSession } from '@/features/auth/session'
import { downloadDesign, modeLabels } from './design'
import { dateLabel, roomMode } from './model'
import { RoomBadge } from './components/RoomBadge'
import { RoomMissing } from './components/RoomMissing'
import { SubmissionList } from './components/SubmissionList'
import { RoomAttempts } from './components/RoomAttempts'
export function RoomDetail() {
  const { id } = useParams()
  const [params] = useSearchParams()
  const requestedView = params.get('view') || 'overview'
  const view = ['monitor', 'results', 'answers'].includes(requestedView)
    ? requestedView
    : 'overview'
  const canManage = useSession()?.user.role !== 'student'
  const { rooms, designs, editRoom, saveRoom, removeRoom } = useWorkspace()
  const room = rooms.find((r) => r.id === id)
  if (!room) return <RoomMissing />
  const design = designs[room.id]
  return (
    <div className="qx-room-detail-page">
      <Link className="qx-back" to="/workspace">
        <Icon name="back" size={15} />
        Danh sách phòng
      </Link>
      <div className="qx-page-heading workspace-heading">
        <div>
          <div className="qx-breadcrumb">
            <b>{room.code}</b>
            <span>/</span>
            {room.visibility === 'private' ? 'Phòng riêng tư' : 'Phòng công khai'}
          </div>
          <h1>{room.name}</h1>
          <p>{room.description || 'Chưa có mô tả.'}</p>
        </div>
        {canManage && (
          <button className="qx-btn" onClick={() => editRoom(room)}>
            <Icon name="edit" size={16} />
            Chỉnh sửa phòng
          </button>
        )}
      </div>
      {canManage && (
        <nav className="teacher-room-tabs" aria-label="Quản lý phòng thi">
          {[
            ['overview', 'Chuẩn bị phòng'],
            ['monitor', 'Theo dõi sinh viên'],
            ['results', 'Kết quả thi'],
            ['answers', 'Bài làm & đáp án'],
          ].map(([key, label]) => (
            <Link
              key={key}
              className={view === key ? 'active' : ''}
              aria-current={view === key ? 'page' : undefined}
              to={`/workspace/rooms/${room.id}${key === 'overview' ? '' : `?view=${key}`}`}
            >
              {label}
            </Link>
          ))}
        </nav>
      )}
      {canManage && view !== 'overview' ? (
        <RoomConsole key={`${view}-${params.get('attempt') || ''}`} room={room} view={view} />
      ) : (
        <>
          {canManage && (
            <section className="qx-panel">
              <div className="qx-panel-heading">
                <h2>Kiểm tra trước buổi thi</h2>
              </div>
              <div className="teacher-checklist">
                {[
                  [
                    room.databases.length > 0,
                    'Database mẫu',
                    room.databases[0]?.databaseName || 'Chưa chọn DB',
                  ],
                  [room.questions.length > 0, 'Bộ câu hỏi', `${room.questions.length} câu hỏi`],
                  [
                    room.questions.length > 0 && room.questions.every((q) => q.referenceSql.trim()),
                    'SQL đáp án',
                    'SQL tham chiếu',
                  ],
                  [
                    roomMode(room) !== 'exam' ||
                      Boolean(
                        room.startsAt &&
                        room.endsAt &&
                        new Date(room.endsAt) > new Date(room.startsAt),
                      ),
                    'Lịch phòng',
                    roomMode(room) === 'exam' ? 'Bắt đầu / kết thúc' : 'Phòng luyện tập',
                  ],
                ].map(([ready, label, hint]) => (
                  <div key={String(label)}>
                    <strong>
                      {ready ? '✓' : '○'} {label}
                    </strong>
                    <span>{hint}</span>
                  </div>
                ))}
              </div>
            </section>
          )}
          <section className="qx-panel qx-room-design-summary">
            <div className="qx-panel-heading">
              <h2>Thông tin phòng</h2>
              <button
                className="qx-btn"
                onClick={() => downloadDesign(room.code, { room, design: design || null })}
              >
                Xuất bản thiết kế
              </button>
            </div>
            <dl className="qx-design-summary">
              <div>
                <dt>Loại phòng</dt>
                <dd>{modeLabels[roomMode(room)]}</dd>
              </div>
              <div>
                <dt>Chủ đề</dt>
                <dd>{design?.topic || 'Chưa khai báo'}</dd>
              </div>
              <div>
                <dt>Thời gian tạo trên máy chủ</dt>
                <dd>{dateLabel(room.createdAt)}</dd>
              </div>
            </dl>
          </section>
          <div className="qx-detail-toolbar">
            <RoomBadge room={room} />
            <span>
              <Icon name="clock" size={15} />
              {room.duration ? `${room.duration} phút` : 'Luyện tập không giới hạn thời lượng'}
            </span>
            {canManage && (
              <>
                <button
                  className="qx-btn"
                  onClick={() =>
                    void saveRoom({ ...room, status: room.status === 'open' ? 'paused' : 'open' })
                  }
                >
                  {room.status === 'open' ? 'Tạm dừng phòng' : 'Mở phòng'}
                </button>
              </>
            )}
            {canManage && (
              <Link className="qx-btn" to={`/workspace/rooms/${room.id}/statistics`}>
                <Icon name="chart" size={15} />
                Thống kê kết quả
              </Link>
            )}
            <Link className="qx-btn primary" to={`/workspace/student/${room.id}`}>
              <Icon name="play" size={15} />
              {canManage ? 'Xem luồng sinh viên' : 'Làm bài'}
            </Link>
          </div>
          <div className="qx-alert info">
            Lịch cấu hình: {room.startsAt ? dateLabel(room.startsAt) : 'Chưa đặt bắt đầu'} →{' '}
            {room.endsAt ? dateLabel(room.endsAt) : 'Chưa đặt kết thúc'}.
          </div>
          <div className="qx-detail-grid">
            <section className="qx-panel">
              <div className="qx-section-line">
                <h2>
                  <Icon name="database" />
                  Database đang sử dụng
                </h2>
                {canManage && (
                  <button className="qx-btn" onClick={() => editRoom(room, 1)}>
                    Chỉnh sửa
                  </button>
                )}
              </div>
              {room.databases.map((d) => (
                <div key={d.id}>
                  <div className="qx-database-name">{d.databaseName}</div>
                  <p className="qx-muted" style={{ whiteSpace: 'pre-wrap' }}>
                    {d.note || 'Chưa có ghi chú.'}
                  </p>
                  {canManage && (
                    <Link className="qx-link" to={'/workspace/resources'}>
                      Quản lý DB & câu hỏi →
                    </Link>
                  )}
                </div>
              ))}
              {!room.databases.length && (
                <div className="qx-empty compact">Chưa ghi nhận database sử dụng.</div>
              )}
            </section>
            <section className="qx-panel">
              <div className="qx-section-line">
                <h2>
                  <Icon name="book" />
                  Câu hỏi <small>{room.questions.length}</small>
                </h2>
                {canManage && (
                  <Link
                    className="qx-btn primary"
                    to={`/workspace/resources?view=questions${room.databases[0] ? `&database=${room.databases[0].id}` : ''}`}
                  >
                    Quản lý câu hỏi
                  </Link>
                )}
              </div>
              <div className="qx-detail-questions">
                {room.questions.map((q) => (
                  <div key={q.id}>
                    <div className="qx-section-line">
                      <span className="qx-code-pill">CÂU {q.order}</span>
                      <span className="qx-difficulty">
                        {q.points} điểm · {q.unlock ? 'Đã mở' : 'Đang khóa'}
                      </span>
                    </div>
                    <p>{q.content}</p>
                    {canManage && (
                      <details>
                        <summary>Đáp án và kết quả mong đợi</summary>
                        <pre className="qx-sql-block dark">
                          {q.referenceSql || '-- Chưa có SQL đáp án'}
                        </pre>
                        <ExpectedResult value={q.expectedResult} />
                      </details>
                    )}
                  </div>
                ))}
              </div>
            </section>
          </div>
          <RoomAttempts room={room} />
          <section className="qx-panel qx-submissions">
            <div className="qx-panel-heading">
              <h2>
                <Icon name="exam" />
                Bài nộp đã lưu <small>{room.submissions.length}</small>
              </h2>
              <span className="qx-muted">Lịch sử bài làm trong phòng</span>
            </div>
            <SubmissionList room={room} canReview={canManage} />
          </section>
          <div className="qx-room-management">
            <span>Phòng đã có lượt làm bài cần được đóng để giữ lại lịch sử.</span>
            {canManage && (
              <button className="qx-btn danger" onClick={() => removeRoom(room.id)}>
                <Icon name="trash" size={15} />
                Xóa phòng
              </button>
            )}
          </div>
        </>
      )}
    </div>
  )
}
