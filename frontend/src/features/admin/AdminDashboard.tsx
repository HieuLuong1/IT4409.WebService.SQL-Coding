import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { Icon } from '@/components/queryx/Icon'
import { initials } from '@/features/auth/session'
import { adminApi, adminError, formatDate } from './api'
import { PageHeader, RealtimeSummary, RoleBadge, StatCard } from './components'
import { useAdminStats } from './queries'

export function AdminDashboard() {
  const stats = useAdminStats()
  const realtime = useQuery({
    queryKey: ['admin', 'realtime'],
    queryFn: adminApi.realtime,
    refetchInterval: 15_000,
  })
  const data = stats.data
  const activity = data?.activity

  return (
    <div className="qx-admin-page">
      <PageHeader
        title="Tổng quan hệ thống"
        help={<p>Tự làm mới mỗi phút. Vi phạm: lượt thi bị đánh dấu sau 3 lần rời màn hình.</p>}
        description="Tổng quan hệ thống."
      />

      {stats.error && (
        <div className="qx-alert error" role="alert">
          <span>{adminError(stats.error)}</span>
          <button className="qx-btn" onClick={() => void stats.refetch()}>
            Thử lại
          </button>
        </div>
      )}

      <div className="qx-stats">
        <StatCard
          label="Tài khoản"
          value={data?.total ?? '—'}
          icon="users"
          hint={
            data &&
            `${data.by_role.student} sinh viên · ${data.by_role.teacher} giảng viên · ${data.by_role.admin} quản trị`
          }
        />
        <StatCard
          label="Phòng thi & luyện tập"
          value={activity?.rooms ?? '—'}
          icon="room"
          hint={activity && `${activity.open_rooms} đang mở · ${activity.private_rooms} riêng tư`}
        />
        <StatCard
          label="Lượt làm bài"
          value={activity?.attempts ?? '—'}
          icon="activity"
          hint={
            activity &&
            `${activity.attempts_in_progress} đang làm · ${activity.submissions} bài nộp`
          }
        />
        <StatCard
          label="Lượt bị đánh dấu"
          value={activity?.flagged_attempts ?? '—'}
          icon="alert"
          hint="Vi phạm từ 3 lần"
        />
      </div>

      {data && !activity && (
        <div className="qx-alert info">
          <span>CSDL chưa có bảng phòng thi / lượt làm bài nên chưa có số liệu hoạt động.</span>
        </div>
      )}

      <div className="qx-admin-grid">
        <section className="qx-panel">
          <div className="qx-panel-heading">
            <h2>Kết nối realtime</h2>
            <Link className="qx-link" to="/admin/logs">
              Nhật ký hệ thống <Icon name="arrow" size={13} />
            </Link>
          </div>
          <RealtimeSummary info={realtime.data} loading={realtime.isLoading} />
        </section>

        <section className="qx-panel">
          <div className="qx-panel-heading">
            <h2>Tài khoản mới cấp</h2>
            <Link className="qx-link" to="/admin/accounts">
              Quản lý <Icon name="arrow" size={13} />
            </Link>
          </div>
          {data?.recent.length ? (
            <ul className="qx-admin-list">
              {data.recent.map((user) => (
                <li key={user.id}>
                  <span className={`qx-avatar small ${user.role ?? ''}`}>{initials(user)}</span>
                  <div>
                    <strong>{user.full_name ?? user.username}</strong>
                    <small>
                      <code>{user.username}</code> · {formatDate(user.created_at)}
                    </small>
                  </div>
                  <RoleBadge role={user.role} />
                </li>
              ))}
            </ul>
          ) : (
            <p className="qx-empty compact">
              {stats.isLoading ? 'Đang tải…' : 'Chưa có tài khoản nào.'}
            </p>
          )}
        </section>
      </div>
    </div>
  )
}
