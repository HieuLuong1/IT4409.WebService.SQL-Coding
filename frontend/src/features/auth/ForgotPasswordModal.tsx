import { useState } from 'react'
import { App as AntApp, Button, Form, Input, Modal } from 'antd'
import { authApi, forgotPasswordErrorMessage } from './api'
import './account.css'

/** Quên mật khẩu: nhập tên đăng nhập -> mật khẩu mới được gửi tới email của tài khoản. */
export function ForgotPasswordModal({
  open,
  initialUsername,
  onClose,
}: {
  open: boolean
  initialUsername: string
  onClose: () => void
}) {
  const { message } = AntApp.useApp()
  const [form] = Form.useForm<{ username: string }>()
  const [submitting, setSubmitting] = useState(false)

  async function submit() {
    let username: string
    try {
      username = (await form.validateFields()).username.trim()
    } catch {
      return
    }
    setSubmitting(true)
    try {
      const { detail } = await authApi.forgotPassword(username)
      void message.success(detail)
      onClose()
    } catch (err) {
      form.setFields([{ name: 'username', errors: [forgotPasswordErrorMessage(err)] }])
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Modal
      open={open}
      centered
      width={400}
      className="qx-account-modal"
      title="Quên mật khẩu"
      onCancel={onClose}
      destroyOnHidden
      footer={
        <>
          <Button disabled={submitting} onClick={onClose}>
            Hủy
          </Button>
          <Button type="primary" loading={submitting} onClick={submit}>
            Gửi mật khẩu mới
          </Button>
        </>
      }
    >
      <Form
        form={form}
        layout="vertical"
        requiredMark={false}
        className="qx-account-password"
        initialValues={{ username: initialUsername }}
        onFinish={submit}
      >
        <Form.Item
          name="username"
          label="Tên đăng nhập"
          rules={[{ required: true, whitespace: true, message: 'Nhập tên đăng nhập.' }]}
        >
          <Input autoComplete="username" autoFocus maxLength={100} />
        </Form.Item>
        {/* Enter trong ô nhập vẫn gửi form */}
        <button type="submit" hidden aria-hidden tabIndex={-1} />
      </Form>
    </Modal>
  )
}
