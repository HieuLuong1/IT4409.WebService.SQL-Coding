import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router'
import { Icon } from '@/components/queryx/Icon'
import { useWorkspace } from '@/hooks/useWorkspace'
import { apiError, questionTitle, statusLabels, workspaceApi } from '@/features/rooms/model'
import type { Attempt, Student } from '@/features/rooms/model'
import { modeLabels } from '@/features/rooms/design'
import { RoomMissing } from '@/features/rooms/components/RoomMissing'
import { SubmissionList } from '@/features/rooms/components/SubmissionList'

export function StudentWorkspace() {
  const { id } = useParams()
  return <StudentRoomWorkspace key={id} />
}

function StudentRoomWorkspace() {
  const { id } = useParams()
  const { rooms, designs, refresh } = useWorkspace()
  const room = rooms.find((r) => r.id === id)
  const [students, setStudents] = useState<Student[]>([])
  const [user, setUser] = useState('')
  const [database, setDatabase] = useState('')
  const [code, setCode] = useState('')
  const [attempt, setAttempt] = useState<Attempt | null>(null)
  const [selected, setSelected] = useState('')
  const [drafts, setDrafts] = useState<Record<string, string>>({})
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    workspaceApi
      .students()
      .then(setStudents)
      .catch((error) => setError(apiError(error)))
  }, [])
  if (!room) return <RoomMissing />
  const design = designs[room.id]
  const question = room.questions.find((q) => q.id === selected) || room.questions[0]
  const query = question ? drafts[question.id] || '' : ''
  async function join() {
    if (!room) return
    if (!user) return setError('Hãy chọn sinh viên.')
    setBusy(true)
    setError('')
    try {
      setAttempt(
        await workspaceApi.join(
          room.id,
          Number(user),
          database || room.databases[0]?.id || '',
          code,
        ),
      )
      await refresh().catch(() => {})
    } catch (error) {
      setError(apiError(error))
    } finally {
      setBusy(false)
    }
  }
  async function submit() {
    if (!attempt || !question) return
    if (!query.trim()) return setError('Hãy nhập câu SQL trước khi nộp bài.')
    setBusy(true)
    setError('')
    setSuccess('')
    try {
      await workspaceApi.submit(attempt, question.id, query)
      await refresh().catch(() => {})
      setSuccess('Đã lưu bài nộp vào PostgreSQL. Chưa chấm điểm.')
    } catch (error) {
      setError(apiError(error))
    } finally {
      setBusy(false)
    }
  }
  const visibleSubmissions = room.submissions.filter(
    (s) => s.userId === (attempt?.userId || user) && s.questionId === question?.id,
  )
  return (
    <>
      <Link className="qx-back" to={`/workspace/rooms/${room.id}`}>
        <Icon name="back" size={15} />
        Quản lý phòng
      </Link>
      <div className="qx-student-header">
        <div className="qx-student-room">
          <span className="qx-square red">
            <Icon name="database" size={23} />
          </span>
          <div>
            <span className="qx-eyebrow">{room.code}</span>
            <h1>{room.name}</h1>
            <span className="qx-muted">
              {room.visibility === 'private' ? 'Phòng riêng tư' : 'Phòng công khai'} ·{' '}
              {statusLabels[room.status] || room.status}
            </span>
          </div>
        </div>
        <div className="qx-progress-box">
          <span>CÂU HỎI ĐÃ MỞ</span>
          <strong>
            {room.questions.filter((q) => q.unlock).length} / {room.questions.length}
          </strong>
        </div>
      </div>
      {design && design.mode !== 'unclassified' && (
        <div className="qx-draft-notice">
          <Icon name={design.mode === 'exam' ? 'exam' : 'room'} size={18} />
          <div>
            <strong>{modeLabels[design.mode]} · Bản thiết kế trên máy này</strong>
            {design.topic && <p>Chủ đề: {design.topic}</p>}
            {design.mode === 'exam' ? (
              <p>
                Thời lượng cấu hình: {room.duration ?? 'chưa đặt'} phút. Giao diện này chưa có bộ
                đếm giờ, tự nộp hoặc đếm vi phạm trên server.
              </p>
            ) : (
              <p>
                Luyện tập theo thứ tự câu hỏi. Việc mở khóa hiện theo cài đặt của giảng viên; chưa
                tự mở khóa theo điểm từng sinh viên.
              </p>
            )}
          </div>
        </div>
      )}
      <section className="qx-panel" style={{ marginBottom: 20 }}>
        <h2>Thử luồng sinh viên</h2>
        <p className="qx-muted">
          Chọn tài khoản có sẵn để thử API. Đây không phải đăng nhập; hệ thống chưa tích hợp xác
          thực.
        </p>
        <div className="qx-form-grid">
          <label className="qx-field-label">
            Sinh viên
            <select
              aria-label="Sinh viên"
              disabled={!!attempt || busy}
              value={user}
              onChange={(e) => setUser(e.target.value)}
            >
              <option value="">Chọn sinh viên</option>
              {students.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name} ({s.username})
                </option>
              ))}
            </select>
          </label>
          <label className="qx-field-label">
            Database của lượt làm
            <select
              aria-label="Database của lượt làm"
              disabled={!!attempt || busy}
              value={database || room.databases[0]?.id || ''}
              onChange={(e) => setDatabase(e.target.value)}
            >
              {!room.databases.length && <option value="">Chưa có database</option>}
              {room.databases.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.schemaName}
                </option>
              ))}
            </select>
          </label>
        </div>
        {room.visibility === 'private' && (
          <label className="qx-field-label">
            Mã vào phòng
            <input
              disabled={!!attempt || busy}
              value={code}
              onChange={(e) => setCode(e.target.value)}
            />
          </label>
        )}
        <div style={{ marginTop: 14 }}>
          {attempt ? (
            <span className="qx-status open">
              Lượt làm #{attempt.id} · Đã ghi nhận tham gia phòng
            </span>
          ) : (
            <button
              className="qx-btn primary"
              disabled={busy || room.status !== 'open' || !user}
              onClick={() => void join()}
            >
              {busy ? 'Đang mở lượt…' : 'Bắt đầu lượt làm bài'}
            </button>
          )}
        </div>
      </section>
      {error && (
        <div className="qx-alert error" role="alert">
          {error}
        </div>
      )}
      {success && (
        <div className="qx-alert success" role="status">
          {success}
        </div>
      )}
      {!question ? (
        <div className="qx-panel qx-empty">Chưa có câu hỏi trong phòng.</div>
      ) : (
        <div className="qx-student-grid">
          <aside>
            <section className="qx-panel qx-student-problem">
              <div className="qx-section-line">
                <span className="qx-eyebrow">CÂU {question.order}</span>
                <span className="qx-difficulty">{question.points} điểm</span>
              </div>
              <h2>{questionTitle(question)}</h2>
              <p>{question.content}</p>
              <label className="qx-field-label">
                Chọn câu hỏi
                <select
                  aria-label="Chọn câu hỏi"
                  value={question.id}
                  onChange={(e) => {
                    setSelected(e.target.value)
                    setError('')
                    setSuccess('')
                  }}
                >
                  {room.questions.map((q) => (
                    <option key={q.id} value={q.id}>
                      Câu {q.order}: {questionTitle(q)}
                      {!q.unlock ? ' (Đang khóa)' : ''}
                    </option>
                  ))}
                </select>
              </label>
              {!question.unlock && (
                <div className="qx-alert info">Giảng viên chưa mở khóa câu hỏi này.</div>
              )}
            </section>
            <section className="qx-panel qx-schema-panel" style={{ padding: 18 }}>
              <h3>Schema đã khai báo</h3>
              {room.databases.map((d) => (
                <div key={d.id}>
                  <code>{d.schemaName}</code>
                  <p className="qx-muted">{d.note}</p>
                </div>
              ))}
              <p className="qx-muted">Chưa có API xem dữ liệu bảng thực hành.</p>
            </section>
          </aside>
          <div>
            <section className="qx-panel qx-student-editor">
              <div className="qx-editor-toolbar">
                <span>
                  <Icon name="code" size={15} />
                  bai_lam_{question.order}.sql
                </span>
                <span>PostgreSQL</span>
              </div>
              <div className="qx-editor-with-lines">
                <div aria-hidden="true">
                  {(query || '\n\n\n\n\n\n\n').split('\n').map((_, i) => (
                    <span key={i}>{String(i + 1).padStart(2, '0')}</span>
                  ))}
                </div>
                <textarea
                  aria-label="SQL bài làm"
                  spellCheck={false}
                  placeholder="-- Viết câu SQL của bạn tại đây"
                  disabled={!attempt || !question.unlock || busy || room.status !== 'open'}
                  value={query}
                  onChange={(e) => {
                    setDrafts({ ...drafts, [question.id]: e.target.value })
                    setSuccess('')
                  }}
                />
              </div>
              <div className="qx-student-editor-footer">
                <span>SQL được lưu khi nộp bài; chưa thực thi</span>
                <span>{attempt ? `Lượt #${attempt.id}` : 'Hãy bắt đầu lượt làm bài'}</span>
              </div>
            </section>
            <div className="qx-student-actions">
              <button
                className="qx-btn"
                disabled={busy}
                onClick={() => setDrafts({ ...drafts, [question.id]: '' })}
              >
                Xóa bài nháp
              </button>
              <div>
                <button className="qx-btn" disabled title="Chưa tích hợp dịch vụ thực thi SQL">
                  Chạy thử (chưa tích hợp)
                </button>
                <button
                  className="qx-btn primary"
                  disabled={!attempt || !question.unlock || busy || room.status !== 'open'}
                  onClick={() => void submit()}
                >
                  {busy ? 'Đang lưu…' : 'Nộp bài'}
                </button>
              </div>
            </div>
            <div className="qx-alert info">
              Bài nộp mới được lưu ở trạng thái chưa chấm. Không so chuỗi SQL, không giả lập điểm
              hoặc kết quả truy vấn.
            </div>
            <section className="qx-panel">
              <h3>Lịch sử bài nộp của sinh viên</h3>
              <SubmissionList room={{ ...room, submissions: visibleSubmissions }} />
            </section>
          </div>
        </div>
      )}
    </>
  )
}
