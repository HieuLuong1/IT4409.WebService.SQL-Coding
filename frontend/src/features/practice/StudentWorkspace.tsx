import { DropdownSelect } from '@/components/queryx/DropdownSelect'
import { useSession } from '@/features/auth/session'
import { App as AntApp } from 'antd'
import { SqlResult } from '@/features/databases/SqlResult'
import type { SqlResultData, SubmissionReceipt } from '@/features/rooms/model'
import { useEffect, useRef, useState } from 'react'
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
import type { Attempt, Room, Student } from '@/features/rooms/model'
import { modeLabels } from '@/features/rooms/design'
import { RoomClosed } from '@/features/rooms/components/RoomClosed'
import { RoomMissing } from '@/features/rooms/components/RoomMissing'
import { SubmissionList } from '@/features/rooms/components/SubmissionList'
import { JoinRoomForm } from '@/features/rooms/components/JoinRoomForm'
import { AttemptDatabase } from './AttemptDatabase'

export function StudentWorkspace() {
  const { id } = useParams()
  const { rooms, roomLoadStatus, student } = useWorkspace()
  const room = rooms.find((entry) => entry.id === id)
  if (roomLoadStatus !== 'ready' || !room) {
    const missing = roomLoadStatus === 'ready' ? <RoomMissing /> : null
    return student ? (
      <JoinRoomForm loadingRoom={roomLoadStatus === 'loading'}>{missing}</JoinRoomForm>
    ) : (
      missing
    )
  }
  return <StudentSession key={room.id} room={room} />
}

function StudentSession({ room }: { room: Room }) {
  const id = room.id
  const { modal } = AntApp.useApp()
  const session = useSession()
  const ownAccount = session?.user.role === 'student'
  const [restoring, setRestoring] = useState(true)
  const { designs, refresh } = useWorkspace()
  const [result, setResult] = useState<SqlResultData | null>(null)
  const executions = useRef(new Map<string, { query: string; result: SqlResultData }>())
  const [students, setStudents] = useState<Student[]>([])
  const [selectedUser, setUser] = useState('')
  const user = ownAccount ? String(session.user.id) : selectedUser
  const [code, setCode] = useState('')
  const [attempt, setAttempt] = useState<Attempt | null>(null)
  const [selected, setSelected] = useState('')
  const [drafts, setDrafts] = useState<Record<string, string>>({})
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [lastSubmission, setLastSubmission] = useState<
    (SubmissionReceipt & { attemptId: string; questionId: string }) | null
  >(null)
  const [busy, setBusy] = useState(false)
  const [now, setNow] = useState(Date.now)
  const serverAttempt = ownAccount ? room.attempts?.find((a) => a.userId === user) : undefined
  const serverAttemptId = serverAttempt?.id
  const endsAt = attempt?.endsAt ? new Date(attempt.endsAt).getTime() : null
  const expired = endsAt !== null && now >= endsAt
  const finished = attempt?.status === 'finished'
  const needsFinish = !!attempt && (!finished || (attempt.state === 'expired' && !attempt.endedAt))
  const canWork = !!attempt && !finished && !expired && room.status === 'open'
  useEffect(() => {
    if (!endsAt || finished) return
    const timer = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(timer)
  }, [endsAt, finished])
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
        let previous: Attempt | undefined
        try {
          const cached = sessionStorage.getItem(
            `queryx.attempt.${session?.user.id || 'demo'}.${id}`,
          )
          if (cached) previous = JSON.parse(cached) as Attempt
        } catch {
          /* Có thể tiếp tục từ dữ liệu máy chủ khi storage bị chặn. */
        }
        if (serverAttemptId)
          previous = {
            id: serverAttemptId,
            userId: String(session?.user.id),
            roomId: id,
          }
        if (!previous) return
        const current = await workspaceApi.attempt(previous)
        if (!active) return
        if (current.roomId === id) {
          setAttempt(current)
          setUser(current.userId)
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
  }, [
    id,
    session?.user.id,
    serverAttemptId,
    serverAttempt?.status,
    serverAttempt?.endsAt,
    serverAttempt?.endedAt,
  ])
  if (ownAccount && restoring && serverAttemptId) return <JoinRoomForm loadingRoom />
  const questions = attempt?.questions ?? room.questions
  const questionCount = attempt?.questions?.length ?? room.questionCount ?? questions.length
  const mode = roomMode(room)
  const design = designs[room.id]
  const roomDatabase = room.databases[0]
  const missingDatabaseMessage = 'Giảng viên chưa gán database cho phòng.'
  const databaseName =
    attempt?.databaseName ??
    roomDatabase?.databaseName ??
    (attempt?.databaseId ? `Database #${attempt.databaseId}` : missingDatabaseMessage)
  const canStart = !!roomDatabase && !!user && !busy && !restoring && room.status === 'open'
  const attemptStudent =
    attempt && students.find((student) => String(student.id) === attempt.userId)
  const studentName = ownAccount
    ? session.user.full_name || session.user.username
    : attemptStudent?.name ||
      attemptStudent?.username ||
      room.attempts?.find((entry) => entry.id === attempt?.id)?.studentName ||
      'Chưa có thông tin'
  const question = questions.find((q) => q.id === selected) || questions[0]
  const query = question ? drafts[question.id] || '' : ''
  const remaining = endsAt === null ? null : Math.max(0, Math.ceil((endsAt - now) / 1000))
  const latest = new Map<string, (typeof room.submissions)[number]>()
  for (const submission of room.submissions) {
    if (submission.attemptId === attempt?.id) latest.set(submission.questionId, submission)
  }
  const graded = [...latest.values()].filter((s) => s.score !== null)
  const score = graded.reduce((total, s) => total + Number(s.score), 0)
  const maxScore = questions.reduce((total, q) => total + Number(q.points), 0)
  const showFinalScore = ownAccount && finished && !needsFinish
  const finalScore =
    !serverAttempt?.endedAt || serverAttempt.id !== attempt?.id
      ? 'Đang cập nhật…'
      : questions.length && graded.length === latest.size
        ? `${score.toFixed(2)} / ${maxScore}`
        : 'Đang chờ chấm'
  const roomProgress = (
    <div className="qx-student-metrics">
      <div className="qx-progress-box">
        <span>
          {finished ? 'TRẠNG THÁI' : remaining === null ? 'CÂU HỎI ĐÃ MỞ' : 'THỜI GIAN CÒN LẠI'}
        </span>
        <strong>
          {finished
            ? attempt?.state === 'expired'
              ? 'Hết giờ'
              : 'Đã kết thúc'
            : remaining === null
              ? `${questions.filter((q) => q.unlock).length} / ${questionCount}`
              : `${Math.floor(remaining / 60)}:${String(remaining % 60).padStart(2, '0')}`}
        </strong>
      </div>
      {showFinalScore && (
        <div className="qx-progress-box">
          <span>ĐIỂM</span>
          <strong>{finalScore}</strong>
        </div>
      )}
    </div>
  )
  const feedback =
    lastSubmission &&
    lastSubmission.attemptId === attempt?.id &&
    (lastSubmission.questionId === question?.id || room.status === 'closed')
      ? lastSubmission
      : null
  const submissionNotice = feedback && (
    <div className={`qx-alert ${feedback.correct ? 'success' : 'info'}`} role="status">
      {feedback.score != null && (
        <>
          <strong>
            {feedback.score}/{feedback.maxScore} điểm
          </strong>
          {' · '}
        </>
      )}
      {feedback.message}
    </div>
  )
  async function join() {
    if (!canStart) return
    setBusy(true)
    setError('')
    try {
      const joined = await workspaceApi.join(room.id, Number(user), code)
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
      setSuccess(
        joined.resumed
          ? 'Đã mở lại lượt làm đã lưu.'
          : 'Đã tạo lượt làm với database riêng. Dữ liệu được giữ giữa các câu hỏi.',
      )
      await refresh()
    } catch (error) {
      setError(apiError(error))
    } finally {
      setBusy(false)
    }
  }
  function finish() {
    if (!attempt) return
    const submittedQueries = new Map(
      [...latest.values()].map(({ questionId, query }) => [questionId, query.trim()]),
    )
    modal.confirm({
      centered: true,
      className: 'qx-confirm-modal',
      width: 440,
      title: 'Nộp toàn bộ & kết thúc?',
      content: canWork
        ? 'Hệ thống sẽ nộp các bản nháp còn lại, chốt điểm và khóa lượt làm.'
        : 'Hệ thống sẽ chốt điểm các câu đã nộp và khóa lượt làm.',
      okText: 'Nộp toàn bộ',
      cancelText: room?.status === 'closed' ? 'Quay lại' : 'Tiếp tục làm',
      onOk: async () => {
        setBusy(true)
        setError('')
        try {
          if (canWork) {
            for (const item of questions) {
              if (!item.unlock) continue
              const sql = (drafts[item.id] ?? readReceipt(attempt, item.id)?.query)?.trim()
              if (!sql || submittedQueries.get(item.id) === sql) continue
              await submitAnswer(attempt, item.id, sql)
              submittedQueries.set(item.id, sql)
            }
          }
          const completed = await workspaceApi.finish(attempt)
          setAttempt(completed)
          try {
            sessionStorage.removeItem(`queryx.attempt.${session?.user.id || 'demo'}.${id}`)
            for (const item of questions) sessionStorage.removeItem(receiptKey(attempt, item.id))
            executions.current.clear()
          } catch {
            /* optional cache */
          }
          await refresh().catch(() => {})
          setLastSubmission(null)
          setResult(null)
          setDrafts({})
          setSuccess(
            completed.state === 'expired'
              ? 'Đã hoàn tất lượt hết giờ. Điểm và kết quả bài làm đã được cập nhật.'
              : 'Đã nộp toàn bộ. Điểm và kết quả bài làm đã được cập nhật.',
          )
        } catch (error) {
          setError(apiError(error))
          await refresh().catch(() => {})
          throw error
        } finally {
          setBusy(false)
        }
      },
    })
  }
  function receiptKey(current: Attempt, questionId: string) {
    return `queryx.execution.${current.userId}.${current.id}.${questionId}`
  }
  async function executeQuery(current: Attempt, questionId: string, sql: string) {
    const captured = await workspaceApi.run(current, questionId, sql)
    if (!captured.executionToken) throw new Error('Backend chưa trả kết quả chạy có xác thực.')
    const receipt = { query: sql.trim(), result: captured }
    const key = receiptKey(current, questionId)
    executions.current.set(key, receipt)
    try {
      sessionStorage.setItem(key, JSON.stringify(receipt))
    } catch {
      /* Cache in this tab remains available. */
    }
    setResult(captured)
    return receipt
  }
  function readReceipt(current: Attempt, questionId: string) {
    const key = receiptKey(current, questionId)
    let receipt = executions.current.get(key)
    if (!receipt) {
      try {
        const saved = sessionStorage.getItem(key)
        if (saved) receipt = JSON.parse(saved)
      } catch {
        /* No cached result. */
      }
    }
    return receipt
  }
  async function submitAnswer(current: Attempt, questionId: string, sql: string) {
    let receipt = readReceipt(current, questionId)
    if (!receipt || receipt.query !== sql.trim() || !receipt.result?.executionToken)
      receipt = await executeQuery(current, questionId, sql)
    return workspaceApi.submit(current, questionId, sql, receipt.result.executionToken!)
  }
  async function runQuery() {
    if (!attempt || !question || !query.trim() || !canWork) return
    setBusy(true)
    setError('')
    setResult(null)
    try {
      const receipt = await executeQuery(attempt, question.id, query)
      if (receipt.result.executionError) setError(receipt.result.executionError)
    } catch (error) {
      setError(apiError(error))
    } finally {
      setBusy(false)
    }
  }
  async function submitCurrentAnswer() {
    if (!attempt || !question || !canWork) return
    if (!query.trim()) return setError('Hãy nhập SQL trước khi nộp câu trả lời.')
    setBusy(true)
    setError('')
    setSuccess('')
    setLastSubmission(null)
    try {
      const submitted = await submitAnswer(attempt, question.id, query)
      setLastSubmission({ ...submitted, attemptId: attempt.id, questionId: question.id })
      await refresh().catch(() => {})
    } catch (error) {
      setError(apiError(error))
    } finally {
      setBusy(false)
    }
  }
  if (room.status === 'closed') {
    return (
      <RoomClosed>
        {showFinalScore && roomProgress}
        {needsFinish && (
          <button className="qx-btn" disabled={busy} onClick={finish}>
            Hoàn tất lượt làm
          </button>
        )}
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
        {submissionNotice}
      </RoomClosed>
    )
  }
  const visibleSubmissions = room.submissions.filter(
    (s) => s.userId === (attempt?.userId || user) && s.questionId === question?.id,
  )
  return (
    <>
      <Link className="qx-back" to={ownAccount ? '/workspace' : `/workspace/rooms/${room.id}`}>
        <Icon name="back" size={15} />
        {ownAccount ? 'Danh sách phòng' : 'Quản lý phòng'}
      </Link>
      <div className="qx-student-header workspace-heading">
        <div className="qx-student-room">
          <span className="qx-square red">
            <Icon name="database" size={23} />
          </span>
          <div>
            {!ownAccount && <span className="qx-eyebrow">{room.code}</span>}
            <h1>{room.name}</h1>
            {!ownAccount && (
              <span className="qx-muted">
                {room.visibility === 'private' ? 'Phòng riêng tư' : 'Phòng công khai'} ·{' '}
                {statusLabels[room.status] || room.status}
              </span>
            )}
          </div>
        </div>
        {roomProgress}
      </div>
      {
        <div className="qx-draft-notice">
          <Icon name={mode === 'exam' ? 'exam' : 'room'} size={18} />
          <div>
            <strong>{modeLabels[mode]}</strong>
            {design?.topic && <p>Chủ đề: {design.topic}</p>}
            {mode === 'exam' ? (
              <p>Thời lượng: {room.duration ? `${room.duration} phút` : 'chưa đặt'}</p>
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
        {!ownAccount && (
          <>
            <h2>Thử luồng sinh viên</h2>
            <p className="qx-muted">Giảng viên có thể chọn sinh viên để kiểm tra luồng bài làm.</p>
          </>
        )}
        <div className="qx-form-grid">
          {ownAccount || attempt ? (
            <div className="qx-field-label">
              Sinh viên
              <div className="qx-field-value">{studentName}</div>
            </div>
          ) : (
            <label className="qx-field-label">
              Sinh viên
              <DropdownSelect
                aria-label="Sinh viên"
                disabled={busy || restoring}
                value={user}
                onChange={setUser}
              >
                <option value="">Chọn sinh viên</option>
                {students.map((student) => (
                  <option key={student.id} value={student.id}>
                    {student.name} ({student.username})
                  </option>
                ))}
              </DropdownSelect>
            </label>
          )}
          <div className="qx-field-label">
            Database của lượt làm
            <div className="qx-field-value">{databaseName}</div>
          </div>
        </div>
        {!ownAccount && room.visibility === 'private' && (
          <label className="qx-field-label">
            Mã vào phòng
            <input
              disabled={!!attempt || busy || restoring}
              value={code}
              onChange={(e) => setCode(e.target.value)}
            />
          </label>
        )}
        <div style={{ marginTop: 14 }}>
          {attempt ? (
            <span className={`qx-status ${finished || expired ? 'closed' : 'open'}`}>
              Lượt làm #{attempt.id} ·{' '}
              {expired || attempt.state === 'expired'
                ? 'Hết giờ'
                : finished
                  ? 'Đã kết thúc'
                  : 'Đang làm bài'}
            </span>
          ) : (
            <button
              className="qx-btn primary"
              disabled={!canStart}
              onClick={() => void join()}
            >
              {restoring
                ? 'Đang kiểm tra lượt cũ…'
                : busy
                  ? 'Đang mở lượt…'
                  : 'Bắt đầu lượt làm bài'}
            </button>
          )}
          {needsFinish && (
            <button
              className="qx-btn danger"
              disabled={busy}
              onClick={finish}
              style={{ marginLeft: 12 }}
            >
              {finished ? 'Hoàn tất & dọn lượt đã hết giờ' : 'Nộp toàn bộ & kết thúc'}
            </button>
          )}
          {finished && !needsFinish && mode === 'practice' && (
            <button
              className="qx-btn primary"
              disabled={!canStart}
              onClick={() => void join()}
              style={{ marginLeft: 12 }}
            >
              Bắt đầu lượt luyện tập mới
            </button>
          )}
        </div>
        {attempt && finished && mode === 'practice' && !roomDatabase && (
          <p className="qx-muted" style={{ marginTop: 16 }}>{missingDatabaseMessage}</p>
        )}
        {!ownAccount && attempt && (
          <p className="qx-muted" style={{ marginTop: 16 }}>
            {graded.length
              ? `${score.toFixed(2)} / ${maxScore} điểm · Đã chấm ${graded.length}/${questions.length} câu`
              : 'Điểm: đang chờ chấm'}
            {graded.length > 0 && needsFinish && ' · Điểm tạm tính'}
          </p>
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
                  {questions.map((q) => (
                    <option key={q.id} value={q.id}>
                      Câu {q.order} ({q.points} điểm)
                    </option>
                  ))}
                </DropdownSelect>
              </label>
              {!question.unlock && (
                <div className="qx-alert info">Giảng viên chưa mở khóa câu hỏi này.</div>
              )}
            </section>
          </aside>
          <section className="qx-panel qx-schema-panel">
            <h3>Database mẫu</h3>
            {room.databases.map((d) => (
              <div key={d.id}>
                <code>{d.databaseName}</code>
                <p className="qx-muted">{d.note}</p>
              </div>
            ))}
            {room.status === 'paused' && (
              <div className="qx-alert info" role="status">
                Phòng đang tạm dừng. Giảng viên cần mở lại phòng để bạn tiếp tục làm bài và xem dữ
                liệu mẫu.
              </div>
            )}
            {attempt && canWork && <AttemptDatabase key={attempt.id} attempt={attempt} />}
            {!attempt && room.status === 'open' && (
              <p className="qx-muted">Bắt đầu lượt làm để xem cấu trúc bảng và dữ liệu mẫu.</p>
            )}
          </section>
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
                  disabled={!canWork || !question.unlock || busy}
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
                  disabled={!canWork || !question.unlock || busy || !query.trim()}
                  onClick={() => void runQuery()}
                >
                  Chạy thử SQL
                </button>
                <button
                  className="qx-btn primary"
                  disabled={!canWork || !question.unlock || busy}
                  onClick={() => void submitCurrentAnswer()}
                >
                  Nộp câu trả lời
                </button>
              </div>
            </div>
            {submissionNotice}
            <SqlResult result={result} />
            <section className="qx-panel">
              <h3>Lịch sử bài nộp của sinh viên</h3>
              <SubmissionList room={{ ...room, questions, submissions: visibleSubmissions }} />
            </section>
          </div>
        </div>
      )}
    </>
  )
}
