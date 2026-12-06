import type { ReactNode } from 'react'
import { Popover } from 'antd'
import { Icon } from '@/components/queryx/Icon'
import { ROLE_LABELS } from '@/features/auth/session'
import type { Role } from '@/features/auth/session'
import type { RealtimeInfo } from './api'

export type Tone = 'red' | 'green' | 'blue' | 'amber' | 'grey'

export function RoleBadge({ role }: { role: Role | string | null }) {
  const known = role === 'admin' || role === 'teacher' || role === 'student'
  return (
    <span className={`qx-role-badge ${known ? role : 'unknown'}`}>
      {known ? ROLE_LABELS[role] : (role ?? 'Không rõ')}
    </span>
  )
}

/** Nhãn trạng thái nhỏ. */
export function Chip({ tone = 'grey', children }: { tone?: Tone; children: ReactNode }) {
  return <span className={`qx-chip ${tone}`}>{children}</span>
}

/** Nút "?" cạnh tiêu đề: rê chuột / bấm / Tab để xem hướng dẫn. */
export function HelpTip({ title, children }: { title: string; children: ReactNode }) {
  return (
    <Popover
      title={title}
      content={<div className="qx-help-content">{children}</div>}
      trigger={['hover', 'click', 'focus']}
      placement="bottomLeft"
    >
      <button type="button" className="qx-help-tip" aria-label={`Hướng dẫn: ${title}`}>
        ?
      </button>
    </Popover>
  )
}

/** Đầu trang theo khung chung (.qx-page-heading): tiêu đề + nút "?", dòng mô tả, thao tác. */
export function PageHeader({
  title,
  help,
  description,
  actions,
}: {
  title: string
  help?: ReactNode
  description?: ReactNode
  actions?: ReactNode
}) {
  return (
    <div className="qx-page-heading">
      <div>
        <h1 className="qx-admin-title">
          {title}
          {help && <HelpTip title={title}>{help}</HelpTip>}
        </h1>
        {description && <p>{description}</p>}
      </div>
      {actions && <div className="qx-admin-actions">{actions}</div>}
    </div>
  )
}

/** Thẻ số liệu theo khung chung (.qx-stat). */
export function StatCard({
  label,
  value,
  hint,
  icon,
}: {
  label: string
  value: number | string
  hint?: ReactNode
  icon: string
}) {
  return (
    <div className="qx-stat">
      <div>
        <span>{label}</span>
        <strong>{typeof value === 'number' ? value.toLocaleString('vi-VN') : value}</strong>
        {hint && <small>{hint}</small>}
      </div>
      <span className="qx-stat-icon">
        <Icon name={icon} size={18} />
      </span>
    </div>
  )
}

/** Số kết nối WebSocket của backend: hiện tại / đỉnh / giới hạn. */
export function RealtimeSummary({
  info,
  loading,
}: {
  info: RealtimeInfo | undefined
  loading?: boolean
}) {
  if (!info) return <p className="qx-empty compact">{loading ? 'Đang tải…' : '—'}</p>
  const rows: [string, string][] = [
    ['Kết nối đang mở', `${info.connections} / ${info.connection_limit}`],
    ['Đỉnh từ lúc khởi động', String(info.peak_connections)],
    ['Sinh viên trực tuyến', String(info.online_students)],
    ['Phòng có người đang kết nối', String(info.active_rooms)],
    ['Giới hạn sinh viên mỗi phòng', String(info.students_per_room_limit)],
    ['Ngắt do mạng chậm', String(info.slow_disconnects)],
  ]
  return (
    <dl className="qx-realtime-list">
      {rows.map(([label, value]) => (
        <div key={label}>
          <dt>{label}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  )
}
