import { useState } from 'react'
import type { Room } from '../model'
import { apiError, dateLabel, questionTitle, workspaceApi } from '../model'
export function SubmissionList({ room, onGraded }: { room: Room; onGraded?: () => Promise<void> }) {
  const [editing, setEditing] = useState('')
  const [score, setScore] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  if (!room.submissions.length) return <div className="qx-empty compact">Chưa có bài nộp.</div>
  return (
    <div className="qx-table-scroll">
      {error && (
        <div className="qx-alert error" role="alert">
          {error}
        </div>
      )}
      <table className="qx-table">
        <thead>
          <tr>
            <th>Sinh viên</th>
            <th>Câu hỏi</th>
            <th>SQL đã nộp</th>
            <th>Thời điểm</th>
            <th>Kết quả</th>
            {onGraded && <th>Chấm điểm</th>}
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
                  className={`qx-status ${s.score === null ? 'paused' : s.correct ? 'open' : 'closed'}`}
                >
                  {s.score === null
                    ? 'Chưa chấm'
                    : s.correct
                      ? 'Đạt điểm tối đa'
                      : Number(s.score) > 0
                        ? 'Đạt một phần'
                        : 'Chưa đạt'}
                  {s.score !== null ? ` · ${s.score} điểm` : ''}
                </span>
              </td>
              {onGraded && (
                <td>
                  {editing === s.id ? (
                    <form
                      className="qx-grade-form"
                      onSubmit={(event) => {
                        event.preventDefault()
                        const value = Number(score)
                        const max = Number(
                          room.questions.find((q) => q.id === s.questionId)?.points ?? 0,
                        )
                        if (
                          score.trim() === '' ||
                          !Number.isFinite(value) ||
                          value < 0 ||
                          value > max
                        ) {
                          setError(`Điểm phải từ 0 đến ${max}.`)
                          return
                        }
                        setBusy(true)
                        setError('')
                        void workspaceApi
                          .grade(s.id, value)
                          .then(async () => {
                            setEditing('')
                            await onGraded()
                          })
                          .catch((error) => setError(apiError(error)))
                          .finally(() => setBusy(false))
                      }}
                    >
                      <input
                        type="number"
                        aria-label={`Điểm bài nộp ${s.id}`}
                        min={0}
                        max={room.questions.find((q) => q.id === s.questionId)?.points ?? 0}
                        step="0.01"
                        value={score}
                        onChange={(event) => setScore(event.target.value)}
                        disabled={busy}
                        required
                      />
                      <button className="qx-btn primary" type="submit" disabled={busy}>
                        Lưu
                      </button>
                      <button
                        className="qx-btn"
                        type="button"
                        disabled={busy}
                        onClick={() => {
                          setEditing('')
                          setError('')
                        }}
                      >
                        Hủy
                      </button>
                    </form>
                  ) : (
                    <button
                      className="qx-btn"
                      onClick={() => {
                        setEditing(s.id)
                        setScore(s.score === null ? '' : String(s.score))
                        setError('')
                      }}
                    >
                      {s.score === null ? 'Chấm điểm' : 'Sửa điểm'}
                    </button>
                  )}
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
