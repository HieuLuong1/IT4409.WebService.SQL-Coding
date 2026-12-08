import { useState } from 'react'
import type { FormEvent } from 'react'
import { Navigate, useLocation, useNavigate } from 'react-router'
import type { Location } from 'react-router'
import { Icon } from '@/components/queryx/Icon'
import { authApi, loginErrorMessage } from './api'
import { ForgotPasswordModal } from './ForgotPasswordModal'
import { postLoginPath, ROLE_LABELS, saveSession, useSession } from './session'
import type { Role } from './session'
import './login.css'

const ROLE_TABS: { role: Role; label: string; icon: string }[] = [
  { role: 'student', label: 'Sinh viên', icon: 'user' },
  { role: 'teacher', label: 'Giảng viên', icon: 'book' },
  { role: 'admin', label: 'Quản trị', icon: 'settings' },
]

const USERNAME_HINT: Record<Role, { label: string; example: string }> = {
  student: { label: 'Tên đăng nhập / Mã sinh viên', example: '20213342' },
  teacher: { label: 'Tên đăng nhập / Mã giảng viên', example: 'oanh.nguyen' },
  admin: { label: 'Tên đăng nhập quản trị', example: 'admin' },
}

const ROLE_CARDS = [
  {
    code: 'SV',
    role: 'Sinh viên',
    text: 'Luyện tập SQL thực chiến, xem sơ đồ quan hệ và làm bài kiểm tra.',
  },
  {
    code: 'GV',
    role: 'Giảng viên',
    text: 'Tạo phòng thi, sinh câu hỏi với AI và giám sát gian lận trực tiếp.',
  },
  {
    code: 'QT',
    role: 'Quản trị viên',
    text: 'Quản trị tài khoản đồng bộ, phân quyền và giám sát hệ thống.',
  },
]

// Khối SQL trang trí: [loại token, chữ] — k = từ khoá, f = hàm, s = chuỗi
const SAMPLE_SQL: [string, string][][] = [
  [
    ['k', 'SELECT'],
    ['', ' s.ma_sv, s.ho_ten, '],
    ['f', 'COUNT'],
    ['', '(p.bai_lam_id) '],
    ['k', 'AS'],
    ['', ' total_queries'],
  ],
  [
    ['k', 'FROM'],
    ['', ' sinh_vien s'],
  ],
  [
    ['k', 'INNER JOIN'],
    ['', ' phong_luyen_tap p '],
    ['k', 'ON'],
    ['', ' s.ma_sv = p.ma_sv'],
  ],
  [
    ['k', 'WHERE'],
    ['', ' s.khoa_hoc = '],
    ['s', "'K66'"],
    ['k', ' AND'],
    ['', ' p.trang_thai = '],
    ['s', "'ACCEPTED'"],
  ],
  [
    ['k', 'GROUP BY'],
    ['', ' s.ma_sv, s.ho_ten '],
    ['k', 'ORDER BY'],
    ['', ' total_queries '],
    ['k', 'DESC'],
    ['', ';'],
  ],
]

export function LoginPage() {
  const session = useSession()
  const navigate = useNavigate()
  const location = useLocation()
  const [forgotOpen, setForgotOpen] = useState(false)
  const [forgotCount, setForgotCount] = useState(0)
  const [role, setRole] = useState<Role>('student')
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [remember, setRemember] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')

  const from = (location.state as { from?: Location } | null)?.from
  const fromPath = from ? `${from.pathname}${from.search}${from.hash}` : null
  if (session) return <Navigate to={postLoginPath(session.user.role, fromPath)} replace />

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (!username.trim() || !password) {
      setError('Vui lòng nhập đầy đủ tên đăng nhập và mật khẩu.')
      return
    }
    setSubmitting(true)
    setError('')
    try {
      const result = await authApi.login({ username: username.trim(), password, role, remember })
      saveSession(
        {
          token: result.access_token,
          expiresAt: Date.now() + result.expires_in * 1000,
          user: result.user,
        },
        remember,
      )
      navigate(postLoginPath(result.user.role, fromPath), { replace: true })
    } catch (err) {
      setError(loginErrorMessage(err))
      setPassword('')
    } finally {
      setSubmitting(false)
    }
  }

  const hint = USERNAME_HINT[role]
  return (
    <div className="qx-login">
      <header className="qx-login-topbar">
        <span className="qx-login-school">
          <Icon name="cap" size={15} />
          ĐẠI HỌC BÁCH KHOA HÀ NỘI • KHOA CNTT
        </span>
        <span className="qx-login-status">
          <span className="qx-login-dot" />
          Hệ thống Đào tạo &amp; Khảo thí Cơ sở Dữ liệu IT3290
        </span>
        <span className="qx-login-node">
          PostgreSQL Node: <code>hust-edu-pg16</code>
        </span>
        <span className="qx-login-help">
          <Icon name="help" size={14} />
          Trợ giúp kỹ thuật
        </span>
      </header>

      <main className="qx-login-main">
        <section className="qx-login-hero">
          <div className="qx-login-brand">
            <span className="qx-login-logo">
              <Icon name="database" size={26} />
            </span>
            <div>
              <strong>
                QueryX <span className="qx-login-version">V2.4 LTS</span>
              </strong>
              <span className="qx-login-tagline">THINK. QUERY. CONQUER.</span>
            </div>
          </div>
          <h1>
            Nền tảng Thực hành &amp; Giám sát Thi <em className="qx-login-wavy">SQL</em>{' '}
            <em>Chuẩn Học thuật</em>
          </h1>
          <p className="qx-login-lead">
            Tối ưu hóa năng lực phân tích truy vấn PostgreSQL cho sinh viên Đại học Bách khoa Hà
            Nội. Tích hợp AI hỗ trợ biên soạn trắc nghiệm, chấm bài tự động và giám sát kỳ thi thời
            gian thực.
          </p>

          <div className="qx-login-code" aria-hidden="true">
            <div className="qx-login-code-head">
              <span className="qx-login-traffic">
                <i />
                <i />
                <i />
              </span>
              <span>hust_academic_sandbox.sql</span>
              <span className="qx-login-code-live">● PostgreSQL 16.2 Active</span>
            </div>
            <pre>
              {SAMPLE_SQL.map((line, i) => (
                <code key={i}>
                  {line.map(([kind, text], j) =>
                    kind ? (
                      <span key={j} className={kind}>
                        {text}
                      </span>
                    ) : (
                      text
                    ),
                  )}
                </code>
              ))}
            </pre>
            <div className="qx-login-code-foot">
              <span>
                &gt; Query Execution Time: <b>12.4ms</b>
              </span>
              <span className="qx-login-ai">
                <Icon name="check" size={12} /> AI Verification: 100/100
              </span>
            </div>
          </div>

          <ul className="qx-login-roles">
            {ROLE_CARDS.map((card) => (
              <li key={card.code}>
                <strong>
                  <span>{card.code}</span>
                  {card.role}
                </strong>
                <p>{card.text}</p>
              </li>
            ))}
          </ul>
        </section>

        <section className="qx-login-card" aria-labelledby="qx-login-title">
          <div className="qx-login-card-head">
            <h2 id="qx-login-title">Đăng nhập tài khoản</h2>
            <span className="qx-login-internal">
              <Icon name="lock" size={12} /> Hệ thống nội bộ HUST
            </span>
          </div>
          <p className="qx-login-sub">
            Nhập thông tin xác thực do Quản trị viên cấp để truy cập đúng phân hệ.
          </p>

          <form onSubmit={submit} noValidate>
            <span className="qx-login-label" id="qx-role-label">
              Vai trò đăng nhập
            </span>
            <div className="qx-login-tabs" role="radiogroup" aria-labelledby="qx-role-label">
              {ROLE_TABS.map((tab) => (
                <button
                  key={tab.role}
                  type="button"
                  role="radio"
                  aria-checked={role === tab.role}
                  className={role === tab.role ? 'active' : ''}
                  onClick={() => {
                    setRole(tab.role)
                    setError('')
                  }}
                >
                  <Icon name={tab.icon} size={14} />
                  {tab.label}
                </button>
              ))}
            </div>

            <div className="qx-login-field">
              <label htmlFor="qx-username">
                {hint.label} <span className="req">*</span>
              </label>
              <small>Ví dụ: {hint.example}</small>
            </div>
            <div className="qx-login-input">
              <Icon name="user" size={16} />
              <input
                id="qx-username"
                name="username"
                autoComplete="username"
                autoCapitalize="none"
                spellCheck={false}
                placeholder={hint.example}
                value={username}
                onChange={(e) => setUsername(e.target.value)}
              />
            </div>

            <div className="qx-login-field">
              <label htmlFor="qx-password">
                Mật khẩu <span className="req">*</span>
              </label>
              <small>Tối thiểu 8 ký tự</small>
            </div>
            <div className="qx-login-input">
              <Icon name="lock" size={16} />
              <input
                id="qx-password"
                name="password"
                type={showPassword ? 'text' : 'password'}
                autoComplete="current-password"
                placeholder="Nhập mật khẩu"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
              <button
                type="button"
                className="qx-login-eye"
                aria-label={showPassword ? 'Ẩn mật khẩu' : 'Hiện mật khẩu'}
                onClick={() => setShowPassword(!showPassword)}
              >
                <Icon name={showPassword ? 'eye-off' : 'eye'} size={16} />
              </button>
            </div>

            <div className="qx-login-row">
              <label className="qx-login-remember">
                <input
                  type="checkbox"
                  checked={remember}
                  onChange={(e) => setRemember(e.target.checked)}
                />
                Ghi nhớ đăng nhập trên thiết bị này
              </label>
              <button
                type="button"
                className="qx-login-link"
                onClick={() => {
                  setForgotCount((count) => count + 1)
                  setForgotOpen(true)
                }}
              >
                Quên thông tin truy cập?
              </button>
            </div>

            <button type="submit" className="qx-login-submit" disabled={submitting}>
              <Icon name="login" size={16} />
              {submitting ? 'Đang xác thực…' : 'Đăng nhập hệ thống QueryX'}
            </button>
          </form>

          <div className="qx-login-feedback">
            {error && (
              <div className="qx-login-error" role="alert">
                <Icon name="alert" size={16} />
                <div>
                  <strong>Xác thực không thành công</strong>
                  <p>{error}</p>
                </div>
              </div>
            )}
            <div className="qx-login-policy">
              <p>
                <span>Chính sách:</span> Tài khoản do Admin cấp, không đăng ký tự do. Đăng nhập với
                vai trò <b>{ROLE_LABELS[role]}</b>.
              </p>
              <strong>
                Hỗ trợ:
                <br />
                IT Helpdesk
              </strong>
            </div>
          </div>
        </section>
      </main>

      <footer className="qx-login-footer">
        <p>
          <b>QueryX</b> © {new Date().getFullYear()} Đại học Bách khoa Hà Nội (HUST). Bản quyền
          thuộc về Bộ môn Hệ thống Thông tin - Viện CNTT&amp;TT.
        </p>
        <span className="qx-login-status">
          <span className="qx-login-dot" />
          Hệ thống Khảo thí IT3290 • Trực tuyến
        </span>
        <span>Điều khoản sử dụng</span>
        <span>Chính sách bảo mật phòng thi</span>
      </footer>
      <ForgotPasswordModal
        key={forgotCount}
        open={forgotOpen}
        initialUsername={username.trim()}
        onClose={() => setForgotOpen(false)}
      />
    </div>
  )
}
