import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App as AntApp } from 'antd'
import { AxiosError, AxiosHeaders } from 'axios'
import { AccountMenu } from './AccountMenu'
import { authApi } from './api'
import { clearSession, saveSession } from './session'

vi.mock('./api', async (importOriginal) => {
  const original = await importOriginal<typeof import('./api')>()
  return { ...original, authApi: { login: vi.fn(), me: vi.fn(), changePassword: vi.fn() } }
})

const teacher = {
  id: 7,
  username: 'ngan.dk',
  email: 'ngan.dk@example.edu.vn',
  role: 'teacher' as const,
  full_name: 'Đặng Kim Ngân',
  major: null,
  identity_id: 'GV001',
  gender: 'Female',
  created_at: '2026-02-01T14:15:00',
}

function renderMenu() {
  return render(
    <AntApp>
      <AccountMenu fallbackName="QueryX" fallbackInitials="QX" />
    </AntApp>,
  )
}

function openPasswordForm() {
  fireEvent.click(screen.getByRole('button', { name: 'Xem thông tin tài khoản' }))
  fireEvent.click(screen.getByRole('button', { name: /Đổi mật khẩu/ }))
}

function fill(current: string, next: string, confirm: string) {
  fireEvent.change(screen.getByLabelText('Mật khẩu hiện tại'), { target: { value: current } })
  fireEvent.change(screen.getByLabelText('Mật khẩu mới'), { target: { value: next } })
  fireEvent.change(screen.getByLabelText('Nhập lại mật khẩu'), { target: { value: confirm } })
  fireEvent.click(screen.getByRole('button', { name: 'Lưu' }))
}

beforeEach(() => {
  clearSession()
  saveSession({ token: 't', expiresAt: Date.now() + 3_600_000, user: teacher }, false)
  vi.mocked(authApi.me).mockReset().mockResolvedValue(teacher)
  vi.mocked(authApi.changePassword).mockReset()
})

test('bấm avatar mở popup thông tin tài khoản', async () => {
  renderMenu()
  fireEvent.click(screen.getByRole('button', { name: 'Xem thông tin tài khoản' }))

  expect(await screen.findByText('Thông tin tài khoản')).toBeInTheDocument()
  expect(screen.getByText('ngan.dk@example.edu.vn')).toBeInTheDocument()
  expect(screen.getByText('GV001')).toBeInTheDocument()
  expect(screen.getByText('Nữ')).toBeInTheDocument()
  await waitFor(() => expect(authApi.me).toHaveBeenCalled())
})

test('kiểm tra mật khẩu nhập lại trước khi gửi', async () => {
  renderMenu()
  openPasswordForm()
  fill('old-pass', 'new-password', 'khac-nhau')

  expect(await screen.findByText('Không khớp mật khẩu mới.')).toBeInTheDocument()
  expect(authApi.changePassword).not.toHaveBeenCalled()
})

test('đổi mật khẩu thành công gọi API và quay về màn thông tin', async () => {
  vi.mocked(authApi.changePassword).mockResolvedValue()
  renderMenu()
  openPasswordForm()
  fill('old-pass', 'new-password', 'new-password')

  await waitFor(() =>
    expect(authApi.changePassword).toHaveBeenCalledWith({
      current_password: 'old-pass',
      new_password: 'new-password',
    }),
  )
  expect(await screen.findByText(/Đã đổi mật khẩu/)).toBeInTheDocument()
  expect(screen.getByText('Thông tin tài khoản')).toBeInTheDocument()
})

test('hiển thị lỗi từ máy chủ khi mật khẩu hiện tại sai', async () => {
  vi.mocked(authApi.changePassword).mockRejectedValue(
    new AxiosError('Bad Request', '400', undefined, undefined, {
      status: 400,
      statusText: 'Bad Request',
      headers: {},
      config: { headers: new AxiosHeaders() },
      data: { detail: 'Mật khẩu hiện tại không đúng' },
    }),
  )
  renderMenu()
  openPasswordForm()
  fill('sai-roi', 'new-password', 'new-password')

  expect(await screen.findByRole('alert')).toHaveTextContent('Mật khẩu hiện tại không đúng')
})
