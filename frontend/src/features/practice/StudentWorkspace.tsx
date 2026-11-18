import { useEffect, useState } from 'react'
import { App as AntApp } from 'antd'
import { Link, useParams } from 'react-router'
import { Icon } from '@/components/queryx/Icon'
import { useWorkspace } from '@/hooks/useWorkspace'
import { useSession } from '@/features/auth/session'
import {
  apiError,
  dateLabel,
  questionTitle,
  statusLabels,
  workspaceApi,
} from '@/features/rooms/model'
import type { Attempt } from '@/features/rooms/model'
import { RoomMissing } from '@/features/rooms/components/RoomMissing'
import { SubmissionList } from '@/features/rooms/components/SubmissionList'
import { JoinRoomForm } from '@/features/rooms/components/JoinRoomForm'

export function StudentWorkspace() {
  const { id } = useParams()
  const session = useSession()
  return <StudentRoomWorkspace key={`${session?.user.id}:${id}`} />
}

function readDrafts(key: string): Record<string, string> {
  try {
    const value: unknown = JSON.parse(sessionStorage.getItem(key) || '{}')
    if (!value || typeof value !== 'object' || Array.isArray(value)) return {}
    return Object.fromEntries(Object.entries(value).filter(([, text]) => typeof text === 'string'))
  } catch {
    return {}
  }
}

function StudentRoomWorkspace() {
  const { id } = useParams()
  const session = useSession()
  const { rooms, refresh, student } = useWorkspace()
  const { modal } = AntApp.useApp()
  const room = rooms.find((r) => r.id === id)
  const draftKey = `queryx.drafts:${session?.user.id}:${id}`
  const [localAttempt, setLocalAttempt] = useState<Attempt | null>(null)
  const [code, setCode] = useState('')
  const [selected, setSelected] = useState('')
  const [drafts, setDrafts] = useState(() => readDrafts(draftKey))
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [busy, setBusy] = useState(false)
  const [now, setNow] = useState(Date.now)
  const persisted = room?.attempts?.find((a) => a.userId === String(session?.user.id))
  const attempt =
    localAttempt && localAttempt.status !== 'in_progress' ? localAttempt : persisted || localAttempt
  const endsAt = attempt?.endsAt ? new Date(attempt.endsAt).getTime() : null
  const expired = endsAt !== null && now >= endsAt
  const finished = !!attempt && attempt.status !== undefined && attempt.status !== 'in_progress'
  const canSubmit = student && !!attempt && !finished && !expired && room?.status === 'open'
  useEffect(() => {
    const timer = setTimeout(() => {
      try {
        sessionStorage.setItem(draftKey, JSON.stringify(drafts))
      } catch {
        /* phiên bị chặn */
      }
    }, 400)
    return () => clearTimeout(timer)
  }, [drafts, draftKey])
  useEffect(() => {
    if (!endsAt || finished) return
    const timer = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(timer)
  }, [endsAt, finished])
  if (!room)
    return (
      <>
        <JoinRoomForm />
        <RoomMissing />
      </>
    )
  const question = room.questions.find((q) => q.id === selected) || room.questions[0]
  const query = question ? drafts[question.id] || '' : ''
  const remaining = endsAt === null ? null : Math.max(0, Math.ceil((endsAt - now) / 1000))
  const latest = new Map<string, (typeof room.submissions)[number]>()
  for (const submission of room.submissions) latest.set(submission.questionId, submission)
  const scored = [...latest.values()].filter((s) => s.score !== null)
  const total = scored.reduce((sum, s) => sum + Number(s.score), 0)
  const maxScore = room.questions.reduce((sum, q) => sum + Number(q.points), 0)
  const visibleSubmissions = room.submissions.filter(
    (s) => s.userId === String(session?.user.id) && s.questionId === question?.id,
  )

  async function join() {
    if (!room || !session || !student) return
    setBusy(true)
    setError('')
    try {
      setLocalAttempt(
        await workspaceApi.join(room.id, session.user.id, room.databases[0]?.id || '', code),
      )
      await refresh().catch(() => {})
    } catch (error) {
      setError(apiError(error))
    } finally {
      setBusy(false)
    }
  }
  async function submit() {
    if (!attempt || !question || !canSubmit) return
    if (!query.trim()) return setError('Hãy nhập câu SQL trước khi nộp bài.')
    setBusy(true)
    setError('')
    setSuccess('')
    try {
      const result = await workspaceApi.submit(attempt, question.id, query)
      await refresh().catch(() => {})
      setSuccess(result.message)
    } catch (error) {
      setError(apiError(error))
    } finally {
      setBusy(false)
    }
  }
  function finish() {
    if (!attempt || finished || !student) return
    modal.confirm({
      title: 'Kết thúc bài làm?',
      content:
        'Các câu trả lời đã nộp sẽ được giữ lại. Sau khi kết thúc, bạn không thể nộp thêm câu trả lời.',
      okText: 'Kết thúc bài',
      cancelText: 'Tiếp tục làm',
      onOk: async () => {
        setBusy(true)
        setError('')
        try {
          setLocalAttempt(await workspaceApi.finish(attempt.id))
          await refresh().catch(() => {})
          setSuccess('Đã kết thúc bài làm. Bạn có thể xem kết quả khi giảng viên chấm điểm.')
        } catch (error) {
          setError(apiError(error))
          throw error
        } finally {
          setBusy(false)
        }
      },
    })
  }
  return (
    <>
      <Link className="qx-back" to={student ? '/workspace' : `/workspace/rooms/${room.id}`}>
        <Icon name="back" size={15} />
        {student ? 'Danh sách phòng' : 'Quản lý phòng'}
      </Link>
      <div className="qx-student-header">
        <div className="qx-student-room">
          <span className="qx-square red">
            <Icon name="database" size={23} />
          </span>
          <div>
            <span className="qx-eyebrow">{room.code || 'PHÒNG CÔNG KHAI'}</span>
            <h1>{room.name}</h1>
            <span className="qx-muted">
              {room.visibility === 'private' ? 'Phòng riêng tư' : 'Phòng công khai'} ·{' '}
              {statusLabels[room.status] || room.status}
            </span>
          </div>
        </div>
        <div className="qx-progress-box" aria-live="off">
          <span>{remaining === null ? 'CÂU HỎI ĐÃ MỞ' : 'THỜI GIAN CÒN LẠI'}</span>
          <strong>
            {remaining === null
              ? `${room.questions.filter((q) => q.unlock).length} / ${room.questionCount ?? room.questions.length}`
              : `${Math.floor(remaining / 60)}:${String(remaining % 60).padStart(2, '0')}`}
          </strong>
        </div>
      </div>
      {!student && (
        <div className="qx-alert info">
          Chế độ xem của giảng viên. Sinh viên đăng nhập bằng tài khoản riêng để tham gia và nộp
          bài.
        </div>
      )}
      <section className="qx-panel qx-student-session">
        <div className="qx-panel-heading">
          <div>
            <h2>{session?.user.full_name || session?.user.username}</h2>
            <p className="qx-muted">
              {attempt
                ? `Lượt làm #${attempt.id}`
                : 'Bắt đầu bài làm bằng tài khoản đang đăng nhập.'}
              {attempt?.startedAt && ` · Bắt đầu ${dateLabel(attempt.startedAt)}`}
            </p>
          </div>
          {attempt && (
            <span className={`qx-status ${finished || expired ? 'closed' : 'open'}`}>
              {expired || attempt.status === 'expired'
                ? 'Đã hết giờ'
                : finished
                  ? 'Đã kết thúc'
                  : 'Đang làm bài'}
            </span>
          )}
        </div>
        {!attempt && student && (
          <div className="qx-join-controls">
            {room.visibility === 'private' && (
              <label className="qx-field-label">
                Mã vào phòng
                <input
                  value={code}
                  maxLength={50}
                  disabled={busy}
                  onChange={(e) => setCode(e.target.value)}
                />
              </label>
            )}
            <button
              className="qx-btn primary"
              disabled={busy || room.status !== 'open'}
              onClick={() => void join()}
            >
              {busy ? 'Đang vào phòng…' : 'Bắt đầu làm bài'}
            </button>
          </div>
        )}
        {attempt && student && (
          <div className="qx-section-line">
            <p className="qx-muted">
              {scored.length
                ? `${total.toFixed(2)} / ${maxScore} điểm · Đã chấm ${scored.length}/${room.questions.length} câu`
                : 'Điểm: đang chờ chấm'}
              {scored.length > 0 && scored.length < room.questions.length && ' · Điểm tạm tính'}
            </p>
            {!finished && (
              <button className="qx-btn danger" disabled={busy} onClick={finish}>
                Kết thúc bài
              </button>
            )}
          </div>
        )}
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
        <div className="qx-panel qx-empty">
          {attempt ? 'Chưa có câu hỏi trong phòng.' : 'Tham gia phòng để xem đề bài.'}
        </div>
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
              <h3>Database của phòng</h3>
              {room.databases.map((d) => (
                <div key={d.id}>
                  <code>{d.schemaName}</code>
                  <p className="qx-muted">{d.note}</p>
                </div>
              ))}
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
                  disabled={!canSubmit || !question.unlock || busy}
                  value={query}
                  onChange={(e) => {
                    setDrafts({ ...drafts, [question.id]: e.target.value })
                    setSuccess('')
                  }}
                />
              </div>
              <div className="qx-student-editor-footer">
                <span>Bản nháp lưu trên trình duyệt · Nộp câu trả lời để lưu vào hệ thống</span>
                <span>{attempt ? `Lượt #${attempt.id}` : 'Chưa bắt đầu'}</span>
              </div>
            </section>
            <div className="qx-student-actions">
              <button
                className="qx-btn"
                disabled={busy || !canSubmit}
                onClick={() => setDrafts({ ...drafts, [question.id]: '' })}
              >
                Xóa bài nháp
              </button>
              <button
                className="qx-btn primary"
                disabled={!canSubmit || !question.unlock || busy}
                onClick={() => void submit()}
              >
                {busy ? 'Đang lưu…' : 'Nộp câu trả lời'}
              </button>
            </div>
            <section className="qx-panel">
              <h3>Lịch sử bài nộp của bạn</h3>
              <SubmissionList room={{ ...room, submissions: visibleSubmissions }} />
            </section>
          </div>
        </div>
      )}
    </>
  )
}
