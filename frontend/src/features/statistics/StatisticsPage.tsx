import { useEffect, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useSearchParams } from 'react-router'
import { Icon } from '@/components/queryx/Icon'
import { useWorkspace } from '@/hooks/useWorkspace'
import { apiError, dateLabel } from '@/features/rooms/model'
import { statisticsApi } from './api'
import { DropdownSelect } from '@/components/queryx/DropdownSelect'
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
  graded: 'Đã chấm đủ',
  partial: 'Điểm tạm tính',
  pending: 'Chờ chấm',
  empty: 'Chưa nộp câu trả lời',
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

export function StatisticsPage() {
  const { rooms, realtimeVersion = 0 } = useWorkspace()
  const [params, setParams] = useSearchParams()
  const roomId = params.get('room') || ''
  const [page, setPage] = useState(1)
  const [activityPage, setActivityPage] = useState(1)
  const client = useQueryClient()
  const updateTimer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)
  const scores = useQuery({
    queryKey: ['workspace-statistics', 'scores', roomId, page],
    queryFn: () => statisticsApi.scores(roomId, page),
    refetchInterval: 30_000,
  })
  const activities = useQuery({
    queryKey: ['workspace-statistics', 'activities', roomId, activityPage],
    queryFn: () => statisticsApi.activities(roomId, activityPage),
    refetchInterval: 30_000,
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
    <>
      <div className="qx-page-heading">
        <div>
          <div className="qx-breadcrumb">
            <b>QUERYX</b>
            <span>/</span>Thống kê hệ thống
          </div>
          <h1>Điểm & Hoạt động</h1>
          <p>Kết quả bài làm, thí sinh trực tuyến và lịch sử tham gia phòng.</p>
        </div>
        <div className="qx-statistics-filter">
          <label className="qx-field-label">
            Phạm vi thống kê
            <DropdownSelect
              aria-label="Phạm vi thống kê"
              value={roomId}
              onChange={(value) => {
                setPage(1)
                setActivityPage(1)
                setParams(value ? { room: value } : {})
              }}
            >
              <option value="">Tất cả phòng</option>
              {rooms.map((room) => (
                <option key={room.id} value={room.id}>
                  {room.name}
                </option>
              ))}
            </DropdownSelect>
          </label>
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
            label: 'THÍ SINH THAM GIA',
            value: summary?.students,
            note: `${summary?.attempts ?? 0} lượt làm`,
            icon: 'users',
          },
          {
            label: 'ĐANG TRỰC TUYẾN',
            value: online,
            note: 'Đếm theo tài khoản đang kết nối',
            icon: 'activity',
          },
          {
            label: 'ĐIỂM TRUNG BÌNH / 10',
            value: scoreLabel(summary?.average_score),
            note: `${summary?.fully_graded ?? 0} lượt đã chấm đủ`,
            icon: 'chart',
          },
          {
            label: 'CÂU TRẢ LỜI ĐÃ NỘP',
            value: summary?.submissions,
            note: `${summary?.awaiting_grading ?? 0} lượt đang chờ chấm`,
            icon: 'exam',
          },
        ].map((item) => (
          <div className="qx-stat" key={item.label}>
            <div>
              <span>{item.label}</span>
              <strong>{item.value ?? '—'}</strong>
              <small>{item.note}</small>
            </div>
            <span className="qx-stat-icon">
              <Icon name={item.icon} size={24} />
            </span>
          </div>
        ))}
      </div>
      <div className="qx-analytics-grid">
        <section className="qx-panel">
          <div className="qx-panel-heading">
            <h2>
              <Icon name="chart" />
              Phân bố điểm
            </h2>
            <span className="qx-muted">Quy đổi thang 10</span>
          </div>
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
          <p className="qx-muted">
            Chỉ tính lượt đã chấm đủ tất cả câu. Mỗi câu lấy bài nộp mới nhất.
          </p>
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
        <section className="qx-panel qx-capacity-panel">
          <h2>
            <Icon name="activity" />
            Kết nối thời gian thực
          </h2>
          <div className="qx-capacity-number">
            <strong>{metrics.data?.connections ?? '—'}</strong>
            <span>/ {metrics.data?.connectionLimit ?? '—'} kết nối cấu hình</span>
          </div>
          <dl className="qx-design-summary">
            <div>
              <dt>Giới hạn thí sinh trực tuyến / phòng</dt>
              <dd>{metrics.data?.studentsPerRoomLimit ?? '—'}</dd>
            </div>
            <div>
              <dt>Số kết nối cao nhất từ lúc khởi động</dt>
              <dd>{metrics.data?.peakConnections ?? '—'}</dd>
            </div>
            <div>
              <dt>Phòng đang mở</dt>
              <dd>
                {summary?.openRooms ?? '—'} / {summary?.rooms ?? '—'}
              </dd>
            </div>
            <div>
              <dt>Thao tác SQL tối đa đồng thời</dt>
              <dd>{metrics.data?.sandboxConcurrentOperations ?? '—'}</dd>
            </div>
            <div>
              <dt>Kết nối chậm được ngắt để đồng bộ lại</dt>
              <dd>{metrics.data?.slowDisconnects ?? '—'}</dd>
            </div>
          </dl>
          <p className="qx-muted">
            Các số trên là giới hạn vận hành của một máy chủ backend. Sức tải thực tế chưa được đo
            bằng benchmark.
          </p>
        </section>
      </div>
      <section className="qx-panel qx-results-panel">
        <div className="qx-panel-heading">
          <h2>
            <Icon name="exam" />
            Bảng điểm thí sinh
          </h2>
          <span className="qx-muted">
            {summary?.fully_graded ?? 0} đã chấm đủ · {summary?.in_progress ?? 0} đang làm
          </span>
        </div>
        {scores.isPending ? (
          <div className="qx-empty compact" role="status">
            Đang tải bảng điểm…
          </div>
        ) : !scores.data?.entries.length ? (
          <div className="qx-empty compact">Chưa có lượt làm bài trong phạm vi này.</div>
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
                  <th>Thang 10 / Hạng</th>
                  <th>Bài nộp</th>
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
                      <Link to={`/workspace/rooms/${entry.roomId}`}>{entry.roomName}</Link>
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
                      {entry.gradedQuestions}/{entry.questionCount}
                      <small className="qx-cell-note">{gradeLabels[entry.gradeStatus]}</small>
                    </td>
                    <td>
                      {entry.score === null
                        ? 'Chờ chấm'
                        : `${scoreLabel(entry.score)} / ${entry.maxScore}`}
                    </td>
                    <td>
                      {entry.gradeStatus === 'graded'
                        ? `${scoreLabel(entry.scoreOutOf10)} · ${entry.rank ? `#${entry.rank}` : '—'}`
                        : '—'}
                    </td>
                    <td>{entry.submissionCount}</td>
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
            Hoạt động trong hệ thống
          </h2>
          <span className="qx-muted">Lịch sử đã lưu, mới nhất trước</span>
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
    </>
  )
}
