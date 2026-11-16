import { DropdownSelect } from '@/components/queryx/DropdownSelect'
import { useSession } from '@/features/auth/session'
import { App as AntApp } from 'antd'
import { SqlResult } from '@/features/databases/SqlResult'
import type { SqlResultData } from '@/features/rooms/model'
import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router'
import { Icon } from '@/components/queryx/Icon'
import { useWorkspace } from '@/hooks/useWorkspace'
import {
  apiError,
  questionTitle,
  statusLabels,
  workspaceApi,
  roomMode,
} from '@/features/rooms/model'
import type { Attempt, Student, PracticeDatabase } from '@/features/rooms/model'
import { modeLabels } from '@/features/rooms/design'
import { RoomMissing } from '@/features/rooms/components/RoomMissing'
import { SubmissionList } from '@/features/rooms/components/SubmissionList'

export function StudentWorkspace() {
  const { id } = useParams()
  return <StudentSession key={id} />
}

function StudentSession() {
  const { id } = useParams()
  const { modal } = AntApp.useApp()
  const session = useSession()
  const ownAccount = session?.user.role === 'student'
  const [restoring, setRestoring] = useState(true)
  const { rooms, designs, refresh } = useWorkspace()
  const room = rooms.find((r) => r.id === id)
  const [result, setResult] = useState<SqlResultData | null>(null)
  const [students, setStudents] = useState<Student[]>([])
  const [selectedUser, setUser] = useState('')
  const user = ownAccount ? String(session.user.id) : selectedUser
  const [database, setDatabase] = useState('')
  const [templates, setTemplates] = useState<PracticeDatabase[]>([])
  useEffect(() => {
    void workspaceApi
      .databases()
      .then(setTemplates)
      .catch(() => {})
  }, [])
  const availableDatabases = room?.databases.length ? room.databases : templates
  const [code, setCode] = useState('')
  const [attempt, setAttempt] = useState<Attempt | null>(null)
  const [selected, setSelected] = useState('')
  const [drafts, setDrafts] = useState<Record<string, string>>({})
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    if (ownAccount) return
    workspaceApi
      .students()
      .then(setStudents)
      .catch((error) => setError(apiError(error)))
  }, [ownAccount])
  useEffect(() => {
    let active = true
    async function restore() {
      try {
        const cached = sessionStorage.getItem(`queryx.attempt.${session?.user.id || 'demo'}.${id}`)
        if (!cached) return
        const previous = JSON.parse(cached) as Attempt
        const current = await workspaceApi.attempt(previous)
        if (!active) return
        if (current.roomId === id && current.status !== 'finished') {
          setAttempt(current)
          setUser(current.userId)
          setDatabase(current.databaseId || '')
        } else sessionStorage.removeItem(`queryx.attempt.${session?.user.id || 'demo'}.${id}`)
      } catch (error) {
        if (active) setError(apiError(error))
      } finally {
        if (active) setRestoring(false)
      }
    }
    void restore()
    return () => {
      active = false
    }
  }, [id, session?.user.id])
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
      const joined = await workspaceApi.join(
        room.id,
        Number(user),
        database || room.databases[0]?.id || '',
        code,
      )
      setAttempt(joined)
      try {
        sessionStorage.setItem(
          `queryx.attempt.${session?.user.id || 'demo'}.${id}`,
          JSON.stringify(joined),
        )
      } catch {
        /* Sandbox persists even when browser storage is unavailable. */
      }
      setResult(null)
      setSuccess('Đã tạo lượt làm với database riêng. Dữ liệu được giữ giữa các câu hỏi.')
      await refresh()
    } catch (error) {
      setError(apiError(error))
    } finally {
      setBusy(false)
    }
  }
  function finish() {
    if (!attempt) return
    modal.confirm({
      centered: true,
      className: 'qx-confirm-modal',
      width: 440,
      title: 'Nộp toàn bộ & kết thúc?',
      content:
        'Database thực hành của lượt này sẽ được dọn. Bài đã nộp vẫn được giữ trong lịch sử.',
      okText: 'Nộp toàn bộ',
      cancelText: 'Tiếp tục làm',
      onOk: async () => {
        setBusy(true)
        setError('')
        try {
          await workspaceApi.finish(attempt)
          try {
            sessionStorage.removeItem(`queryx.attempt.${session?.user.id || 'demo'}.${id}`)
          } catch {
            /* optional cache */
          }
          setAttempt(null)
          setResult(null)
          setDrafts({})
          setSuccess('Đã nộp toàn bộ và dọn database. Bài nộp vẫn được giữ.')
        } catch (error) {
          setError(apiError(error))
          throw error
        } finally {
          setBusy(false)
        }
      },
    })
  }
  async function runQuery() {
    if (!attempt || !question || !query.trim()) return
    setBusy(true)
    setError('')
    setResult(null)
    try {
      setResult(await workspaceApi.run(attempt, question.id, query))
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
      <div className="qx-student-header workspace-heading">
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
      {
        <div className="qx-draft-notice">
          <Icon name={roomMode(room) === 'exam' ? 'exam' : 'room'} size={18} />
          <div>
            <strong>{modeLabels[roomMode(room)]}</strong>
            {design?.topic && <p>Chủ đề: {design.topic}</p>}
            {roomMode(room) === 'exam' ? (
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
      }
      <section className="qx-panel" style={{ marginBottom: 20 }}>
        <h2>Thử luồng sinh viên</h2>
        <p className="qx-muted">
          {ownAccount
            ? 'Bạn đang làm bài bằng tài khoản đã đăng nhập.'
            : 'Giảng viên có thể chọn sinh viên để kiểm tra luồng bài làm.'}
        </p>
        <div className="qx-form-grid">
          <label className="qx-field-label">
            Sinh viên
            <DropdownSelect
              aria-label="Sinh viên"
              disabled={ownAccount || !!attempt || busy || restoring}
              value={user}
              onChange={(value) => setUser(value)}
            >
              <option value="">Chọn sinh viên</option>
              {ownAccount && (
                <option value={user}>{session.user.full_name || session.user.username}</option>
              )}
              {students.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name} ({s.username})
                </option>
              ))}
            </DropdownSelect>
          </label>
          <label className="qx-field-label">
            Database của lượt làm
            <DropdownSelect
              aria-label="Database của lượt làm"
              disabled={!!attempt || busy || restoring}
              value={database || room.databases[0]?.id || ''}
              onChange={(value) => setDatabase(value)}
            >
              <option value="">Chọn database</option>
              {availableDatabases.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.databaseName}
                </option>
              ))}
            </DropdownSelect>
          </label>
        </div>
        {room.visibility === 'private' && (
          <label className="qx-field-label">
            Mã vào phòng
            <input
              disabled={ownAccount || !!attempt || busy || restoring}
              value={code}
              onChange={(e) => setCode(e.target.value)}
            />
          </label>
        )}
        <div style={{ marginTop: 14 }}>
          {attempt ? (
            <span className="qx-status open">
              Lượt làm #{attempt.id} · Database riêng được giữ trong lượt làm
            </span>
          ) : (
            <button
              className="qx-btn primary"
              disabled={busy || restoring || room.status !== 'open' || !user}
              onClick={() => void join()}
            >
              {restoring
                ? 'Đang kiểm tra lượt cũ…'
                : busy
                  ? 'Đang mở lượt…'
                  : 'Bắt đầu lượt làm bài'}
            </button>
          )}
          {attempt && (
            <button
              className="qx-btn danger"
              disabled={busy}
              onClick={finish}
              style={{ marginLeft: 12 }}
            >
              Nộp toàn bộ & kết thúc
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
                <DropdownSelect
                  aria-label="Chọn câu hỏi"
                  value={question.id}
                  onChange={(value) => {
                    setResult(null)
                    setSelected(value)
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
                </DropdownSelect>
              </label>
              {!question.unlock && (
                <div className="qx-alert info">Giảng viên chưa mở khóa câu hỏi này.</div>
              )}
            </section>
            <section className="qx-panel qx-schema-panel" style={{ padding: 18 }}>
              <h3>Schema đã khai báo</h3>
              {room.databases.map((d) => (
                <div key={d.id}>
                  <code>{d.databaseName}</code>
                  <p className="qx-muted">{d.note}</p>
                </div>
              ))}
              <p className="qx-muted">
                Dùng SELECT để xem dữ liệu mẫu. Bảng và dữ liệu thay đổi được giữ trong cùng lượt
                làm.
              </p>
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
                    setResult(null)
                    setDrafts({ ...drafts, [question.id]: e.target.value })
                    setSuccess('')
                  }}
                />
              </div>
              <div className="qx-student-editor-footer">
                <span>Thực thi trên database riêng của lượt làm; thay đổi được giữ lại</span>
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
                <button
                  className="qx-btn"
                  disabled={
                    !attempt || !question.unlock || busy || !query.trim() || room.status !== 'open'
                  }
                  onClick={() => void runQuery()}
                >
                  Chạy thử SQL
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
            <SqlResult result={result} />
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
