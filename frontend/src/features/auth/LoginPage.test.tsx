import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App as AntApp } from 'antd'
import { AxiosError, AxiosHeaders } from 'axios'
import { MemoryRouter, Route, Routes } from 'react-router'
import { authApi } from './api'
import { LoginPage } from './LoginPage'
import { clearSession, getSession } from './session'

vi.mock('./api', async (importOriginal) => {
  const original = await importOriginal<typeof import('./api')>()
  return { ...original, authApi: { login: vi.fn(), me: vi.fn() } }
})

const student = {
  id: 4,
  username: 'hieu.lq235711',
  role: 'student' as const,
  full_name: 'Lương Quý Hiếu',
  major: 'Khoa học Máy tính',
  identity_id: null,
  gender: null,
  created_at: '2026-02-01T14:15:00',
}

function renderLogin() {
  return render(
    <AntApp>
      <MemoryRouter initialEntries={['/login']}>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/workspace" element={<p>Trang workspace</p>} />
        </Routes>
      </MemoryRouter>
    </AntApp>,
  )
}

function fillAndSubmit(username: string, password: string) {
  fireEvent.change(screen.getByLabelText(/Tên đăng nhập/), { target: { value: username } })
  fireEvent.change(screen.getByLabelText(/^Mật khẩu/), { target: { value: password } })
  fireEvent.click(screen.getByRole('button', { name: /Đăng nhập hệ thống QueryX/ }))
}

beforeEach(() => {
  clearSession()
  vi.mocked(authApi.login).mockReset()
})

test('đăng nhập thành công lưu phiên và chuyển tới workspace', async () => {
  vi.mocked(authApi.login).mockResolvedValue({
    access_token: 'token-123',
    token_type: 'bearer',
    expires_in: 3600,
    user: student,
  })
  renderLogin()
  fireEvent.click(screen.getByLabelText('Ghi nhớ đăng nhập trên thiết bị này'))
  fillAndSubmit(' hieu.lq235711 ', 'Hust@2024')

  expect(await screen.findByText('Trang workspace')).toBeInTheDocument()
  expect(authApi.login).toHaveBeenCalledWith({
    username: 'hieu.lq235711',
    password: 'Hust@2024',
    role: 'student',
    remember: true,
  })
  expect(getSession()?.token).toBe('token-123')
  expect(localStorage.getItem('queryx.session')).toContain('token-123')
})

test('chọn tab vai trò đổi nhãn và gửi đúng vai trò', async () => {
  vi.mocked(authApi.login).mockResolvedValue({
    access_token: 't',
    token_type: 'bearer',
    expires_in: 60,
    user: { ...student, role: 'teacher' },
  })
  renderLogin()
  fireEvent.click(screen.getByRole('radio', { name: /Giảng viên/ }))
  expect(screen.getByRole('radio', { name: /Giảng viên/ })).toHaveAttribute('aria-checked', 'true')
  expect(screen.getByLabelText(/Mã giảng viên/)).toBeInTheDocument()

  fillAndSubmit('oanh.nguyen', 'Hust@2024')
  await waitFor(() => expect(authApi.login).toHaveBeenCalled())
  expect(vi.mocked(authApi.login).mock.calls[0][0]).toMatchObject({
    role: 'teacher',
    remember: false,
  })
})

test('sai thông tin hiện khung lỗi với thông báo của server', async () => {
  const response = {
    status: 401,
    statusText: 'Unauthorized',
    headers: {},
    config: { headers: new AxiosHeaders() },
    data: { detail: 'Thông tin đăng nhập hoặc mật khẩu chưa chính xác' },
  }
  vi.mocked(authApi.login).mockRejectedValue(
    new AxiosError('401', 'ERR_BAD_REQUEST', response.config, null, response),
  )
  renderLogin()
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()

  fillAndSubmit('20213342', 'sai-mat-khau')
  const alert = await screen.findByRole('alert')
  expect(alert).toHaveTextContent('Xác thực không thành công')
  expect(alert).toHaveTextContent('Thông tin đăng nhập hoặc mật khẩu chưa chính xác')
  expect(getSession()).toBeNull()
})

test('bỏ trống thì báo lỗi, không gọi API', () => {
  renderLogin()
  fireEvent.click(screen.getByRole('button', { name: /Đăng nhập hệ thống QueryX/ }))
  expect(screen.getByRole('alert')).toHaveTextContent('Vui lòng nhập đầy đủ')
  expect(authApi.login).not.toHaveBeenCalled()
})
