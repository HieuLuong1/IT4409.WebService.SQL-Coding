import { Link } from 'react-router'
import { Icon } from '@/components/queryx/Icon'
import { initials, useSession } from '@/features/auth/session'
import { adminError, formatDate } from './api'
import type { AdminRoom } from './api'
import { Chip, PageHeader, PhaseChip, RoleBadge, StatCard } from './components'
import { roomSchedule } from './rooms'
import { useAdminRooms, useAdminStats } from './queries'

const MAJOR_COLORS = ['#b61024', '#3c5f96', '#c99a45', '#2f8a68', '#7a5aa6', '#a0959a']

function percent(part: number, whole: number): string {
  if (!whole) return '0%'
  return `${Math.round((part / whole) * 1000) / 10}%`
}

/** Biểu đồ vùng: số bài nộp theo giờ trong 24 giờ qua. */
function HourlyChart({ values }: { values: number[] }) {
  const width = 640
  const height = 200
  const pad = { top: 16, right: 12, bottom: 28, left: 32 }
  const max = Math.max(4, ...values)
  const step = (width - pad.left - pad.right) / Math.max(1, values.length - 1)
  const y = (value: number) => pad.top + (1 - value / max) * (height - pad.top - pad.bottom)
  const points = values.map((value, index) => [pad.left + index * step, y(value)] as const)
  const line = points.map(([px, py], index) => `${index ? 'L' : 'M'}${px},${py}`).join(' ')
  const area = `${line} L${pad.left + (values.length - 1) * step},${height - pad.bottom} L${pad.left},${height - pad.bottom} Z`
  const now = new Date()
  const peak = values.indexOf(Math.max(...values))
  return (
    <svg
      className="qx-hourly-chart"
      viewBox={`0 0 ${width} ${height}`}
      role="img"
      aria-label={`Bài nộp 24 giờ qua: tổng ${values.reduce((a, b) => a + b, 0)}`}
    >
      <defs>
        <linearGradient id="qx-area" x1="0" x2="0" y1="0" y2="1">
          <stop offset="0%" stopColor="#b61024" stopOpacity="0.28" />
          <stop offset="100%" stopColor="#b61024" stopOpacity="0" />
        </linearGradient>
      </defs>
      {[0, 0.5, 1].map((ratio) => (
        <g key={ratio}>
          <line
            x1={pad.left}
            x2={width - pad.right}
            y1={y(max * ratio)}
            y2={y(max * ratio)}
            className="qx-chart-grid"
          />
          <text x={pad.left - 8} y={y(max * ratio) + 4} textAnchor="end">
            {Math.round(max * ratio)}
          </text>
        </g>
      ))}
      <path d={area} fill="url(#qx-area)" />
      <path d={line} className="qx-chart-line" />
      {values[peak] > 0 && (
        <circle cx={points[peak][0]} cy={points[peak][1]} r="4" className="qx-chart-peak" />
      )}
      {values.map((_, index) =>
        index % 4 === 3 || index === values.length - 1 ? (
          <text key={index} x={pad.left + index * step} y={height - 8} textAnchor="middle">
            {String((now.getHours() - (values.length - 1 - index) + 24) % 24).padStart(2, '0')}:00
          </text>
        ) : null,
      )}
    </svg>
  )
}

function MajorDonut({ items }: { items: { major: string; count: number }[] }) {
  const total = items.reduce((sum, item) => sum + item.count, 0)
  const radius = 52
  const circumference = 2 * Math.PI * radius
  let offset = 0
  return (
    <div className="qx-donut">
      <svg viewBox="0 0 140 140" role="img" aria-label="Tỉ lệ sinh viên theo ngành">
        <circle cx="70" cy="70" r={radius} className="qx-donut-track" />
        {total > 0 &&
          items.map((item, index) => {
            const length = (item.count / total) * circumference
            const segment = (
              <circle
                key={item.major}
                cx="70"
                cy="70"
                r={radius}
                stroke={MAJOR_COLORS[index % MAJOR_COLORS.length]}
                strokeDasharray={`${length} ${circumference - length}`}
                strokeDashoffset={-offset}
              />
            )
            offset += length
            return segment
          })}
      </svg>
      <div className="qx-donut-center">
        <strong>{total.toLocaleString('vi-VN')}</strong>
        <small>SINH VIÊN</small>
      </div>
    </div>
  )
}

function liveFirst(a: AdminRoom, b: AdminRoom) {
  const order = { live: 0, upcoming: 1, practice: 2, ended: 3, closed: 4 }
  return order[a.phase] - order[b.phase]
}

export function AdminDashboard() {
  const session = useSession()
  const stats = useAdminStats()
  const rooms = useAdminRooms()
  const data = stats.data
  const activity = data?.activity
  const roomItems = rooms.data?.items ?? []
  const liveRooms = roomItems.filter((room) => room.phase === 'live')
  const examRooms = roomItems.filter((room) => room.kind === 'exam')
  const hourly = activity?.hourly_submissions ?? Array<number>(24).fill(0)
  const submissions24h = hourly.reduce((sum, value) => sum + value, 0)
  const majors = data?.students_by_major ?? []
  const today = new Date().toLocaleDateString('vi-VN', {
    weekday: 'long',
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
  })

  return (
    <div className="qx-admin-page">
      <PageHeader
        crumbs={[{ label: 'Cổng quản trị hệ thống' }, { label: 'Dashboard tổng quan' }]}
        chips={
          <>
            <Chip tone="red" dot mono>
              THỜI GIAN THỰC: {today.toUpperCase()}
            </Chip>
            {liveRooms.length > 0 && (
              <Chip tone="green" dot mono>
                {liveRooms.length} CA THI ĐANG DIỄN RA
              </Chip>
            )}
          </>
        }
        title="Trung tâm điều hành & giám sát toàn hệ thống QueryX"
        description={
          <>
            Đại học Bách khoa Hà Nội · Trường CNTT&TT (SoICT) · Quản trị viên phụ trách:{' '}
            <b>{session?.user.full_name ?? session?.user.username}</b>
          </>
        }
        actions={
          <>
            <button
              className="qx-btn"
              onClick={() => {
                void stats.refetch()
                void rooms.refetch()
              }}
              disabled={stats.isFetching}
            >
              <Icon name="refresh" size={15} /> {stats.isFetching ? 'Đang tải…' : 'Làm mới'}
            </button>
            <Link className="qx-btn primary" to="/admin/accounts">
              <Icon name="user-plus" size={15} /> Quản lý tài khoản
            </Link>
          </>
        }
      />

      {stats.error && (
        <div className="qx-alert error" role="alert">
          <span>{adminError(stats.error)}</span>
          <button className="qx-btn" onClick={() => void stats.refetch()}>
            Thử lại
          </button>
        </div>
      )}

      <div className="qx-admin-stats five">
        <StatCard
          label="TÀI KHOẢN HOẠT ĐỘNG"
          value={data?.total ?? '—'}
          unit="tài khoản"
          icon="users"
          hint={data ? `+${data.created_last_7_days} tài khoản trong 7 ngày` : undefined}
          footer={
            data
              ? [
                  `${data.by_role.student} SV · ${data.by_role.teacher} GV`,
                  `${data.by_role.admin} quản trị`,
                ]
              : undefined
          }
        />
        <StatCard
          label="PHÒNG THI & LUYỆN TẬP"
          value={activity?.rooms ?? '—'}
          unit="phòng"
          icon="room"
          tone="blue"
          hint={
            rooms.data
              ? `${examRooms.length} phòng thi · ${roomItems.length - examRooms.length} phòng luyện tập`
              : undefined
          }
          footer={
            activity
              ? [`Đang mở: ${activity.open_rooms}`, `Riêng tư: ${activity.private_rooms}`]
              : undefined
          }
        />
        <StatCard
          label="LƯỢT LÀM BÀI"
          value={activity?.attempts ?? '—'}
          unit="lượt"
          icon="activity"
          tone="green"
          hint={activity ? `${activity.attempts_in_progress} lượt đang làm bài` : undefined}
          footer={
            activity
              ? [`Đang thi: ${liveRooms.length} ca`, `Đang làm: ${activity.attempts_in_progress}`]
              : undefined
          }
        />
        <StatCard
          label="BÀI NỘP SQL"
          value={activity?.submissions ?? '—'}
          unit="bài"
          icon="code"
          tone="amber"
          hint={
            activity
              ? `${percent(activity.correct_submissions, activity.submissions)} chấm đúng`
              : undefined
          }
          footer={activity ? ['24 giờ qua', `${submissions24h} bài`] : undefined}
        />
        <StatCard
          label="CẢNH BÁO VI PHẠM"
          value={activity?.flagged_attempts ?? '—'}
          unit="lượt"
          icon="alert"
          hint="Lượt thi bị đánh dấu (≥ 3 lần thoát màn hình)"
          footer={[
            'Nhật ký vi phạm',
            <Link key="link" className="qx-link" to="/admin/violations">
              Xem ngay →
            </Link>,
          ]}
        />
      </div>

      {data && !activity && (
        <div className="qx-alert info">
          <span>
            Chưa đọc được số liệu phòng thi: CSDL chưa có các bảng <code>practice_rooms</code>,{' '}
            <code>practice_attempts</code>, <code>submissions</code> (chạy{' '}
            <code>backend/sql/setup.sql</code>).
          </span>
        </div>
      )}

      <div className="qx-dashboard-grid wide">
        <section className="qx-panel">
          <div className="qx-panel-heading">
            <div>
              <h2>
                <Icon name="activity" /> Lưu lượng nộp bài & chấm SQL tự động (24h)
              </h2>
              <p className="qx-panel-sub">
                Số câu lệnh SQL sinh viên nộp mỗi giờ, đã được hệ thống chấm theo đáp án
              </p>
            </div>
            <Chip tone="red" mono>
              {submissions24h} BÀI / 24H
            </Chip>
          </div>
          <HourlyChart values={hourly} />
        </section>

        <section className="qx-panel">
          <div className="qx-panel-heading">
            <div>
              <h2>
                <Icon name="cap" /> Phân bổ sinh viên theo ngành
              </h2>
              <p className="qx-panel-sub">Theo ngành khai báo trong hồ sơ sinh viên</p>
            </div>
          </div>
          {majors.length > 0 ? (
            <div className="qx-role-breakdown stacked">
              <MajorDonut items={majors} />
              <ul>
                {majors.map((item, index) => (
                  <li key={item.major}>
                    <span className="qx-major-row">
                      <span
                        className="qx-legend"
                        style={{ background: MAJOR_COLORS[index % MAJOR_COLORS.length] }}
                      />
                      <span>{item.major}</span>
                      <strong>{item.count}</strong>
                      <small>
                        {percent(
                          item.count,
                          majors.reduce((sum, m) => sum + m.count, 0),
                        )}
                      </small>
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          ) : (
            <div className="qx-empty compact">
              {stats.isLoading ? 'Đang tải…' : 'Chưa có sinh viên nào.'}
            </div>
          )}
        </section>
      </div>

      <section className="qx-panel qx-live-table">
        <div className="qx-panel-heading">
          <div>
            <h2>
              <Icon name="monitor" /> Bảng giám sát ca thi & phòng thực hành trực tiếp
              {liveRooms.length > 0 && (
                <Chip tone="green" dot mono>
                  {liveRooms.length} ĐANG DIỄN RA
                </Chip>
              )}
            </h2>
            <p className="qx-panel-sub">Tự làm mới mỗi 30 giây</p>
          </div>
          <Link className="qx-link" to="/admin/sessions">
            Điều hành phiên thi <Icon name="arrow" size={13} />
          </Link>
        </div>
        {rooms.data && !rooms.data.available ? (
          <div className="qx-empty compact">CSDL chưa có các bảng phòng thi.</div>
        ) : roomItems.length === 0 ? (
          <div className="qx-empty compact">
            {rooms.isLoading ? 'Đang tải…' : 'Chưa có phòng nào.'}
          </div>
        ) : (
          <div className="qx-table-scroll">
            <table className="qx-admin-table">
              <thead>
                <tr>
                  <th>Mã phòng / Tên</th>
                  <th>Trạng thái</th>
                  <th>Thời gian</th>
                  <th>CSDL đề bài</th>
                  <th>Lượt làm bài</th>
                  <th>Vi phạm</th>
                </tr>
              </thead>
              <tbody>
                {[...roomItems]
                  .sort(liveFirst)
                  .slice(0, 6)
                  .map((room) => (
                    <tr key={room.id}>
                      <td>
                        <code className="qx-username">{room.code}</code>
                        <div className="qx-cell-title">{room.title}</div>
                      </td>
                      <td>
                        <PhaseChip room={room} />
                      </td>
                      <td>{roomSchedule(room)}</td>
                      <td>
                        {room.database_name ?? '—'}
                        <div className="qx-cell-sub">{room.question_count} câu hỏi</div>
                      </td>
                      <td>
                        <b>{room.attempts}</b>
                        <div className="qx-cell-sub">{room.attempts_in_progress} đang làm</div>
                      </td>
                      <td>
                        {room.flagged_attempts > 0 ? (
                          <Chip tone="red">{room.flagged_attempts} bị đánh dấu</Chip>
                        ) : room.violation_attempts > 0 ? (
                          <Chip tone="amber">{room.violation_attempts} lượt</Chip>
                        ) : (
                          <span className="qx-muted">Không có</span>
                        )}
                      </td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="qx-panel">
        <div className="qx-panel-heading">
          <h2>
            <Icon name="clock" /> Tài khoản mới cấp
            {data && <small>{data.created_last_7_days} / 7 ngày</small>}
          </h2>
          <Link className="qx-link" to="/admin/import">
            Nhập hàng loạt <Icon name="arrow" size={13} />
          </Link>
        </div>
        {data && data.recent.length > 0 ? (
          <ul className="qx-recent-users grid">
            {data.recent.map((user) => (
              <li key={user.id}>
                <span className={`qx-avatar small ${user.role ?? ''}`}>{initials(user)}</span>
                <div>
                  <strong>{user.full_name ?? user.username}</strong>
                  <small>
                    <code>{user.username}</code> · {formatDate(user.created_at, true)}
                  </small>
                </div>
                <RoleBadge role={user.role} />
              </li>
            ))}
          </ul>
        ) : (
          <div className="qx-empty compact">
            {stats.isLoading ? 'Đang tải…' : 'Chưa có tài khoản nào.'}
          </div>
        )}
      </section>
    </div>
  )
}
