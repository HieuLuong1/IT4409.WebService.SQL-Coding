import { dateLabel } from '../model'
import type { Room } from '../model'
import { useWorkspace } from '@/hooks/useWorkspace'

export function RoomAttempts({ room }: { room: Room }) {
  const attempts = room.attempts || []
  const { presence = {} } = useWorkspace()
  const online = presence[room.id]
  return (
    <section className="qx-panel qx-room-attempts">
      <div className="qx-panel-heading">
        <h2>
          Lượt làm bài <small>{attempts.length}</small>
        </h2>
        <span className="qx-muted">
          {online
            ? `${online.onlineUserIds.length}/${online.studentLimit} thí sinh trực tuyến`
            : 'Đang đồng bộ hiện diện'}
        </span>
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
                <th>Kết nối</th>
                <th>Trạng thái bài làm</th>
                <th>Bắt đầu</th>
                <th>Bài nộp</th>
                <th>Nộp gần nhất</th>
              </tr>
            </thead>
            <tbody>
              {attempts.map((attempt) => (
                <tr key={attempt.id}>
                  <td>{attempt.studentName}</td>
                  <td>#{attempt.id}</td>
                  <td>
                    <span
                      className={`qx-status ${online?.onlineUserIds.includes(attempt.userId) ? 'open' : 'paused'}`}
                    >
                      {!online
                        ? 'Đang đồng bộ'
                        : online.onlineUserIds.includes(attempt.userId)
                          ? 'Trực tuyến'
                          : 'Ngoại tuyến'}
                    </span>
                  </td>
                  <td>
                    {attempt.status === 'submitted'
                      ? 'Đã kết thúc'
                      : attempt.status === 'expired'
                        ? 'Hết giờ'
                        : 'Đang làm'}
                  </td>
                  <td>{dateLabel(attempt.startedAt)}</td>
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
