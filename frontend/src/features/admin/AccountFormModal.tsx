import { useState } from 'react'
import { Form, Input, Modal, Radio, Select } from 'antd'
import type { Role } from '@/features/auth/session'
import { ROLE_LABELS } from '@/features/auth/session'
import { adminError, GENDER_LABELS } from './api'
import type { AccountCreateInput, AccountUpdateInput, AccountUser, Gender } from './api'
import { BulkCreateForm } from './BulkCreateForm'
import type { SkippedRows } from './BulkCreateForm'
import { MSSV_PATTERN, studentEmail, studentUsername } from './hust'

interface FormValues {
  role: Role
  username?: string
  mssv?: string
  email?: string
  full_name?: string
  major?: string
  identity_id?: string
  gender?: Gender
}

type CreateMode = 'single' | 'bulk'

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
  onBulkCreated,
  onClose,
}: {
  open: boolean
  /** Có account -> sửa hồ sơ; không có -> tạo tài khoản mới. */
  account?: AccountUser | null
  defaultRole?: Role
  onCreate: (input: AccountCreateInput) => Promise<AccountUser>
  onUpdate: (id: number, input: AccountUpdateInput) => Promise<AccountUser>
  onBulkCreated: (accounts: AccountUser[], skipped: SkippedRows) => void
  onClose: () => void
}) {
  const [form] = Form.useForm<FormValues>()
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')
  const [createMode, setCreateMode] = useState<CreateMode>('single')
  const editing = Boolean(account)
  const role: Role = Form.useWatch('role', form) ?? account?.role ?? defaultRole
  const mssv = Form.useWatch('mssv', form) ?? ''
  const fullName = Form.useWatch('full_name', form) ?? ''
  // Sinh viên mới: tên đăng nhập + email theo quy tắc Teams HUST (backend sinh giá trị thật)
  const fromMssv = !editing && role === 'student'
  const previewUsername = fromMssv ? studentUsername(fullName, mssv) : null

  async function submit(values: FormValues) {
    setSubmitting(true)
    setError('')
    try {
      if (account) {
        const input: AccountUpdateInput = { email: clean(values.email) ?? null }
        if (account.role !== 'admin') input.full_name = clean(values.full_name)
        if (account.role === 'student') input.major = clean(values.major) ?? null
        if (account.role === 'teacher') {
          input.identity_id = clean(values.identity_id) ?? null
          input.gender = values.gender ?? null
        }
        await onUpdate(account.id, input)
      } else {
        const student = values.role === 'student'
        await onCreate({
          username: student ? undefined : values.username?.trim(),
          mssv: student ? values.mssv?.trim() : undefined,
          role: values.role,
          email: student ? undefined : clean(values.email),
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

  // Bulk API chỉ hỗ trợ sinh viên và giảng viên; nếu bộ lọc hiện tại là Admin,
  // mặc định phương thức hàng loạt về Sinh viên để không truyền role không hợp lệ.
  const bulkDefaultRole = defaultRole === 'teacher' ? 'teacher' : 'student'

  return (
    <Modal
      open={open}
      title={editing ? 'Cập nhật hồ sơ tài khoản' : 'Khai báo tài khoản mới'}
      okText={editing ? 'Lưu thay đổi' : 'Tạo tài khoản'}
      cancelText="Huỷ"
      onCancel={onClose}
      onOk={() => form.submit()}
      confirmLoading={submitting}
      footer={createMode === 'bulk' && !editing ? null : undefined}
      destroyOnHidden
      centered
      width={createMode === 'bulk' && !editing ? 760 : 560}
      afterOpenChange={(visible) => {
        if (!visible) return
        setError('')
        setCreateMode('single')
        form.resetFields()
        form.setFieldsValue(
          account
            ? {
                role: account.role ?? 'student',
                username: account.username,
                email: account.email ?? undefined,
                full_name: account.full_name ?? undefined,
                major: account.major ?? undefined,
                identity_id: account.identity_id ?? undefined,
                gender: (account.gender as Gender | null) ?? undefined,
              }
            : { role: defaultRole },
        )
      }}
    >
      {!editing && (
        <div className="qx-account-create-mode">
          <span className="qx-account-create-mode-label">Phương thức tạo tài khoản</span>
          <Radio.Group
            value={createMode}
            optionType="button"
            buttonStyle="solid"
            onChange={(event) => setCreateMode(event.target.value as CreateMode)}
            options={[
              { value: 'single', label: 'Từng tài khoản' },
              { value: 'bulk', label: 'Theo danh sách' },
            ]}
          />
        </div>
      )}

      {!editing && createMode === 'bulk' ? (
        <BulkCreateForm
          defaultRole={bulkDefaultRole}
          onCreated={onBulkCreated}
          onCancel={onClose}
        />
      ) : (
        <Form
          form={form}
          layout="vertical"
          onFinish={(values) => void submit(values)}
          className="qx-account-form"
          initialValues={{ role: defaultRole }}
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
          {fromMssv ? (
            <>
              <Form.Item
                name="mssv"
                label="MSSV"
                rules={[
                  { required: true, message: 'Nhập MSSV' },
                  { pattern: MSSV_PATTERN, message: 'MSSV gồm đúng 8 chữ số' },
                ]}
              >
                <Input inputMode="numeric" maxLength={8} placeholder="20225751" />
              </Form.Item>
              <Form.Item
                name="full_name"
                label="Họ và tên"
                rules={[
                  { required: true, whitespace: true, message: 'Nhập họ tên' },
                  { min: 2, message: 'Tối thiểu 2 ký tự' },
                  { max: 150, message: 'Tối đa 150 ký tự' },
                ]}
              >
                <Input placeholder="Đặng Kim Ngân" />
              </Form.Item>
              <div className="qx-hust-preview" aria-live="polite">
                <span>Tên đăng nhập &amp; email (theo Teams HUST)</span>
                {previewUsername ? (
                  <>
                    <code>{previewUsername}</code>
                    <code>{studentEmail(previewUsername)}</code>
                  </>
                ) : (
                  <small>Nhập MSSV và họ tên</small>
                )}
              </div>
            </>
          ) : (
            <>
              <Form.Item
                name="username"
                label="Tên đăng nhập"
                extra={editing ? 'Không đổi được.' : undefined}
                rules={[
                  { required: true, message: 'Nhập tên đăng nhập' },
                  { min: 3, message: 'Tối thiểu 3 ký tự' },
                  { max: 100, message: 'Tối đa 100 ký tự' },
                  { pattern: /^[A-Za-z0-9._-]+$/, message: 'Chỉ gồm chữ không dấu, số và . _ -' },
                ]}
              >
                <Input disabled={editing} placeholder="hoa.le" />
              </Form.Item>
              <Form.Item
                name="email"
                label="Email"
                rules={[
                  { required: !editing, whitespace: true, message: 'Nhập email để gửi mật khẩu' },
                  { type: 'email', message: 'Email không đúng định dạng' },
                  { max: 255, message: 'Tối đa 255 ký tự' },
                ]}
              >
                <Input type="email" autoComplete="off" placeholder="hoa.le@hust.edu.vn" />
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
            </>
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
            <p className="qx-mail-note">Mật khẩu được gửi thẳng tới email người dùng.</p>
          )}
          {error && (
            <div className="qx-alert error" role="alert">
              {error}
            </div>
          )}
        </Form>
      )}
    </Modal>
  )
}
