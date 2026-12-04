import { useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { Empty, Input, Select, Tag } from 'antd'
import { useWorkspace } from '@/hooks/useWorkspace'
import type { Room, RoomAttempt } from '@/features/rooms/model'
import { dateLabel } from '@/features/rooms/model'
import { AnswerDetail } from './AnswerDetail'
import { assessAnswer } from './grading'
import './teaching.css'

export function RoomConsole({ room, view }: { room: Room; view: string }) {
  const { presence } = useWorkspace()
  const [search, setSearch] = useState('')
  const [filter, setFilter] = useState('all')
  const [params] = useSearchParams()
  const [selectedId, setSelectedId] = useState(params.get('attempt') || '')
  const [questionId, setQuestionId] = useState<string | null>(null)
  const attempts = room.attempts || []
  const online = presence?.[room.id]
  const latest = (attempt: RoomAttempt) => {
    const answers = new Map<string, Room['submissions'][number]>()
    room.submissions
      .filter((s) => s.attemptId === attempt.id)
      .sort(
        (a, b) =>
          new Date(a.createdAt).getTime() - new Date(b.createdAt).getTime() ||
          a.id.localeCompare(b.id, undefined, { numeric: true }),
      )
      .forEach((s) => answers.set(s.questionId, s))
    return answers
  }
  const complete = (attempt: RoomAttempt) =>
    room.questions.length > 0 &&
    room.questions.every((q) => assessAnswer(q, latest(attempt).get(q.id)).score != null)
  const visible = attempts.filter(
    (a) =>
      `${a.studentName} ${a.userId} ${a.id}`.toLowerCase().includes(search.toLowerCase()) &&
      (filter === 'all' ||
        (filter === 'submitted'
          ? a.status === 'submitted'
          : filter === 'graded'
            ? complete(a)
            : a.status !== 'submitted' && a.status !== 'expired')),
  )
  const selected = visible.find((a) => a.id === selectedId) || visible[0]
  const questions = [...room.questions].sort((a, b) => a.order - b.order)
  const question = questions.find((q) => q.id === questionId) || null
  const answer = selected && question ? latest(selected).get(question.id) : undefined
  const max = room.questions.reduce((total, q) => total + Number(q.points), 0)
  return (
    <section className="teacher-page">
      <div className="teacher-metrics">
        {[
          ['Lượt làm', attempts.length],
          ['Đang trực tuyến', online ? online.onlineUserIds.length : '—'],
          ['Đã nộp toàn bộ', attempts.filter((a) => a.status === 'submitted').length],
          ['Đã chấm đủ', attempts.filter(complete).length],
        ].map(([label, value]) => (
          <div className="qx-panel" key={label}>
            <span>{label}</span>
            <strong>{value}</strong>
          </div>
        ))}
      </div>
      <section className="qx-panel">
        <div className="teacher-heading">
          <div>
            <h2>
              {view === 'monitor'
                ? 'Theo dõi sinh viên'
                : view === 'results'
                  ? 'Kết quả thi'
                  : 'Bài làm & đáp án sinh viên'}
            </h2>
          </div>
          <Link className="qx-btn" to={`/workspace/rooms/${room.id}/statistics`}>
            Thống kê phòng
          </Link>
        </div>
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
              { value: 'graded', label: 'Đã chấm đủ' },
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
                    Lượt #{a.id} · {latest(a).size}/{questions.length} câu đã nộp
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
                      const assessment = assessAnswer(q, item)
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
              <AnswerDetail
                question={question}
                answer={answer}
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
                  <th>{view === 'monitor' ? 'Kết nối' : 'Chấm điểm'}</th>
                  <th>Trạng thái</th>
                  <th>Câu đã nộp</th>
                  <th>{view === 'monitor' ? 'Bắt đầu' : 'Điểm'}</th>
                  <th>Bài làm</th>
                </tr>
              </thead>
              <tbody>
                {visible.map((a) => {
                  const answers = latest(a)
                  const count = questions.filter((q) => answers.has(q.id)).length
                  const graded = questions.filter(
                    (q) => assessAnswer(q, answers.get(q.id)).score != null,
                  ).length
                  const score = questions.reduce(
                    (sum, q) => sum + Number(assessAnswer(q, answers.get(q.id)).score ?? 0),
                    0,
                  )
                  return (
                    <tr key={a.id}>
                      <td>
                        <strong>{a.studentName}</strong>
                        <small className="teacher-muted">Lượt #{a.id}</small>
                      </td>
                      <td>
                        {view === 'monitor' ? (
                          <Tag
                            color={online?.onlineUserIds.includes(a.userId) ? 'green' : undefined}
                          >
                            {!online
                              ? 'Chưa đồng bộ'
                              : online.onlineUserIds.includes(a.userId)
                                ? 'Trực tuyến'
                                : 'Ngoại tuyến'}
                          </Tag>
                        ) : (
                          `${graded}/${questions.length} câu`
                        )}
                      </td>
                      <td>
                        {a.status === 'submitted'
                          ? 'Đã nộp toàn bộ'
                          : a.status === 'expired'
                            ? 'Hết giờ'
                            : 'Đang làm'}
                      </td>
                      <td>
                        {count}/{questions.length}
                      </td>
                      <td className="teacher-nowrap">
                        {view === 'monitor' ? (
                          dateLabel(a.startedAt)
                        ) : graded ? (
                          <>
                            {score}/{max}
                            <small className="teacher-muted">
                              {complete(a) ? 'Đã chấm đủ' : 'Điểm tạm tính'}
                            </small>
                          </>
                        ) : (
                          'Chưa chấm'
                        )}
                      </td>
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
