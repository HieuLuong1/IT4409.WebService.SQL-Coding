import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App as AntApp } from 'antd'
import { AxiosError, AxiosHeaders } from 'axios'
import { MemoryRouter, Route, Routes } from 'react-router'
import { authApi } from './api'
import { LoginPage } from './LoginPage'
import { clearSession, getSession } from './session'

vi.mock('./api', async (importOriginal) => {
  const original = await importOriginal<typeof import('./api')>()
  return { ...original, authApi: { login: vi.fn(), me: vi.fn(), forgotPassword: vi.fn() } }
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

function renderLogin(fromPath?: string) {
  const entry = fromPath
    ? { pathname: '/login', state: { from: { pathname: fromPath, search: '', hash: '' } } }
    : '/login'
  return render(
    <AntApp>
      <MemoryRouter initialEntries={[entry]}>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/workspace" element={<p>Trang workspace</p>} />
          <Route path="/workspace/quiz" element={<p>Trang ôn tập</p>} />
          <Route path="/admin" element={<p>Trang quản trị</p>} />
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

test('admin đăng nhập sau khi sinh viên đăng xuất ở /workspace/quiz thì vào trang quản trị', async () => {
  vi.mocked(authApi.login).mockResolvedValue({
    access_token: 'token-admin',
    token_type: 'bearer',
    expires_in: 3600,
    user: { ...student, id: 1, username: 'ngan.admin', role: 'admin' },
  })
  renderLogin('/workspace/quiz')
  fireEvent.click(screen.getByRole('radio', { name: /Quản trị/ }))
  fillAndSubmit('ngan.admin', 'Hust@2024')

  expect(await screen.findByText('Trang quản trị')).toBeInTheDocument()
})

test('phiên hết hạn thì đăng nhập lại quay về đúng trang đang mở của vai trò đó', async () => {
  vi.mocked(authApi.login).mockResolvedValue({
    access_token: 'token-123',
    token_type: 'bearer',
    expires_in: 3600,
    user: student,
  })
  renderLogin('/workspace/quiz')
  fillAndSubmit('hieu.lq235711', 'Hust@2024')

  expect(await screen.findByText('Trang ôn tập')).toBeInTheDocument()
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

describe('quên mật khẩu', () => {
  beforeEach(() => {
    vi.mocked(authApi.forgotPassword).mockReset()
  })

  function openForgot() {
    fireEvent.click(screen.getByRole('button', { name: 'Quên thông tin truy cập?' }))
    return screen.findByRole('textbox', { name: 'Tên đăng nhập' })
  }

  test('gửi tên đăng nhập đang nhập sẵn và báo đã gửi', async () => {
    vi.mocked(authApi.forgotPassword).mockResolvedValue({
      detail: 'Đã gửi mật khẩu mới tới ng***@gmail.com',
    })
    renderLogin()
    fireEvent.change(screen.getByLabelText(/Tên đăng nhập/), { target: { value: ' 20213342 ' } })
    expect(await openForgot()).toHaveValue('20213342')

    fireEvent.click(screen.getByRole('button', { name: 'Gửi mật khẩu mới' }))
    await waitFor(() => expect(authApi.forgotPassword).toHaveBeenCalledWith('20213342'))
    expect(await screen.findByText('Đã gửi mật khẩu mới tới ng***@gmail.com')).toBeInTheDocument()
  })

  test('bắt buộc nhập tên đăng nhập', async () => {
    renderLogin()
    await openForgot()
    fireEvent.click(screen.getByRole('button', { name: 'Gửi mật khẩu mới' }))
    expect(await screen.findByText('Nhập tên đăng nhập.')).toBeInTheDocument()
    expect(authApi.forgotPassword).not.toHaveBeenCalled()
  })

  test('tên đăng nhập không tồn tại thì báo lỗi ngay dưới ô nhập', async () => {
    vi.mocked(authApi.forgotPassword).mockRejectedValue(
      new AxiosError('Not Found', '404', undefined, undefined, {
        status: 404,
        statusText: 'Not Found',
        headers: {},
        config: { headers: new AxiosHeaders() },
        data: { detail: 'Tên đăng nhập không tồn tại' },
      }),
    )
    renderLogin()
    fireEvent.change(await openForgot(), { target: { value: 'khong-co' } })
    fireEvent.click(screen.getByRole('button', { name: 'Gửi mật khẩu mới' }))
    expect(await screen.findByText('Tên đăng nhập không tồn tại')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Gửi mật khẩu mới' })).toBeInTheDocument()
  })
})
