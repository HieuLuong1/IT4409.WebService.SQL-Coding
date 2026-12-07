import { App as AntApp } from 'antd'
import { RoomClosed } from './components/RoomClosed'
import { useState } from 'react'
import { QuestionEditor } from '@/features/content/ResourceEditors'
import type { Question } from './model'
import { StatisticsPage } from '@/features/statistics/StatisticsPage'
import { RoomConsole } from '@/features/teaching/RoomConsole'
import '@/features/teaching/teaching.css'
import { Link, useParams, useSearchParams } from 'react-router'
import { Icon } from '@/components/queryx/Icon'
import { useWorkspace } from '@/hooks/useWorkspace'
import { ExpectedResult } from '@/features/databases/ExpectedResult'
import { useSession } from '@/features/auth/session'
import { modeLabels } from './design'
import { blankQuestion, dateLabel, roomMode, workspaceApi, apiError } from './model'
import { RoomBadge } from './components/RoomBadge'
import { RoomMissing } from './components/RoomMissing'
import { SubmissionList } from './components/SubmissionList'
import { RoomAttempts } from './components/RoomAttempts'
export function RoomDetail() {
  const { modal, message } = AntApp.useApp()
  const [editingQuestion, setEditingQuestion] = useState<Question | null>(null)
  const { id } = useParams()
  const [params] = useSearchParams()
  const requestedView =
    params.get('view') === 'statistics' ? 'results' : params.get('view') || 'overview'
  const view = ['monitor', 'results', 'answers'].includes(requestedView)
    ? requestedView
    : 'overview'
  const canManage = useSession()?.user.role !== 'student'
  const { rooms, designs, editRoom, saveRoom, removeRoom, notify, refresh } = useWorkspace()
  const room = rooms.find((r) => r.id === id)
  if (!room) return <RoomMissing />
  if (!canManage && room.status === 'closed') return <RoomClosed />
  const design = designs[room.id]
  const isExam = roomMode(room) === 'exam'
  const schedule = !isExam
    ? 'Luyện tập'
    : room.startsAt || room.endsAt
      ? `${room.startsAt ? dateLabel(room.startsAt) : 'Chưa đặt bắt đầu'} → ${room.endsAt ? dateLabel(room.endsAt) : 'Chưa đặt kết thúc'}`
      : 'Chưa đặt lịch'
  function toggleRoom() {
    if (!room) return
    if (room.status !== 'open') {
      const now = Date.now()
      const notStarted = Boolean(room.startsAt && now < new Date(room.startsAt).getTime())
      const ended = Boolean(room.endsAt && now >= new Date(room.endsAt).getTime())
      if (notStarted || ended) {
        notify(
          ended
            ? 'Phòng đã hết thời gian theo lịch. Hãy cập nhật lịch trước khi mở lại; mở phòng không gia hạn thời gian làm bài.'
            : 'Chưa đến giờ bắt đầu phòng. Hãy cập nhật lịch nếu muốn mở phòng ngay.',
        )
        editRoom(room)
        return
      }
    }
    void saveRoom({ ...room, status: room.status === 'open' ? 'paused' : 'open' })
  }
  return (
    <div className="qx-room-detail-page">
      <Link className="qx-back" to="/workspace">
        <Icon name="back" size={15} />
        Danh sách phòng
      </Link>
      <header className="room-info-header">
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
          <div className="room-header-actions">
            <RoomBadge room={room} />
            {canManage ? (
              <>
                <button className="qx-btn" onClick={toggleRoom}>
                  {room.status === 'open' ? 'Tạm dừng phòng' : 'Mở phòng'}
                </button>
                <button className="qx-btn" onClick={() => editRoom(room)}>
                  <Icon name="edit" size={16} />
                  Chỉnh sửa phòng
                </button>
              </>
            ) : (
              <Link className="qx-btn primary" to={`/workspace/student/${room.id}`}>
                <Icon name="play" size={16} /> Làm bài
              </Link>
            )}
          </div>
        </div>
        <section className="room-info-summary" aria-label="Thông tin phòng">
          <h2>Thông tin phòng</h2>
          <dl className="room-info-grid">
            <div>
              <dt>Loại phòng</dt>
              <dd>{modeLabels[roomMode(room)]}</dd>
            </div>
            <div>
              <dt>Chủ đề</dt>
              <dd>{design?.topic || 'Chưa khai báo'}</dd>
            </div>
            <div>
              <dt>Thời lượng</dt>
              <dd>
                {isExam ? (room.duration ? `${room.duration} phút` : 'Chưa đặt') : 'Không giới hạn'}
              </dd>
            </div>
            <div>
              <dt>Ngày tạo</dt>
              <dd>{dateLabel(room.createdAt)}</dd>
            </div>
            {isExam && (
              <div className="room-info-schedule">
                <dt>
                  <Icon name="clock" size={16} /> Lịch phòng
                </dt>
                <dd>
                  {isExam && (room.startsAt || room.endsAt) ? (
                    <div className="room-schedule-range">
                      <div>
                        <span>Bắt đầu</span>
                        <strong>{room.startsAt ? dateLabel(room.startsAt) : 'Chưa đặt'}</strong>
                      </div>
                      <span className="room-schedule-arrow" aria-hidden="true">
                        →
                      </span>
                      <div>
                        <span>Kết thúc</span>
                        <strong>{room.endsAt ? dateLabel(room.endsAt) : 'Chưa đặt'}</strong>
                      </div>
                    </div>
                  ) : (
                    schedule
                  )}
                </dd>
              </div>
            )}
          </dl>
        </section>
        {canManage && (
          <nav className="teacher-room-tabs" aria-label="Quản lý phòng thi">
            {[
              ['overview', 'Database'],
              ['monitor', 'Theo dõi sinh viên'],
              ['results', 'Kết quả & Thống kê'],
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
      </header>
      {canManage && room.examDefinitionNeedsReview && (
        <div className="qx-alert info">
          Phòng thi cũ chưa lưu bộ đề. Cần đối chiếu trước khi xác nhận; hệ thống không thể tự khôi
          phục đề trước đây.
          <button
            className="qx-btn"
            onClick={() =>
              modal.confirm({
                title: 'Xác nhận bộ đề hiện tại?',
                content:
                  'Danh sách câu hỏi và thang điểm hiện tại sẽ được cố định cho phòng. Chỉ xác nhận khi đã đối chiếu đúng bộ đề đã dùng; thao tác này không khôi phục các thay đổi trước đây.',
                okText: 'Xác nhận bộ đề',
                cancelText: 'Hủy',
                onOk: async () => {
                  try {
                    await workspaceApi.confirmExamDefinition(room.id)
                    await refresh()
                  } catch (e) {
                    void message.error(apiError(e))
                    throw e
                  }
                },
              })
            }
          >
            Xác nhận bộ đề
          </button>
        </div>
      )}
      {canManage && view === 'results' ? (
        <StatisticsPage embedded />
      ) : canManage && view !== 'overview' ? (
        <RoomConsole
          key={`${view}-${params.get('attempt') || ''}`}
          room={room}
          view={view === 'monitor' ? 'monitor' : 'answers'}
        />
      ) : (
        <>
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
                {canManage &&
                  room.databases[0] &&
                  !room.examDefinitionFrozen &&
                  !room.examDefinitionNeedsReview && (
                    <button
                      className="qx-btn primary"
                      onClick={() =>
                        setEditingQuestion({
                          ...blankQuestion(Math.max(0, ...room.questions.map((q) => q.order)) + 1),
                          databaseId: room.databases[0].id,
                        })
                      }
                    >
                      <Icon name="plus" size={16} /> Thêm câu hỏi
                    </button>
                  )}
              </div>
              {room.examDefinitionFrozen && (
                <p className="qx-muted">
                  Bộ đề đã cố định cho phòng thi. Câu hỏi mới trong ngân hàng chỉ áp dụng cho phòng
                  thi khác.
                </p>
              )}
              <div className="qx-detail-questions">
                {[...room.questions]
                  .sort((a, b) => a.order - b.order)
                  .map((q) => (
                    <div key={q.id}>
                      <div className="qx-section-line">
                        <span className="qx-code-pill">CÂU {q.order}</span>
                        <span className="qx-difficulty">
                          {q.points} điểm · {q.unlock ? 'Đã mở' : 'Đang khóa'}
                        </span>
                      </div>
                      <p>{q.content}</p>
                      {canManage && (
                        <button
                          className="qx-btn"
                          onClick={() =>
                            setEditingQuestion({ ...q, databaseId: room.databases[0]?.id })
                          }
                        >
                          Chỉnh sửa câu hỏi
                        </button>
                      )}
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
          {!canManage && (
            <>
              <RoomAttempts room={room} />
              <section className="qx-panel qx-submissions">
                <div className="qx-panel-heading">
                  <h2>
                    <Icon name="exam" />
                    Bài nộp đã lưu <small>{room.submissions.length}</small>
                  </h2>
                  <span className="qx-muted">Lịch sử bài làm trong phòng</span>
                </div>
                <SubmissionList room={room} />
              </section>
            </>
          )}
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
      {canManage && editingQuestion && (
        <QuestionEditor
          initial={editingQuestion}
          databases={room.databases}
          databaseLocked
          questions={room.questions}
          onClose={() => setEditingQuestion(null)}
          onSaved={() => {
            void refresh().catch(() => notify('Chưa tải lại được dữ liệu phòng.'))
          }}
        />
      )}
    </div>
  )
}
