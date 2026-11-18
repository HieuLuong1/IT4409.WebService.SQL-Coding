import { useState } from 'react'
import { Form, Input, Modal, Radio, Select, Switch } from 'antd'
import type { Role } from '@/features/auth/session'
import { ROLE_LABELS } from '@/features/auth/session'
import { adminError, GENDER_LABELS } from './api'
import type {
  AccountCreated,
  AccountCreateInput,
  AccountUpdateInput,
  AccountUser,
  Gender,
} from './api'

interface FormValues {
  role: Role
  username: string
  full_name?: string
  major?: string
  identity_id?: string
  gender?: Gender
  autoPassword: boolean
  password?: string
}

const GENDER_OPTIONS = (Object.keys(GENDER_LABELS) as Gender[]).map((value) => ({
  value,
  label: GENDER_LABELS[value],
}))

/** Rỗng -> undefined để không gửi trường trống lên API. */
const clean = (value?: string | null) => value?.trim() || undefined

export function AccountFormModal({
  open,
  account,
  defaultRole = 'student',
  onCreate,
  onUpdate,
  onClose,
}: {
  open: boolean
  /** Có account -> sửa hồ sơ; không có -> tạo tài khoản mới. */
  account?: AccountUser | null
  defaultRole?: Role
  onCreate: (input: AccountCreateInput) => Promise<AccountCreated>
  onUpdate: (id: number, input: AccountUpdateInput) => Promise<AccountUser>
  onClose: () => void
}) {
  const [form] = Form.useForm<FormValues>()
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')
  const editing = Boolean(account)
  const role: Role = Form.useWatch('role', form) ?? account?.role ?? defaultRole
  const autoPassword = Form.useWatch('autoPassword', form) ?? true

  async function submit(values: FormValues) {
    setSubmitting(true)
    setError('')
    try {
      if (account) {
        const input: AccountUpdateInput = { full_name: clean(values.full_name) }
        if (account.role === 'student') input.major = clean(values.major) ?? null
        if (account.role === 'teacher') {
          input.identity_id = clean(values.identity_id) ?? null
          input.gender = values.gender ?? null
        }
        await onUpdate(account.id, input)
      } else {
        await onCreate({
          username: values.username.trim(),
          role: values.role,
          password: values.autoPassword ? undefined : values.password,
          full_name: values.role === 'admin' ? undefined : clean(values.full_name),
          major: values.role === 'student' ? clean(values.major) : undefined,
          identity_id: values.role === 'teacher' ? clean(values.identity_id) : undefined,
          gender: values.role === 'teacher' ? values.gender : undefined,
        })
      }
      onClose()
    } catch (err) {
      setError(adminError(err))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Modal
      open={open}
      title={editing ? 'Cập nhật hồ sơ tài khoản' : 'Khai báo tài khoản mới'}
      okText={editing ? 'Lưu thay đổi' : 'Tạo tài khoản'}
      cancelText="Huỷ"
      onCancel={onClose}
      onOk={() => form.submit()}
      confirmLoading={submitting}
      destroyOnHidden
      centered
      width={560}
      afterOpenChange={(visible) => {
        if (!visible) return
        setError('')
        form.resetFields()
        form.setFieldsValue(
          account
            ? {
                role: account.role ?? 'student',
                username: account.username,
                full_name: account.full_name ?? undefined,
                major: account.major ?? undefined,
                identity_id: account.identity_id ?? undefined,
                gender: (account.gender as Gender | null) ?? undefined,
                autoPassword: true,
              }
            : { role: defaultRole, autoPassword: true },
        )
      }}
    >
      <Form
        form={form}
        layout="vertical"
        onFinish={(values) => void submit(values)}
        className="qx-account-form"
        initialValues={{ role: defaultRole, autoPassword: true }}
      >
        <Form.Item name="role" label="Vai trò">
          <Radio.Group
            disabled={editing}
            optionType="button"
            buttonStyle="solid"
            options={(['student', 'teacher', 'admin'] as Role[]).map((value) => ({
              value,
              label: ROLE_LABELS[value],
            }))}
          />
        </Form.Item>
        <Form.Item
          name="username"
          label={role === 'student' ? 'Mã sinh viên / Tên đăng nhập' : 'Tên đăng nhập'}
          extra={editing ? 'Không đổi được tên đăng nhập.' : 'Chữ không dấu, số và . _ -'}
          rules={[
            { required: true, message: 'Nhập tên đăng nhập' },
            { min: 3, message: 'Tối thiểu 3 ký tự' },
            { max: 100, message: 'Tối đa 100 ký tự' },
            { pattern: /^[A-Za-z0-9._-]+$/, message: 'Chỉ gồm chữ không dấu, số và . _ -' },
          ]}
        >
          <Input disabled={editing} placeholder={role === 'student' ? '20230001' : 'hoa.le'} />
        </Form.Item>
        {role !== 'admin' && (
          <Form.Item
            name="full_name"
            label="Họ và tên"
            rules={[
              { required: true, whitespace: true, message: 'Nhập họ tên' },
              { min: 2, message: 'Tối thiểu 2 ký tự' },
              { max: 150, message: 'Tối đa 150 ký tự' },
            ]}
          >
            <Input placeholder="Nguyễn Văn An" />
          </Form.Item>
        )}
        {role === 'student' && (
          <Form.Item name="major" label="Ngành học" rules={[{ max: 100 }]}>
            <Input placeholder="Khoa học Máy tính" />
          </Form.Item>
        )}
        {role === 'teacher' && (
          <div className="qx-form-row">
            <Form.Item
              name="identity_id"
              label="Mã định danh / CCCD"
              rules={[{ max: 50, message: 'Tối đa 50 ký tự' }]}
            >
              <Input placeholder="GV0123" />
            </Form.Item>
            <Form.Item name="gender" label="Giới tính">
              <Select allowClear placeholder="Chọn" options={GENDER_OPTIONS} />
            </Form.Item>
          </div>
        )}
        {!editing && (
          <>
            <Form.Item
              name="autoPassword"
              label="Mật khẩu"
              valuePropName="checked"
              extra={
                autoPassword
                  ? 'Hệ thống sinh mật khẩu tạm 12 ký tự và hiển thị một lần sau khi tạo.'
                  : undefined
              }
            >
              <Switch checkedChildren="Tự sinh" unCheckedChildren="Tự đặt" />
            </Form.Item>
            {!autoPassword && (
              <Form.Item
                name="password"
                rules={[
                  { required: true, message: 'Nhập mật khẩu' },
                  { min: 8, message: 'Tối thiểu 8 ký tự' },
                  { max: 128, message: 'Tối đa 128 ký tự' },
                ]}
              >
                <Input.Password placeholder="Ít nhất 8 ký tự" autoComplete="new-password" />
              </Form.Item>
            )}
          </>
        )}
        {error && (
          <div className="qx-alert error" role="alert">
            {error}
          </div>
        )}
      </Form>
    </Modal>
  )
}
