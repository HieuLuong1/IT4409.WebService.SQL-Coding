import type { Room } from '../model'
import { dateLabel, questionTitle } from '../model'
export function SubmissionList({ room }: { room: Room }) {
  if (!room.submissions.length) return <div className="qx-empty compact">Chưa có bài nộp.</div>
  return (
    <div className="qx-table-scroll">
      <table className="qx-table">
        <thead>
          <tr>
            <th>Sinh viên</th>
            <th>Câu hỏi</th>
            <th>SQL đã nộp</th>
            <th>Thời điểm</th>
            <th>Kết quả</th>
          </tr>
        </thead>
        <tbody>
          {[...room.submissions].reverse().map((s) => (
            <tr key={s.id}>
              <td>
                {s.studentName}
                <small style={{ display: 'block' }}>Lượt #{s.attemptId}</small>
              </td>
              <td>
                {room.questions.find((q) => q.id === s.questionId)
                  ? questionTitle(room.questions.find((q) => q.id === s.questionId)!)
                  : 'Câu hỏi đã xóa'}
              </td>
              <td>
                <code className="qx-submission-query">{s.query}</code>
              </td>
              <td>{dateLabel(s.createdAt)}</td>
              <td>
                <span
                  className={`qx-status ${s.correct === null ? 'paused' : s.correct ? 'open' : 'closed'}`}
                >
                  {s.correct === null ? 'Chưa chấm' : s.correct ? 'Đúng' : 'Sai'}
                  {s.score !== null ? ` · ${s.score} điểm` : ''}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
