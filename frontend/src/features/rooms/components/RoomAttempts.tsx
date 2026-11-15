import { dateLabel } from '../model'
import type { Room } from '../model'

export function RoomAttempts({ room }: { room: Room }) {
  const attempts = room.attempts || []
  return (
    <section className="qx-panel qx-room-attempts">
      <div className="qx-panel-heading">
        <h2>
          Lượt làm bài <small>{attempts.length}</small>
        </h2>
        <span className="qx-muted">Cập nhật khi sinh viên vào phòng hoặc nộp câu trả lời</span>
      </div>
      {!attempts.length ? (
        <div className="qx-empty compact">Chưa có lượt làm bài trong phòng.</div>
      ) : (
        <div className="qx-attempts-scroll">
          <table className="qx-attempts-table">
            <thead>
              <tr>
                <th>Sinh viên</th>
                <th>Lượt làm</th>
                <th>Bắt đầu</th>
                <th>Trạng thái</th>
                <th>Bài nộp</th>
                <th>Nộp gần nhất</th>
              </tr>
            </thead>
            <tbody>
              {attempts.map((attempt) => (
                <tr key={attempt.id}>
                  <td>{attempt.studentName}</td>
                  <td>#{attempt.id}</td>
                  <td>{dateLabel(attempt.startedAt)}</td>
                  <td>
                    {attempt.status === 'submitted'
                      ? 'Đã nộp toàn bộ'
                      : attempt.status === 'expired'
                        ? 'Hết giờ'
                        : 'Đang làm'}
                    {attempt.endedAt && <small> · {dateLabel(attempt.endedAt)}</small>}
                  </td>
                  <td>{attempt.submissionCount || 'Chưa nộp'}</td>
                  <td>{attempt.lastSubmittedAt ? dateLabel(attempt.lastSubmittedAt) : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
