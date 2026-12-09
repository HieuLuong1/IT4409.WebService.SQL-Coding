import { useState } from 'react'
import type { Room } from '../model'
import { dateLabel, questionTitle } from '../model'
import { AnswerDetail } from '@/features/teaching/AnswerDetail'
import { assessAnswer } from '@/features/teaching/grading'

export function SubmissionList({ room, canReview = false }: { room: Room; canReview?: boolean }) {
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const selected = room.submissions.find((s) => s.id === selectedId)
  const question = room.questions.find((q) => q.id === selected?.questionId) || null
  if (!room.submissions.length) return <div className="qx-empty compact">Chưa có bài nộp.</div>
  return (
    <>
      <div className="qx-table-scroll">
        <table className="qx-table teacher-submissions-table">
          <thead>
            <tr>
              <th>Sinh viên</th>
              <th>Câu hỏi</th>
              <th>SQL đã nộp</th>
              <th>Thời điểm</th>
              <th>Kết quả</th>
              {canReview && <th>Thao tác</th>}
            </tr>
          </thead>
          <tbody>
            {[...room.submissions].reverse().map((s) => {
              const q = room.questions.find((item) => item.id === s.questionId)
              const assessment = q ? assessAnswer(q, s) : null
              const score = assessment ? assessment.score : s.score
              const correct = s.correct ?? (score != null && score > 0)
              return (
                <tr key={s.id}>
                  <td>
                    {s.studentName}
                    <small>Lượt #{s.attemptId}</small>
                  </td>
                  <td>{q ? questionTitle(q) : 'Câu hỏi đã xóa'}</td>
                  <td>
                    <code className="qx-submission-query">{s.query}</code>
                  </td>
                  <td className="teacher-nowrap">{dateLabel(s.createdAt)}</td>
                  <td>
                    <span
                      className={`qx-status ${score == null ? 'paused' : correct ? 'open' : 'closed'}`}
                    >
                      {assessment?.label || (score == null ? 'Chưa chấm' : 'Đã chấm')}
                      {score != null ? ` · ${score} điểm` : ''}
                    </span>
                  </td>
                  {canReview && (
                    <td>
                      <button className="qx-btn" disabled={!q} onClick={() => setSelectedId(s.id)}>
                        Xem chi tiết
                      </button>
                    </td>
                  )}
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      {canReview && (
        <AnswerDetail question={question} answer={selected} onClose={() => setSelectedId(null)} />
      )}
    </>
  )
}
