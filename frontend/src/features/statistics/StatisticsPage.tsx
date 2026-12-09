import { useEffect, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useParams } from 'react-router'
import { Icon } from '@/components/queryx/Icon'
import { useWorkspace } from '@/hooks/useWorkspace'
import { apiError, dateLabel, roomMode } from '@/features/rooms/model'
import { statisticsApi } from './api'
import './statistics.css'

const activityLabels: Record<string, string> = {
  room_created: 'Tạo phòng',
  room_joined: 'Tham gia phòng',
  attempt_started: 'Bắt đầu bài làm',
  attempt_finished: 'Kết thúc bài làm',
  submission_created: 'Nộp câu trả lời',
}
const statusLabels: Record<string, string> = {
  in_progress: 'Đang làm',
  submitted: 'Đã kết thúc',
  expired: 'Hết giờ',
}
const gradeLabels: Record<string, string> = {
  unverified: 'Chưa xác nhận bộ đề',
  graded: 'Đã chấm đủ',
  partial: 'Điểm tạm tính',
  pending: 'Chờ chấm',
  empty: 'Chưa nộp câu trả lời',
}
const gradeProofLabels = {
  none: 'Chưa có giao dịch',
  pending: 'Chờ ghi Sepolia',
  confirmed: 'Đã ghi Sepolia',
  failed: 'Giao dịch Sepolia lỗi',
}
const scoreLabel = (score: number | null | undefined) =>
  score == null ? '—' : Number(score).toFixed(2)

function Pagination({
  page,
  total,
  size,
  onChange,
}: {
  page: number
  total: number
  size: number
  onChange: (page: number) => void
}) {
  const pages = Math.max(1, Math.ceil(total / size))
  return (
    <div className="qx-pagination">
      <span>
        {total} bản ghi · Trang {page}/{pages}
      </span>
      <div>
        <button className="qx-btn" disabled={page <= 1} onClick={() => onChange(page - 1)}>
          Trước
        </button>
        <button className="qx-btn" disabled={page >= pages} onClick={() => onChange(page + 1)}>
          Sau
        </button>
      </div>
    </div>
  )
}

export function StatisticsPage({ embedded = false }: { embedded?: boolean }) {
  const { rooms, realtimeVersion = 0 } = useWorkspace()
  const { id: roomId = '' } = useParams()
  const room = rooms.find((item) => item.id === roomId)
  const isPractice = room ? roomMode(room) === 'practice' : false
  const [page, setPage] = useState(1)
  const [search, setSearch] = useState('')
  const [filter, setFilter] = useState('all')
  const [activityPage, setActivityPage] = useState(1)
  const client = useQueryClient()
  const updateTimer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)
  const scores = useQuery({
    queryKey: ['workspace-statistics', 'scores', roomId, page, search, filter],
    queryFn: () => statisticsApi.scores(roomId, page, search, filter),
    refetchInterval: 30_000,
    enabled: Boolean(roomId),
  })
  const activities = useQuery({
    queryKey: ['workspace-statistics', 'activities', roomId, activityPage],
    queryFn: () => statisticsApi.activities(roomId, activityPage),
    refetchInterval: 30_000,
    enabled: Boolean(roomId),
  })
  const metrics = useQuery({
    queryKey: ['workspace-statistics', 'metrics'],
    queryFn: statisticsApi.metrics,
    refetchInterval: 15_000,
  })
  useEffect(() => {
    if (!updateTimer.current)
      updateTimer.current = setTimeout(() => {
        updateTimer.current = undefined
        void client.invalidateQueries({ queryKey: ['workspace-statistics'] })
      }, 500)
  }, [realtimeVersion, client])
  useEffect(() => () => clearTimeout(updateTimer.current), [])
  const summary = scores.data?.summary
  const online = roomId
    ? (metrics.data?.rooms.find((r) => r.roomId === roomId)?.onlineUserIds.length ?? 0)
    : metrics.data?.onlineStudents
  const error = scores.error || activities.error || metrics.error
  const bars = scores.data?.distribution || []
  const maximum = Math.max(1, ...bars.map((bar) => bar.count))
  return (
    <div className="qx-statistics-page">
      {!embedded && (
        <Link className="qx-back" to={`/workspace/rooms/${roomId}?view=results`}>
          ← Về phòng
        </Link>
      )}
      <div className="qx-page-heading">
        {!embedded && (
          <div>
            {
              <div className="qx-breadcrumb">
                <b>QUERYX</b>
                <span>/</span>
                {room?.name || 'Phòng thi'}
              </div>
            }
          </div>
        )}
        <div className="qx-statistics-filter">
          <button
            className="qx-btn"
            disabled={scores.isFetching || activities.isFetching || metrics.isFetching}
            onClick={() => void client.invalidateQueries({ queryKey: ['workspace-statistics'] })}
          >
            Làm mới
          </button>
        </div>
      </div>
      {error && (
        <div className="qx-alert error" role="alert">
          {apiError(error)}
        </div>
      )}
      <div className="qx-stats">
        {[
          {
            label: isPractice ? 'SINH VIÊN THAM GIA' : 'THÍ SINH THAM GIA',
            value: summary?.students,
            note: `${summary?.attempts ?? 0} lượt làm`,
            icon: 'users',
          },
          {
            label: 'ĐANG TRỰC TUYẾN',
            value: online,
            note: '',
            icon: 'activity',
          },
          {
            label: isPractice ? 'TỔNG LƯỢT LUYỆN TẬP' : 'ĐIỂM TRUNG BÌNH / 10',
            value: isPractice ? summary?.attempts : scoreLabel(summary?.average_score),
            note: isPractice
              ? `${summary?.in_progress ?? 0} lượt đang làm`
              : `${summary?.fully_graded ?? 0} bài đã chấm xong`,
            icon: 'chart',
          },
          {
            label: isPractice ? 'LƯỢT ĐÃ KẾT THÚC' : 'CÂU TRẢ LỜI ĐÃ NỘP',
            value: isPractice
              ? (summary?.finished ?? 0) + (summary?.expired ?? 0)
              : summary?.submissions,
            note: isPractice
              ? `${summary?.submissions ?? 0} lần nộp câu trả lời`
              : `${summary?.awaiting_grading ?? 0} bài đang chờ chấm`,
            icon: 'exam',
          },
        ].map((item) => (
          <div className="qx-stat" key={item.label}>
            <div>
              <span>{item.label}</span>
              <strong>{item.value ?? '—'}</strong>
              {item.note && <small>{item.note}</small>}
            </div>
            <span className="qx-stat-icon">
              <Icon name={item.icon} size={24} />
            </span>
          </div>
        ))}
      </div>
      {!isPractice && (
        <div className="qx-analytics-grid">
          <section className="qx-panel">
            <div className="qx-panel-heading">
              <h2>
                <Icon name="chart" />
                Phân bố điểm
              </h2>
              <span
                className="qx-muted"
                title="Chỉ tính bài đã kết thúc và chấm xong; câu không trả lời tính 0"
              >
                Thang 10 · Đã nộp và chấm xong
              </span>
            </div>
            {summary && !bars.some((bar) => bar.count > 0) && (
              <p className="qx-muted">Chưa có bài đã kết thúc và chấm xong để thống kê điểm.</p>
            )}
            <div
              className="qx-score-chart"
              role="img"
              aria-label={`Phân bố điểm: ${bars.map((b) => `${b.label}: ${b.count} lượt`).join(', ')}`}
            >
              {bars.map((bar) => (
                <div className="qx-score-column" key={bar.label}>
                  <strong>{bar.count}</strong>
                  <div>
                    <span style={{ height: `${(bar.count / maximum) * 100}%` }} />
                  </div>
                  <small>{bar.label}</small>
                </div>
              ))}
            </div>
            <div className="qx-score-summary">
              <span>
                Cao nhất <b>{scoreLabel(summary?.highest_score)} / 10</b>
              </span>
              <span>
                Đạt từ 5/10 <b>{summary?.passed ?? 0} lượt</b>
              </span>
              <span>
                Đã kết thúc <b>{summary?.finished ?? 0}</b>
              </span>
              <span>
                Hết giờ <b>{summary?.expired ?? 0}</b>
              </span>
            </div>
          </section>
        </div>
      )}
      <section className="qx-panel qx-results-panel">
        <div className="qx-panel-heading">
          <h2>
            <Icon name="exam" />
            {isPractice ? 'Các lượt luyện tập' : 'Bảng điểm thí sinh'}
          </h2>
          <span className="qx-muted">
            {summary?.fully_graded ?? 0} đã chấm đủ · {summary?.in_progress ?? 0} đang làm
          </span>
        </div>
        <div className="room-results-filters">
          <label>
            Tìm sinh viên / lượt làm
            <input
              type="search"
              placeholder="Họ tên, tài khoản hoặc mã lượt…"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value)
                setPage(1)
              }}
            />
          </label>
          <label>
            Trạng thái
            <select
              value={filter}
              onChange={(e) => {
                setFilter(e.target.value)
                setPage(1)
              }}
            >
              <option value="all">Tất cả lượt làm</option>
              <option value="in_progress">Đang làm</option>
              <option value="submitted">Đã nộp toàn bộ</option>
              <option value="expired">Hết giờ</option>
              <option value="graded">Đã chấm đủ</option>
              <option value="awaiting">Chờ chấm / chấm một phần</option>
            </select>
          </label>
          <span>{scores.data?.total ?? 0} lượt phù hợp</span>
        </div>
        {scores.isPending ? (
          <div className="qx-empty compact" role="status">
            Đang tải bảng điểm…
          </div>
        ) : !scores.data?.entries.length ? (
          <div className="qx-empty compact">Không có lượt làm phù hợp.</div>
        ) : (
          <div className="qx-attempts-scroll">
            <table className="qx-attempts-table">
              <thead>
                <tr>
                  <th>Sinh viên</th>
                  <th>Phòng / Lượt</th>
                  <th>Trạng thái</th>
                  <th>Đã chấm</th>
                  <th>Điểm</th>
                  {!isPractice && <th>Thang 10 / Hạng</th>}
                  <th>Câu đã nộp</th>
                  <th>Bài làm</th>
                </tr>
              </thead>
              <tbody>
                {scores.data.entries.map((entry) => (
                  <tr key={entry.attemptId}>
                    <td>
                      <strong>{entry.studentName}</strong>
                      <small className="qx-cell-note">{entry.username}</small>
                    </td>
                    <td>
                      <Link
                        to={`/workspace/rooms/${entry.roomId}?view=answers&attempt=${entry.attemptId}`}
                      >
                        {entry.roomName}
                      </Link>
                      <small className="qx-cell-note">
                        Lượt #{entry.attemptId} · {dateLabel(entry.startedAt)}
                      </small>
                    </td>
                    <td>
                      <span
                        className={`qx-status ${entry.status === 'in_progress' ? 'open' : 'closed'}`}
                      >
                        {statusLabels[entry.status] || entry.status}
                      </span>
                    </td>
                    <td>
                      {entry.completed && entry.gradeStatus === 'graded'
                        ? entry.questionCount
                        : entry.gradedQuestions}
                      /{entry.questionCount}
                      <small className="qx-cell-note">
                        {entry.completed && entry.gradeStatus === 'graded'
                          ? 'Đã chấm xong'
                          : gradeLabels[entry.gradeStatus]}
                      </small>
                    </td>
                    <td>
                      {entry.score === null
                        ? 'Chờ chấm'
                        : `${scoreLabel(entry.score)} / ${entry.maxScore}`}
                      {entry.isExam && entry.completed && (
                        <small className="qx-cell-note">
                          {entry.gradeProof?.transactionHash ? (
                            <a
                              href={`https://sepolia.etherscan.io/tx/${entry.gradeProof.transactionHash}`}
                              target="_blank"
                              rel="noreferrer"
                              title={`SHA-256 ${entry.gradeProof.gradeHash}`}
                            >
                              Xem giao dịch
                            </a>
                          ) : (
                            gradeProofLabels[entry.gradeProof?.status ?? 'none']
                          )}
                        </small>
                      )}
                    </td>
                    {!isPractice && (
                      <td>
                        {entry.gradeStatus === 'graded'
                          ? `${scoreLabel(entry.scoreOutOf10)} · ${entry.rank ? `#${entry.rank}` : '—'}`
                          : '—'}
                      </td>
                    )}
                    <td>
                      {entry.answeredQuestions}/{entry.questionCount}
                      <small className="qx-cell-note">
                        {entry.submissionCount} lần nộp
                        {entry.completed && entry.unansweredQuestions
                          ? ` · ${entry.unansweredQuestions} câu bỏ trống`
                          : ''}
                      </small>
                    </td>
                    <td>
                      <Link
                        className="qx-btn"
                        to={`/workspace/rooms/${entry.roomId}?view=answers&attempt=${entry.attemptId}`}
                      >
                        Xem bài làm
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <Pagination page={page} total={scores.data?.total ?? 0} size={25} onChange={setPage} />
      </section>
      <section className="qx-panel qx-activity-panel">
        <div className="qx-panel-heading">
          <h2>
            <Icon name="clock" />
            Hoạt động trong phòng
          </h2>
        </div>
        {activities.isPending ? (
          <div className="qx-empty compact" role="status">
            Đang tải hoạt động…
          </div>
        ) : !activities.data?.items.length ? (
          <div className="qx-empty compact">Chưa có hoạt động trong phạm vi này.</div>
        ) : (
          <ol className="qx-activity-list">
            {activities.data.items.map((item) => (
              <li key={item.id}>
                <span className="qx-activity-icon">
                  <Icon
                    name={
                      item.type === 'submission_created'
                        ? 'exam'
                        : item.type === 'room_created'
                          ? 'room'
                          : 'user'
                    }
                    size={18}
                  />
                </span>
                <div>
                  <strong>{activityLabels[item.type] || item.type}</strong>
                  <p>
                    {item.actor && `${item.actor} · `}
                    <Link to={`/workspace/rooms/${item.roomId}`}>{item.roomName}</Link>
                    {item.detail && ` · ${item.detail}`}
                  </p>
                </div>
                <time dateTime={item.occurredAt}>{dateLabel(item.occurredAt)}</time>
              </li>
            ))}
          </ol>
        )}
        <Pagination
          page={activityPage}
          total={activities.data?.total ?? 0}
          size={15}
          onChange={setActivityPage}
        />
      </section>
    </div>
  )
}
