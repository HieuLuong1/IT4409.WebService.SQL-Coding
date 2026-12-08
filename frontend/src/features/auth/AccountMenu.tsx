import { useEffect, useState } from 'react'
import { App as AntApp, Button, Form, Input, Modal } from 'antd'
import { Icon } from '@/components/queryx/Icon'
import { authApi, changePasswordErrorMessage } from './api'
import { initials, ROLE_LABELS, useSession } from './session'
import type { AuthUser } from './session'
import './account.css'

type View = 'info' | 'password'

interface PasswordValues {
  current_password: string
  new_password: string
  confirm_password: string
}

const GENDER_LABELS: Record<string, string> = { Male: 'Nam', Female: 'Nữ', Other: 'Khác' }

function formatDate(value: string | null) {
  if (!value) return '—'
  const date = new Date(value)
  return Number.isNaN(date.getTime())
    ? '—'
    : date.toLocaleString('vi-VN', { dateStyle: 'medium', timeStyle: 'short' })
}

function profileRows(user: AuthUser): [string, string][] {
  const rows: [string, string][] = [
    ['Tên đăng nhập', user.username],
    ['Email', user.email || '—'],
    ['Vai trò', user.role ? ROLE_LABELS[user.role] : '—'],
  ]
  if (user.role === 'student') rows.push(['Ngành học', user.major || '—'])
  if (user.role !== 'student') rows.push(['Mã giảng viên / CCCD', user.identity_id || '—'])
  rows.push(['Giới tính', user.gender ? (GENDER_LABELS[user.gender] ?? user.gender) : '—'])
  rows.push(['Ngày tạo tài khoản', formatDate(user.created_at)])
  return rows
}

/** Tên + avatar trên thanh trên cùng; bấm vào mở popup thông tin tài khoản / đổi mật khẩu. */
export function AccountMenu({
  fallbackName,
  fallbackInitials,
}: {
  fallbackName: string
  fallbackInitials: string
}) {
  const session = useSession()
  const [open, setOpen] = useState(false)
  const [openCount, setOpenCount] = useState(0)
  const user = session?.user

  return (
    <>
      <button
        type="button"
        className="qx-profile-trigger"
        aria-haspopup="dialog"
        aria-label="Xem thông tin tài khoản"
        title="Thông tin tài khoản"
        disabled={!user}
        onClick={() => {
          setOpenCount((count) => count + 1)
          setOpen(true)
        }}
      >
        <div>
          <strong>{user?.full_name ?? user?.username ?? fallbackName}</strong>
          <small>{user?.role ? ROLE_LABELS[user.role] : 'Môi trường phát triển'}</small>
        </div>
        <span className="qx-avatar">{user ? initials(user) : fallbackInitials}</span>
      </button>
      {user && (
        <AccountModal key={openCount} open={open} user={user} onClose={() => setOpen(false)} />
      )}
    </>
  )
}

function AccountModal({
  open,
  user: sessionUser,
  onClose,
}: {
  open: boolean
  user: AuthUser
  onClose: () => void
}) {
  const { message } = AntApp.useApp()
  const [form] = Form.useForm<PasswordValues>()
  const [view, setView] = useState<View>('info')
  const [user, setUser] = useState<AuthUser>(sessionUser)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')

  // Mỗi lần mở lấy hồ sơ mới nhất (admin có thể vừa cập nhật). Component được mount lại
  // theo `key` mỗi lần mở nên màn hình luôn bắt đầu ở phần thông tin.
  useEffect(() => {
    if (!open) return
    let active = true
    authApi
      .me()
      .then((fresh) => active && setUser(fresh))
      .catch(() => {})
    return () => {
      active = false
    }
  }, [open, sessionUser])

  function showPassword() {
    form.resetFields()
    setError('')
    setView('password')
  }

  async function submitPassword() {
    let values: PasswordValues
    try {
      values = await form.validateFields()
    } catch {
      return
    }
    setSubmitting(true)
    setError('')
    try {
      await authApi.changePassword({
        current_password: values.current_password,
        new_password: values.new_password,
      })
      form.resetFields()
      setView('info')
      void message.success('Đã đổi mật khẩu.')
    } catch (err) {
      setError(changePasswordErrorMessage(err))
    } finally {
      setSubmitting(false)
    }
  }

  const passwordView = view === 'password'

  return (
    <Modal
      open={open}
      centered
      width={480}
      className="qx-account-modal"
      title={passwordView ? 'Đổi mật khẩu' : 'Thông tin tài khoản'}
      onCancel={onClose}
      destroyOnHidden
      footer={
        passwordView ? (
          <>
            <Button disabled={submitting} onClick={() => setView('info')}>
              Quay lại
            </Button>
            <Button type="primary" loading={submitting} onClick={submitPassword}>
              Lưu
            </Button>
          </>
        ) : (
          <>
            <Button onClick={onClose}>Đóng</Button>
            <Button type="primary" icon={<Icon name="key" size={15} />} onClick={showPassword}>
              Đổi mật khẩu
            </Button>
          </>
        )
      }
    >
      <div className="qx-account-head">
        <span className="qx-avatar qx-avatar-lg">{initials(user)}</span>
        <div>
          <strong>{user.full_name || user.username}</strong>
          <span>@{user.username}</span>
        </div>
        {user.role && (
          <span className={`qx-account-role ${user.role}`}>{ROLE_LABELS[user.role]}</span>
        )}
      </div>

      {passwordView ? (
        <Form
          form={form}
          layout="vertical"
          requiredMark={false}
          className="qx-account-password"
          onFinish={submitPassword}
        >
          <Form.Item
            name="current_password"
            label="Mật khẩu hiện tại"
            rules={[{ required: true, message: 'Nhập mật khẩu hiện tại.' }]}
          >
            <Input.Password autoComplete="current-password" autoFocus />
          </Form.Item>
          <Form.Item
            name="new_password"
            label="Mật khẩu mới"
            dependencies={['current_password']}
            rules={[
              { required: true, message: 'Nhập mật khẩu mới.' },
              { min: 8, message: 'Tối thiểu 8 ký tự.' },
              { max: 128, message: 'Tối đa 128 ký tự.' },
              ({ getFieldValue }) => ({
                validator: (_, value) =>
                  !value || value !== getFieldValue('current_password')
                    ? Promise.resolve()
                    : Promise.reject(new Error('Phải khác mật khẩu hiện tại.')),
              }),
            ]}
          >
            <Input.Password autoComplete="new-password" />
          </Form.Item>
          <Form.Item
            name="confirm_password"
            label="Nhập lại mật khẩu"
            dependencies={['new_password']}
            rules={[
              { required: true, message: 'Nhập lại mật khẩu.' },
              ({ getFieldValue }) => ({
                validator: (_, value) =>
                  !value || value === getFieldValue('new_password')
                    ? Promise.resolve()
                    : Promise.reject(new Error('Không khớp mật khẩu mới.')),
              }),
            ]}
          >
            <Input.Password autoComplete="new-password" />
          </Form.Item>
          {/* Enter trong ô nhập vẫn gửi form */}
          <button type="submit" hidden aria-hidden tabIndex={-1} />
          {error && (
            <div className="qx-account-error" role="alert">
              <Icon name="alert" size={15} />
              {error}
            </div>
          )}
        </Form>
      ) : (
        <dl className="qx-account-info">
          {profileRows(user).map(([label, value]) => (
            <div key={label}>
              <dt>{label}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
      )}
    </Modal>
  )
}
