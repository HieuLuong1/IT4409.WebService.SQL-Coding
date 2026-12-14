import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { DropdownSelect } from '@/components/queryx/DropdownSelect'
import { useSession } from '@/features/auth/session'
import { App as AntApp } from 'antd'
import { SqlResult } from '@/features/databases/SqlResult'
import type { SqlResultData, SubmissionReceipt } from '@/features/workspace/types'
import { useEffect, useRef, useState } from 'react'
import { Link, useParams } from 'react-router'
import { Icon } from '@/components/queryx/Icon'
import { useWorkspace } from '@/features/workspace/useWorkspace'
import { apiError } from '@/api/errors'
import { roomMode } from '@/features/workspace/helpers'
import { workspaceApi } from '@/features/workspace/api'
import type { Attempt, Room, Student } from '@/features/workspace/types'
import { RoomClosed } from '@/features/rooms/components/RoomClosed'
import { RoomMissing } from '@/features/rooms/components/RoomMissing'
import { SubmissionList } from '@/features/rooms/components/SubmissionList'
import { JoinRoomForm } from '@/features/rooms/components/JoinRoomForm'
import {
  AnswerEditor,
  AttemptProgress,
  QuestionPicker,
  RoomIntro,
  SampleDatabasePanel,
  StatusAlerts,
  SubmissionNotice,
} from './AttemptPanels'
import { attemptScore } from './attemptScore'
import { ExecutionReceipts, attemptCacheKey } from './executionReceipts'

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
  const [result, setResult] = useState<{ attemptId: string; questionId: string; query: string; data: SqlResultData } | null>(null)
  const receipts = useRef(new ExecutionReceipts()).current
  const [students, setStudents] = useState<Student[]>([])
  const [selectedUser, setUser] = useState('')
  const user = ownAccount ? String(session.user.id) : selectedUser
  const [code, setCode] = useState('')
  const [attempt, setAttempt] = useState<Attempt | null>(() =>
    room.currentAttempt ? { ...room.currentAttempt, questions: room.questions } : null)
  const [historyVersion, setHistoryVersion] = useState(0)
  const [selected, setSelected] = useState('')
  const [drafts, setDrafts] = useState<Record<string, string>>({})
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [lastSubmission, setLastSubmission] = useState<
    (SubmissionReceipt & { attemptId: string; questionId: string }) | null
  >(null)
  const [busy, setBusy] = useState(false)
  const [finishing, setFinishing] = useState(false)
  const activeAnswer = useRef<{ attemptId?: string; questionId?: string; query: string }>({ query: '' })
  const [now, setNow] = useState(Date.now)
  const cacheKey = attemptCacheKey(session?.user.id, id)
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
    if (!ownAccount || !canWork) return
    const handleBeforeUnload = (event: BeforeUnloadEvent) => {
      event.preventDefault()
      event.returnValue = ''
    }
    window.addEventListener('beforeunload', handleBeforeUnload)
    return () => window.removeEventListener('beforeunload', handleBeforeUnload)
  }, [ownAccount, canWork])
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
      if (ownAccount && room.submissionsDeferred) {
        const current = room.currentAttempt
        // Không cho snapshot cũ ghi đè lượt vừa được POST tham gia trả về.
        if (current && (!attempt || Number(current.id) >= Number(attempt.id)) &&
            !(attempt?.id === current.id && attempt.status === 'finished' && current.status === 'active')) {
          setAttempt({ ...current, questions: room.questions })
          setUser(current.userId)
        }
        setRestoring(false)
        return
      }
      // POST tham gia đã trả đầy đủ lượt làm; không GET lại cùng lượt đang hoạt động.
      if (serverAttemptId && attempt?.id === serverAttemptId &&
          attempt.status === 'active' && serverAttempt?.status === 'in_progress' &&
          attempt.endsAt === serverAttempt.endsAt) {
        setRestoring(false)
        return
      }
      try {
        let previous: Attempt | undefined
        try {
          const cached = sessionStorage.getItem(cacheKey)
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
        } else sessionStorage.removeItem(cacheKey)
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
    cacheKey,
    session?.user.id,
    serverAttemptId,
    serverAttempt?.status,
    serverAttempt?.endsAt,
    serverAttempt?.endedAt,
    room.currentAttempt,
    room.submissionsDeferred,
  ])
  const deferredHistory = Boolean(ownAccount && room.submissionsDeferred)
  const history = useQuery({
    queryKey: ['student-attempt-submissions', session?.user.id, attempt?.id,
      historyVersion, room.submissionCount, room.currentAttempt?.endedAt],
    queryFn: async ({ signal }) => ({
      attemptId: attempt!.id,
      submissions: await workspaceApi.attemptSubmissions(attempt!, signal),
    }),
    enabled: deferredHistory && Boolean(attempt),
    placeholderData: keepPreviousData,
    retry: false,
    refetchOnWindowFocus: false,
  })
  const historyReady = !deferredHistory || !attempt ||
    (!history.isFetching && !history.isError && history.data?.attemptId === attempt.id)
  const submissions = deferredHistory
    ? history.data?.attemptId === attempt?.id ? history.data?.submissions ?? [] : []
    : room.submissions
  const questions = attempt?.questions ?? room.questions
  const questionCount = attempt?.questions?.length ?? room.questionCount ?? questions.length
  const mode = roomMode(room)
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

  useEffect(() => {
    activeAnswer.current = {
      attemptId: attempt?.id,
      questionId: question?.id,
      query,
    }
  }, [attempt?.id, question?.id, query])

  if (ownAccount && restoring && serverAttemptId) return <JoinRoomForm loadingRoom />

  const visibleResult =
    result &&
    result.attemptId === attempt?.id &&
    result?.questionId === question?.id &&
    result?.query === query.trim()
      ? result.data
      : null
  const remaining = endsAt === null ? null : Math.max(0, Math.ceil((endsAt - now) / 1000))
  const { latest, graded, score, maxScore } = attemptScore(submissions, attempt?.id, questions)
  const showFinalScore = ownAccount && finished && !needsFinish
  const finalScore =
    !attempt?.endedAt || !historyReady
      ? 'Đang cập nhật…'
      : questions.length && graded.length === latest.size
        ? `${score.toFixed(2)} / ${maxScore}`
        : 'Đang chờ chấm'
  const roomProgress = (
    <AttemptProgress
      finished={finished}
      expiredState={attempt?.state === 'expired'}
      remaining={remaining}
      unlocked={questions.filter((q) => q.unlock).length}
      questionCount={questionCount}
      finalScore={showFinalScore ? finalScore : undefined}
    />
  )
  const feedback =
    lastSubmission &&
    lastSubmission.attemptId === attempt?.id &&
    (lastSubmission.questionId === question?.id || room.status === 'closed')
      ? lastSubmission
      : null
  const submissionNotice = feedback && <SubmissionNotice feedback={feedback} />
  async function join() {
    if (!canStart) return
    setBusy(true)
    setError('')
    try {
      const joined = await workspaceApi.join(room.id, Number(user), code)
      setAttempt(joined)
      try {
        sessionStorage.setItem(cacheKey, JSON.stringify(joined))
      } catch {
        /* Sandbox persists even when browser storage is unavailable. */
      }
      setResult(null)
      setSuccess(
        joined.resumed
          ? 'Đã mở lại lượt làm đã lưu.'
          : 'Đã tạo lượt làm với database riêng. Dữ liệu được giữ giữa các câu hỏi.',
      )
      void refresh().catch(() => {})
    } catch (error) {
      setError(apiError(error))
    } finally {
      setBusy(false)
    }
  }
  function finish() {
    if (!attempt || !historyReady) return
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
        setFinishing(true)
        setError('')
        try {
          const answers: { questionId: number; query: string; executionToken?: string }[] = []
          if (canWork) {
            for (const item of questions) {
              if (!item.unlock) continue
              const receipt = receipts.get(attempt, item.id)
              const sql = (drafts[item.id] ?? receipt?.query)?.trim()
              if (!sql || submittedQueries.get(item.id) === sql) continue
              answers.push({
                questionId: Number(item.id), query: sql,
                executionToken: receipt?.query === sql ? receipt.result.executionToken : undefined,
              })
            }
          }
          const completed = await workspaceApi.finishWithDrafts(attempt, answers)
          setAttempt(completed)
          setHistoryVersion((version) => version + 1)
          try {
            sessionStorage.removeItem(cacheKey)
            receipts.forget(
              attempt,
              questions.map((item) => item.id),
            )
          } catch {
            /* optional cache */
          }
          void refresh().catch(() => {})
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
          setHistoryVersion((version) => version + 1)
          void refresh().catch(() => {})
          throw error
        } finally {
          setFinishing(false)
          setBusy(false)
        }
      },
    })
  }
  async function executeQuery(current: Attempt, questionId: string, sql: string) {
    const captured = await workspaceApi.run(current, questionId, sql)
    if (!captured.executionToken) throw new Error('Backend chưa trả kết quả chạy có xác thực.')
    const receipt = { query: sql.trim(), result: captured }
    receipts.save(current, questionId, receipt)
    setResult({ attemptId: current.id, questionId, query: sql.trim(), data: captured })
    return receipt
  }
  async function submitAnswer(current: Attempt, questionId: string, sql: string) {
    const receipt = receipts.get(current, questionId)
    const token = receipt?.query === sql.trim() ? receipt.result.executionToken : undefined
    const submitted = await workspaceApi.submitAnswer(current, questionId, sql, token)
    const captured = submitted.executionResult
    if (captured) {
      if (captured.executionToken) receipts.save(current, questionId, { query: sql.trim(), result: captured })
      setResult({ attemptId: current.id, questionId, query: sql.trim(), data: captured })
    }
    return submitted
  }
  async function runQuery() {
    if (!attempt || !question || !query.trim() || !canWork || busy) return
    setBusy(true)
    setError('')
    setResult(null)
    try {
      const receipt = await executeQuery(attempt, question.id, query)
      if (
        receipt.result.executionError &&
        activeAnswer.current.attemptId === attempt.id &&
        activeAnswer.current.questionId === question.id &&
        activeAnswer.current.query.trim() === query.trim()
      ) setError(receipt.result.executionError)
    } catch (error) {
      if (
        activeAnswer.current.attemptId === attempt.id &&
        activeAnswer.current.questionId === question.id &&
        activeAnswer.current.query.trim() === query.trim()
      ) setError(apiError(error))
    } finally {
      setBusy(false)
    }
  }
  async function submitCurrentAnswer() {
    if (!attempt || !question || !canWork || busy) return
    if (!query.trim()) return setError('Hãy nhập SQL trước khi nộp câu trả lời.')
    setBusy(true)
    setError('')
    setSuccess('')
    setLastSubmission(null)
    try {
      const submitted = await submitAnswer(attempt, question.id, query)
      setLastSubmission({ ...submitted, attemptId: attempt.id, questionId: question.id })
      setHistoryVersion((version) => version + 1)
      void refresh().catch(() => {})
    } catch (error) {
      if (
        activeAnswer.current.attemptId === attempt.id &&
        activeAnswer.current.questionId === question.id &&
        activeAnswer.current.query.trim() === query.trim()
      ) setError(apiError(error))
    } finally {
      setBusy(false)
    }
  }
  if (room.status === 'closed') {
    return (
      <RoomClosed>
        {showFinalScore && roomProgress}
        {needsFinish && (
          <button className="qx-btn" disabled={busy || !historyReady} onClick={finish}>
            Hoàn tất lượt làm
          </button>
        )}
        <StatusAlerts error={error} success={success} />
        {deferredHistory && history.isError && (
          <div className="qx-alert error" role="alert">
            Không tải được lịch sử bài nộp: {apiError(history.error)}
            <button className="qx-btn" onClick={() => void history.refetch()}>Thử lại</button>
          </div>
        )}
        {submissionNotice}
      </RoomClosed>
    )
  }
  const visibleSubmissions = submissions.filter(
    (s) => s.userId === (attempt?.userId || user) && s.questionId === question?.id,
  )
  const answerLocked = !canWork || !question?.unlock || finishing
  const actionLocked = answerLocked || busy
  return (
    <>
      <Link className="qx-back" to={ownAccount ? '/workspace' : `/workspace/rooms/${room.id}`}>
        <Icon name="back" size={15} />
        {ownAccount ? 'Danh sách phòng' : 'Quản lý phòng'}
      </Link>
      <RoomIntro
        room={room}
        ownAccount={ownAccount}
        mode={mode}
        topic={designs[room.id]?.topic}
        progress={roomProgress}
      />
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
            <button className="qx-btn primary" disabled={!canStart} onClick={() => void join()}>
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
              disabled={busy || !historyReady}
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
          <p className="qx-muted" style={{ marginTop: 16 }}>
            {missingDatabaseMessage}
          </p>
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
      <StatusAlerts error={error} success={success} />
      {!question ? (
        <div className="qx-panel qx-empty">Chưa có câu hỏi trong phòng.</div>
      ) : (
        <div className="qx-student-grid">
          <QuestionPicker
            question={question}
            questions={questions}
            onSelect={(value) => {
              setResult(null)
              setSelected(value)
              setError('')
              setSuccess('')
            }}
          />
          <SampleDatabasePanel room={room} attempt={attempt} canWork={canWork} />
          <div>
            <AnswerEditor
              order={question.order}
              query={query}
              disabled={answerLocked}
              attemptId={attempt?.id}
              onChange={(value) => {
                setResult(null)
                setDrafts((previous) => ({ ...previous, [question.id]: value }))
                setSuccess('')
              }}
            />
            <div className="qx-student-actions">
              <button
                className="qx-btn"
                disabled={busy}
                onClick={() => setDrafts((previous) => ({ ...previous, [question.id]: '' }))}
              >
                Xóa bài nháp
              </button>
              <div>
                <button
                  className="qx-btn"
                  disabled={actionLocked || !query.trim()}
                  onClick={() => void runQuery()}
                >
                  Chạy thử SQL
                </button>
                <button
                  className="qx-btn primary"
                  disabled={actionLocked}
                  onClick={() => void submitCurrentAnswer()}
                >
                  Nộp câu trả lời
                </button>
              </div>
            </div>
            {submissionNotice}
            <SqlResult result={visibleResult} showDatabaseChanges={false} />
            <section className="qx-panel qx-student-submissions">
              <h3>Lịch sử bài nộp của sinh viên</h3>
              {deferredHistory && history.isFetching && (
                <p className="qx-muted" role="status">Đang tải lịch sử bài nộp…</p>
              )}
              {deferredHistory && history.isError ? (
                <div className="qx-alert error" role="alert">
                  {apiError(history.error)}
                  <button className="qx-btn" onClick={() => void history.refetch()}>Thử lại</button>
                </div>
              ) : historyReady && (
                <SubmissionList room={{ ...room, questions, submissions: visibleSubmissions }} />
              )}
            </section>
          </div>
        </div>
      )}
    </>
  )
}
