import { SubmissionList } from '@/features/rooms/components/SubmissionList'
import { useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { Empty, Input, Select, Tag } from 'antd'
import { workspaceApi } from '@/features/workspace/api'
import { useWorkspace } from '@/features/workspace/useWorkspace'
import type { Room, RoomAttempt, Submission } from '@/features/workspace/types'
import { dateLabel } from '@/features/workspace/helpers'
import { AnswerDetail } from './AnswerDetail'
import { assessAnswer } from './grading'
import './teaching.css'

export function RoomConsole({ room, view }: { room: Room; view: 'monitor' | 'answers' }) {
  const { presence } = useWorkspace()
  const [search, setSearch] = useState('')
  const [filter, setFilter] = useState('all')
  const [params] = useSearchParams()
  const [selectedId, setSelectedId] = useState(params.get('attempt') || '')
  const [historyAttemptId, setHistoryAttemptId] = useState('')
  const [historyItems, setHistoryItems] = useState<Record<string, Submission[]>>({})
  const [loadingHistory, setLoadingHistory] = useState(false)
  const [questionId, setQuestionId] = useState<string | null>(null)
  const attempts = room.attempts || []
  const online = presence?.[room.id]
  const latestByAttempt = useMemo(() => {
    const grouped = new Map<string, Map<string, Room['submissions'][number]>>()
    const sorted = [...room.submissions].sort(
      (a, b) =>
        new Date(a.createdAt).getTime() - new Date(b.createdAt).getTime() ||
        a.id.localeCompare(b.id, undefined, { numeric: true }),
    )
    for (const s of sorted) {
      let byQ = grouped.get(s.attemptId)
      if (!byQ) {
        byQ = new Map()
        grouped.set(s.attemptId, byQ)
      }
      byQ.set(s.questionId, s)
    }
    return grouped
  }, [room.submissions])
  const latest = (attempt: RoomAttempt) => latestByAttempt.get(attempt.id) ?? new Map()
  const complete = (attempt: RoomAttempt) =>
    (attempt.questions ?? room.questions).length > 0 &&
    (attempt.questions ?? room.questions).every(
      (q) => assessAnswer(q, latest(attempt).get(q.id), Boolean(attempt.endedAt)).score != null,
    )
  const visible = attempts.filter(
    (a) =>
      `${a.studentName} ${a.userId} ${a.id}`.toLowerCase().includes(search.toLowerCase()) &&
      (filter === 'all' ||
        (filter === 'submitted'
          ? a.status === 'submitted'
          : filter === 'graded'
            ? complete(a)
            : filter === 'expired'
              ? a.status === 'expired'
              : filter === 'awaiting'
                ? !complete(a) && latest(a).size > 0
                : a.status !== 'submitted' && a.status !== 'expired')),
  )
  const selected = visible.find((a) => a.id === selectedId) || visible[0]
  const questions = [...(selected?.questions ?? room.questions)].sort((a, b) => a.order - b.order)
  const question = questions.find((q) => q.id === questionId) || null
  const answer = selected && question ? latest(selected).get(question.id) : undefined
  return (
    <section className="teacher-page">
      {view === 'monitor' && (
        <div className="teacher-metrics">
          {[
            ['Lượt làm', attempts.length],
            ['Đang trực tuyến', online ? online.onlineUserIds.length : '—'],
            ['Đã nộp toàn bộ', attempts.filter((a) => a.status === 'submitted').length],
            [
              'Đang làm',
              attempts.filter((a) => a.status !== 'submitted' && a.status !== 'expired').length,
            ],
            ['Hết giờ', attempts.filter((a) => a.status === 'expired').length],
          ].map(([label, value]) => (
            <div className="qx-panel" key={label}>
              <span>{label}</span>
              <strong>{value}</strong>
            </div>
          ))}
        </div>
      )}
      <section className="qx-panel">
        {view === 'monitor' && (
          <div className="teacher-heading">
            <h2>Theo dõi sinh viên</h2>
          </div>
        )}
        <div className="teacher-filters">
          <Input
            aria-label="Tìm sinh viên trong phòng"
            placeholder="Tìm sinh viên hoặc mã lượt làm…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          <Select
            aria-label="Lọc lượt làm"
            value={filter}
            onChange={setFilter}
            options={[
              { value: 'all', label: 'Tất cả lượt làm' },
              { value: 'active', label: 'Đang làm / chưa kết thúc' },
              { value: 'submitted', label: 'Đã nộp toàn bộ' },
              { value: 'expired', label: 'Hết giờ' },
              ...(view === 'answers'
                ? [
                    { value: 'graded', label: 'Đã chấm đủ' },
                    { value: 'awaiting', label: 'Chờ chấm / chấm một phần' },
                  ]
                : []),
            ]}
          />
        </div>
        {!attempts.length ? (
          <Empty description="Chưa có dữ liệu bài làm" />
        ) : !visible.length ? (
          <Empty description="Không tìm thấy lượt làm phù hợp." />
        ) : view === 'answers' ? (
          <div className="teacher-answer-layout">
            <aside className="teacher-students" aria-label="Chọn lượt làm">
              {visible.map((a) => (
                <button
                  key={a.id}
                  className={selected?.id === a.id ? 'selected' : ''}
                  onClick={() => setSelectedId(a.id)}
                >
                  <strong>{a.studentName}</strong>
                  <small>
                    Lượt #{a.id} · {latest(a).size}/{(a.questions ?? room.questions).length} câu đã
                    nộp
                  </small>
                </button>
              ))}
            </aside>
            <div className="teacher-answer-detail">
              <h3>
                {selected?.studentName} · Lượt #{selected?.id}
              </h3>
              <div className="qx-table-scroll">
                <table className="qx-table teacher-answers-table">
                  <thead>
                    <tr>
                      <th>Câu hỏi</th>
                      <th>Trạng thái</th>
                      <th>Điểm</th>
                      <th>Thao tác</th>
                    </tr>
                  </thead>
                  <tbody>
                    {questions.map((q) => {
                      const item = selected ? latest(selected).get(q.id) : undefined
                      const assessment = assessAnswer(q, item, Boolean(selected?.endedAt))
                      return (
                        <tr key={q.id}>
                          <td>
                            <strong>Câu {q.order}</strong>
                            <span className="teacher-question-preview">{q.content}</span>
                          </td>
                          <td>
                            <Tag
                              color={
                                assessment.correct === true
                                  ? 'green'
                                  : assessment.correct === false
                                    ? 'red'
                                    : undefined
                              }
                            >
                              {assessment.label}
                            </Tag>
                          </td>
                          <td className="teacher-nowrap">
                            {assessment.score == null ? '—' : `${assessment.score}/${q.points}`}
                          </td>
                          <td>
                            <button className="qx-btn" onClick={() => setQuestionId(q.id)}>
                              Xem chi tiết
                            </button>
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
              {!questions.length && <Empty description="Chưa có câu hỏi" />}
              <details
                className="teacher-submission-history"
                key={selected?.id}
                onToggle={(event) => {
                  const open = event.currentTarget.open
                  const nextId = open ? selected?.id || '' : ''
                  setHistoryAttemptId(nextId)
                  if (open && selected && !historyItems[selected.id]) {
                    setLoadingHistory(true)
                    void workspaceApi
                      .attemptSubmissions({
                        id: selected.id,
                        roomId: room.id,
                        userId: selected.userId,
                        databaseId: selected.databaseId || '',
                        status: selected.status === 'submitted' || selected.status === 'expired' ? 'finished' : 'active',
                        startedAt: selected.startedAt,
                      })
                      .then((items) =>
                        setHistoryItems((prev) => ({ ...prev, [selected.id]: items })),
                      )
                      .finally(() => setLoadingHistory(false))
                  }
                }}
              >
                <summary>
                  Lịch sử nộp câu trả lời · {selected?.submissionCount ?? 0} lần nộp
                </summary>
                {historyAttemptId === selected?.id && (
                  loadingHistory && !historyItems[selected.id] ? (
                    <p className="teacher-muted">Đang tải lịch sử nộp bài…</p>
                  ) : (
                    <SubmissionList
                      room={{
                        ...room,
                        questions,
                        submissions:
                          historyItems[selected.id] ??
                          room.submissions.filter((s) => s.attemptId === selected?.id),
                      }}
                      canReview
                    />
                  )
                )}
              </details>
              <AnswerDetail
                key={`${selected?.id}:${question?.id}`}
                question={question}
                answer={answer}
                finalized={Boolean(selected?.endedAt)}
                studentName={selected?.studentName}
                onClose={() => setQuestionId(null)}
              />
            </div>
          </div>
        ) : (
          <div className="qx-table-scroll">
            <table className="qx-table teacher-attempts-table">
              <thead>
                <tr>
                  <th>Sinh viên / lượt làm</th>
                  <th>Kết nối</th>
                  <th>Trạng thái</th>
                  <th>Câu đã nộp</th>
                  <th>Bắt đầu</th>
                  {view === 'monitor' && (
                    <>
                      <th>Hạn làm bài</th>
                      <th>Nộp gần nhất</th>
                    </>
                  )}
                  <th>Bài làm</th>
                </tr>
              </thead>
              <tbody>
                {visible.map((a) => {
                  const answers = latest(a)
                  const count = (a.questions ?? room.questions).filter((q) =>
                    answers.has(q.id),
                  ).length
                  return (
                    <tr key={a.id}>
                      <td>
                        <strong>{a.studentName}</strong>
                        <small className="teacher-muted">Lượt #{a.id}</small>
                      </td>
                      <td>
                        <Tag color={online?.onlineUserIds.includes(a.userId) ? 'green' : undefined}>
                          {!online
                            ? 'Chưa đồng bộ'
                            : online.onlineUserIds.includes(a.userId)
                              ? 'Trực tuyến'
                              : 'Ngoại tuyến'}
                        </Tag>
                      </td>
                      <td>
                        {a.status === 'submitted'
                          ? 'Đã nộp toàn bộ'
                          : a.status === 'expired'
                            ? 'Hết giờ'
                            : 'Đang làm'}
                      </td>
                      <td>
                        {count}/{(a.questions ?? room.questions).length}
                      </td>
                      <td className="teacher-nowrap">{dateLabel(a.startedAt)}</td>
                      {view === 'monitor' && (
                        <>
                          <td>
                            {a.endsAt ? dateLabel(a.endsAt) : 'Không giới hạn'}
                            {a.endedAt && (
                              <small className="teacher-muted">
                                Kết thúc: {dateLabel(a.endedAt)}
                              </small>
                            )}
                          </td>
                          <td>{a.lastSubmittedAt ? dateLabel(a.lastSubmittedAt) : 'Chưa nộp'}</td>
                        </>
                      )}
                      <td>
                        <Link to={`/workspace/rooms/${room.id}?view=answers&attempt=${a.id}`}>
                          Xem bài làm
                        </Link>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </section>
  )
}
