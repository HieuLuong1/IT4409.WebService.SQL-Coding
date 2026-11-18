import { Fragment } from 'react'
import type { ReactNode } from 'react'
import { App as AntApp, Modal } from 'antd'
import { Link } from 'react-router'
import { Icon } from '@/components/queryx/Icon'
import { ROLE_LABELS } from '@/features/auth/session'
import type { Role } from '@/features/auth/session'
import type { AccountCreated, AdminRoom } from './api'
import { PHASE_TONES, phaseText } from './rooms'

export type Tone = 'red' | 'green' | 'blue' | 'amber' | 'grey'

export function RoleBadge({ role }: { role: Role | string | null }) {
  const known = role === 'admin' || role === 'teacher' || role === 'student'
  return (
    <span className={`qx-role-badge ${known ? role : 'unknown'}`}>
      {known ? ROLE_LABELS[role] : (role ?? 'Không rõ')}
    </span>
  )
}

/** Nhãn nhỏ: "● ĐANG DIỄN RA", "84 Đạt chuẩn"… */
export function Chip({
  tone = 'grey',
  dot,
  mono,
  children,
}: {
  tone?: Tone
  dot?: boolean
  mono?: boolean
  children: ReactNode
}) {
  return (
    <span className={`qx-chip ${tone} ${mono ? 'mono' : ''}`}>
      {dot && <span className="qx-chip-dot" />}
      {children}
    </span>
  )
}

/** Đầu trang theo Figma: breadcrumb, chip trạng thái, tiêu đề, mô tả, nút thao tác bên phải. */
export function PageHeader({
  crumbs,
  chips,
  title,
  description,
  actions,
}: {
  crumbs: { label: string; to?: string }[]
  chips?: ReactNode
  title: ReactNode
  description?: ReactNode
  actions?: ReactNode
}) {
  return (
    <header className="qx-admin-header">
      <nav className="qx-admin-breadcrumb" aria-label="Breadcrumb">
        {crumbs.map((crumb, index) => (
          <Fragment key={crumb.label}>
            {index > 0 && <Icon name="chevron" size={12} />}
            {crumb.to ? (
              <Link to={crumb.to}>{crumb.label}</Link>
            ) : (
              <b aria-current="page">{crumb.label}</b>
            )}
          </Fragment>
        ))}
      </nav>
      {chips && <div className="qx-admin-chips">{chips}</div>}
      <div className="qx-admin-header-body">
        <div>
          <h1>{title}</h1>
          {description && <p>{description}</p>}
        </div>
        {actions && <div className="qx-heading-actions">{actions}</div>}
      </div>
    </header>
  )
}

/** Thẻ số liệu theo Figma: nhãn + icon, số lớn kèm đơn vị, dòng phụ, dải chân 2 cột. */
export function StatCard({
  label,
  value,
  unit,
  hint,
  icon,
  tone = 'red',
  footer,
}: {
  label: string
  value: number | string
  unit?: string
  hint?: ReactNode
  icon: string
  tone?: Tone
  footer?: [ReactNode, ReactNode]
}) {
  return (
    <div className={`qx-admin-stat ${tone}`}>
      <div className="qx-admin-stat-top">
        <span>{label}</span>
        <span className="qx-admin-stat-icon">
          <Icon name={icon} size={17} />
        </span>
      </div>
      <div className="qx-admin-stat-value">
        <strong>{typeof value === 'number' ? value.toLocaleString('vi-VN') : value}</strong>
        {unit && <span>{unit}</span>}
      </div>
      {hint && <small>{hint}</small>}
      {footer && (
        <div className="qx-admin-stat-footer">
          <span>{footer[0]}</span>
          <span>{footer[1]}</span>
        </div>
      )}
    </div>
  )
}

export function PhaseChip({ room }: { room: AdminRoom }) {
  return (
    <Chip tone={PHASE_TONES[room.phase]} dot mono>
      {phaseText(room)}
    </Chip>
  )
}

/** Thanh tiến độ nhỏ (0–100). */
export function Meter({ value, tone = 'red' }: { value: number; tone?: Tone }) {
  const width = Math.max(0, Math.min(100, value))
  return (
    <span className={`qx-meter ${tone}`} role="presentation">
      <span style={{ width: `${width}%` }} />
    </span>
  )
}

/** Mật khẩu tạm chỉ trả về một lần: hiển thị kèm nút sao chép và nhắc gửi cho người dùng. */
export function PasswordModal({
  account,
  title,
  onClose,
}: {
  account: AccountCreated | null
  title: string
  onClose: () => void
}) {
  const { message } = AntApp.useApp()
  async function copy(text: string) {
    try {
      await navigator.clipboard.writeText(text)
      void message.success('Đã sao chép.')
    } catch {
      void message.warning('Không sao chép được, hãy bôi đen và sao chép thủ công.')
    }
  }
  return (
    <Modal
      open={Boolean(account)}
      title={title}
      onCancel={onClose}
      onOk={onClose}
      okText="Tôi đã lưu mật khẩu"
      cancelButtonProps={{ style: { display: 'none' } }}
      centered
      destroyOnHidden
      maskClosable={false}
    >
      {account && (
        <div className="qx-password-box">
          <dl>
            <dt>Tài khoản</dt>
            <dd>
              {account.username} · <RoleBadge role={account.role} />
            </dd>
            {account.full_name && (
              <>
                <dt>Họ tên</dt>
                <dd>{account.full_name}</dd>
              </>
            )}
          </dl>
          {account.initial_password ? (
            <>
              <div className="qx-password-value">
                <code>{account.initial_password}</code>
                <button
                  type="button"
                  className="qx-btn"
                  onClick={() =>
                    void copy(
                      `Tên đăng nhập: ${account.username}\nMật khẩu tạm: ${account.initial_password}`,
                    )
                  }
                >
                  <Icon name="copy" size={14} /> Sao chép
                </button>
              </div>
              <p className="qx-alert info">
                Mật khẩu tạm chỉ hiển thị <b>một lần</b>. Hãy gửi cho người dùng và nhắc họ đổi mật
                khẩu sau khi đăng nhập.
              </p>
            </>
          ) : (
            <p className="qx-alert success">Tài khoản dùng mật khẩu do bạn đặt khi tạo.</p>
          )}
        </div>
      )}
    </Modal>
  )
}
