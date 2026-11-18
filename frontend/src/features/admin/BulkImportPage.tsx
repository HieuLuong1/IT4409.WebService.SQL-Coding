import { useRef, useState } from 'react'
import type { ChangeEvent, DragEvent, FormEvent, RefObject } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { App as AntApp, Table } from 'antd'
import type { TableColumnsType } from 'antd'
import { Link } from 'react-router'
import { Icon } from '@/components/queryx/Icon'
import type { Role } from '@/features/auth/session'
import { adminApi, adminError, MAX_BULK_ROWS } from './api'
import type { AccountCreated, BulkCreateResult, BulkRowResult } from './api'
import { Chip, PageHeader, PasswordModal, RoleBadge } from './components'
import { downloadText, readAccountsFile, STUDENT_TEMPLATE, TEACHER_TEMPLATE, toCsv } from './csv'
import type { ParsedAccounts } from './csv'
import { useAdminRooms } from './queries'

const ROLE_FROM_ALIAS: Record<string, string> = {
  student: 'student',
  'sinh viên': 'student',
  'sinh vien': 'student',
  sv: 'student',
  teacher: 'teacher',
  'giảng viên': 'teacher',
  'giang vien': 'teacher',
  gv: 'teacher',
  admin: 'admin',
}

function formatSize(bytes: number): string {
  return bytes < 1024 * 1024
    ? `${Math.max(1, Math.round(bytes / 1024))} KB`
    : `${(bytes / 1048576).toFixed(1)} MB`
}

export function BulkImportPage() {
  const { message, modal } = AntApp.useApp()
  const queryClient = useQueryClient()
  const rooms = useAdminRooms()
  const fileInput = useRef<HTMLInputElement>(null)
  const quickForm = useRef<HTMLFormElement>(null)
  const [file, setFile] = useState<File | null>(null)
  const [parsed, setParsed] = useState<ParsedAccounts | null>(null)
  const [check, setCheck] = useState<BulkCreateResult | null>(null)
  const [created, setCreated] = useState<AccountCreated[] | null>(null)
  const [defaultRole, setDefaultRole] = useState<Role>('student')
  const [roomId, setRoomId] = useState<number | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [dragging, setDragging] = useState(false)
  const [onlyErrors, setOnlyErrors] = useState(false)

  const roomOptions = (rooms.data?.items ?? []).filter((room) => room.phase !== 'closed')
  const enrollRoom = roomOptions.find((room) => room.id === roomId)

  function reset() {
    setFile(null)
    setParsed(null)
    setCheck(null)
    setCreated(null)
    setError('')
    setOnlyErrors(false)
    if (fileInput.current) fileInput.current.value = ''
  }

  /** Dòng thiếu cột vai trò -> dùng vai trò mặc định đã chọn. */
  function withDefaults(rows: Record<string, string>[], role: Role) {
    return rows.map((row) => (row.role?.trim() ? row : { ...row, role }))
  }

  async function validate(data: ParsedAccounts, role = defaultRole, room = roomId) {
    setBusy(true)
    setError('')
    try {
      setCheck(await adminApi.bulk(withDefaults(data.rows, role), true, room))
    } catch (err) {
      setError(adminError(err))
      setCheck(null)
    } finally {
      setBusy(false)
    }
  }

  async function readFile(next: File) {
    setError('')
    setCreated(null)
    if (!/\.(xlsx|csv)$/i.test(next.name)) {
      setError(
        'Chỉ nhận file Excel (.xlsx) hoặc .csv. File .xls cũ: mở bằng Excel rồi lưu lại dạng .xlsx.',
      )
      return
    }
    let result: ParsedAccounts
    try {
      result = await readAccountsFile(next)
    } catch {
      setError('Không đọc được file. Kiểm tra file không bị hỏng hoặc đặt mật khẩu.')
      return
    }
    if (result.rows.length === 0) {
      setError('File không có dòng dữ liệu nào (dòng đầu tiên phải là tiêu đề cột).')
      return
    }
    if (!result.columns.includes('username')) {
      setError('Không tìm thấy cột mã định danh (MSSV / Tên đăng nhập / username).')
      return
    }
    if (result.rows.length > MAX_BULK_ROWS) {
      setError(
        `File có ${result.rows.length} dòng; mỗi lần nhập tối đa ${MAX_BULK_ROWS} dòng. Hãy chia nhỏ file.`,
      )
      return
    }
    setFile(next)
    setParsed(result)
    await validate(result)
  }

  function confirmCreate() {
    if (!parsed || !check) return
    modal.confirm({
      centered: true,
      title: `Tạo ${check.valid} tài khoản?`,
      content: enrollRoom
        ? `Tất cả tài khoản được tạo trong một lần; sinh viên được ghi danh vào phòng ${enrollRoom.code}. Mật khẩu tạm chỉ hiển thị ở bước sau.`
        : 'Tất cả tài khoản được tạo trong một lần. Mật khẩu tạm chỉ hiển thị ở bước sau — hãy tải file bàn giao ngay.',
      okText: 'Tạo tài khoản',
      cancelText: 'Huỷ',
      onOk: async () => {
        try {
          const result = await adminApi.bulk(withDefaults(parsed.rows, defaultRole), false, roomId)
          setCreated(result.created)
          void queryClient.invalidateQueries({ queryKey: ['admin'] })
          void message.success(`Đã tạo ${result.created.length} tài khoản.`)
        } catch (err) {
          void message.error(adminError(err))
          throw err
        }
      },
    })
  }

  function downloadCredentials() {
    downloadText(
      `queryx-tai-khoan-${new Date().toISOString().slice(0, 10)}.csv`,
      toCsv(
        ['username', 'role', 'full_name', 'initial_password'],
        (created ?? []).map((user) => [
          user.username,
          user.role,
          user.full_name,
          user.initial_password ?? '(mật khẩu trong file nhập)',
        ]),
      ),
    )
  }

  function onDrop(event: DragEvent) {
    event.preventDefault()
    setDragging(false)
    const dropped = event.dataTransfer.files[0]
    if (dropped) void readFile(dropped)
  }

  const columns: TableColumnsType<BulkRowResult> = [
    {
      title: '#',
      dataIndex: 'row',
      width: 56,
      render: (value: number) => String(value).padStart(2, '0'),
    },
    {
      title: 'MSSV / Mã GV',
      dataIndex: 'username',
      width: 150,
      render: (value: string | null) =>
        value ? <code className="qx-username">{value}</code> : <i className="qx-muted">trống</i>,
    },
    { title: 'Họ và tên', dataIndex: 'full_name', render: (value) => value ?? '—' },
    {
      title: 'Vai trò',
      dataIndex: 'role',
      width: 120,
      render: (value: string | null) =>
        value ? <RoleBadge role={ROLE_FROM_ALIAS[value.toLowerCase()] ?? value} /> : '—',
    },
    {
      title: 'Trạng thái thẩm định',
      dataIndex: 'errors',
      width: 260,
      render: (errors: string[]) =>
        errors.length === 0 ? (
          <Chip tone="green">
            <Icon name="check" size={12} /> Hợp lệ (sẵn sàng)
          </Chip>
        ) : (
          <ul className="qx-check-errors">
            {errors.map((text) => (
              <li key={text}>{text}</li>
            ))}
          </ul>
        ),
    },
  ]

  const createdColumns: TableColumnsType<AccountCreated> = [
    {
      title: 'Mã định danh',
      dataIndex: 'username',
      render: (value: string) => <code className="qx-username">{value}</code>,
    },
    { title: 'Họ và tên', dataIndex: 'full_name' },
    {
      title: 'Vai trò',
      dataIndex: 'role',
      width: 120,
      render: (value) => <RoleBadge role={value} />,
    },
    {
      title: 'Mật khẩu tạm',
      dataIndex: 'initial_password',
      render: (value: string | null) =>
        value ? <code className="qx-password-inline">{value}</code> : 'Theo file nhập',
    },
  ]

  const rows = check?.rows.filter((row) => !onlyErrors || row.errors.length > 0) ?? []
  const reviewing = Boolean(check && parsed && !created)

  return (
    <div className={`qx-admin-page ${reviewing ? 'has-sticky-bar' : ''}`}>
      <PageHeader
        crumbs={[
          { label: 'Cổng quản trị', to: '/admin' },
          { label: 'Người dùng & Phân quyền', to: '/admin/accounts' },
          { label: 'Tạo & nhập tài khoản' },
        ]}
        chips={
          <Chip tone="red" dot mono>
            CẤP TÀI KHOẢN · TỐI ĐA {MAX_BULK_ROWS} DÒNG MỖI LẦN
          </Chip>
        }
        title="Tạo & tiếp nhận danh sách tài khoản sinh viên & giảng viên mới"
        description="Hai phương thức: tải lên tệp Excel / CSV theo mẫu, hoặc khai báo thủ công từng người. Mọi dòng đều được kiểm tra trước khi tạo; chỉ tạo khi toàn bộ dữ liệu hợp lệ."
      />

      <div className="qx-method-tabs" role="tablist" aria-label="Phương thức tạo tài khoản">
        <button role="tab" aria-selected="true" className="active">
          <Icon name="file" size={20} />
          <span>
            <strong>Nhập danh sách hàng loạt (Excel / CSV)</strong>
            <small>Đang chọn · đối soát & cấp tài khoản tự động</small>
          </span>
        </button>
        <button
          role="tab"
          aria-selected="false"
          onClick={() => {
            quickForm.current?.scrollIntoView({ behavior: 'smooth', block: 'center' })
            quickForm.current?.querySelector('input')?.focus()
          }}
        >
          <Icon name="user-plus" size={20} />
          <span>
            <strong>Khai báo thủ công từng người</strong>
            <small>Dành cho sinh viên học ghép, giảng viên thỉnh giảng</small>
          </span>
          <Icon name="arrow" size={15} />
        </button>
      </div>

      {error && (
        <div className="qx-alert error" role="alert">
          <span>{error}</span>
        </div>
      )}

      <div className="qx-import-layout">
        <div className="qx-import-main">
          {created ? (
            <section className="qx-panel">
              <div className="qx-panel-heading">
                <h2>
                  <Icon name="check" /> Đã tạo {created.length} tài khoản
                  {enrollRoom && <Chip tone="blue">Đã ghi danh vào {enrollRoom.code}</Chip>}
                </h2>
                <div className="qx-heading-actions">
                  <button className="qx-btn" onClick={reset}>
                    <Icon name="upload" size={14} /> Nhập file khác
                  </button>
                  <button className="qx-btn primary" onClick={downloadCredentials}>
                    <Icon name="download" size={14} /> Tải file bàn giao mật khẩu
                  </button>
                </div>
              </div>
              <div className="qx-alert info">
                <span>
                  Mật khẩu tạm <b>chỉ hiển thị trên trang này</b>. Tải file bàn giao trước khi rời
                  trang, gửi riêng cho từng người và nhắc họ đổi mật khẩu sau lần đăng nhập đầu
                  tiên.
                </span>
              </div>
              <Table<AccountCreated>
                rowKey="id"
                size="small"
                columns={createdColumns}
                dataSource={created}
                pagination={{ pageSize: 50, hideOnSinglePage: true, showSizeChanger: false }}
                scroll={{ x: 600 }}
              />
            </section>
          ) : (
            <>
              <section className="qx-panel">
                <div className="qx-panel-heading">
                  <h2>
                    <Icon name="upload" /> Tải lên bảng dữ liệu học vụ
                  </h2>
                  <div className="qx-heading-actions">
                    <button
                      className="qx-btn"
                      onClick={() => downloadText('mau-sinh-vien.csv', STUDENT_TEMPLATE)}
                    >
                      <Icon name="download" size={14} /> Tải mẫu Sinh viên
                    </button>
                    <button
                      className="qx-btn"
                      onClick={() => downloadText('mau-giang-vien.csv', TEACHER_TEMPLATE)}
                    >
                      <Icon name="download" size={14} /> Tải mẫu Giảng viên
                    </button>
                  </div>
                </div>
                {file && parsed ? (
                  <div className="qx-file-card">
                    <span className="qx-file-icon">
                      <Icon name="file" size={22} />
                    </span>
                    <div>
                      <strong>{file.name}</strong>
                      <small>
                        Dung lượng: {formatSize(file.size)} · Số dòng: {parsed.rows.length} bản ghi
                      </small>
                      <small className={parsed.ignored.length ? 'warn' : 'ok'}>
                        <Icon name={parsed.ignored.length ? 'alert' : 'shield'} size={12} />{' '}
                        {parsed.ignored.length
                          ? `Bỏ qua cột không nhận diện: ${parsed.ignored.join(', ')}`
                          : `Nhận diện đủ ${parsed.columns.length} cột`}
                      </small>
                    </div>
                    <button
                      className="qx-btn"
                      disabled={busy}
                      onClick={() => void validate(parsed)}
                    >
                      <Icon name="refresh" size={14} /> Phân tích lại
                    </button>
                    <button className="qx-btn" aria-label="Bỏ file" onClick={reset}>
                      <Icon name="trash" size={14} />
                    </button>
                  </div>
                ) : (
                  <label
                    className={`qx-dropzone ${dragging ? 'dragging' : ''} ${busy ? 'busy' : ''}`}
                    onDragOver={(event) => {
                      event.preventDefault()
                      setDragging(true)
                    }}
                    onDragLeave={() => setDragging(false)}
                    onDrop={onDrop}
                  >
                    <input
                      ref={fileInput}
                      type="file"
                      accept=".xlsx,.csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,text/csv"
                      disabled={busy}
                      onChange={(event: ChangeEvent<HTMLInputElement>) => {
                        const picked = event.target.files?.[0]
                        if (picked) void readFile(picked)
                      }}
                    />
                    <span className="qx-dropzone-icon">
                      <Icon name="file" size={26} />
                    </span>
                    <strong>
                      {busy
                        ? 'Đang đối soát dữ liệu…'
                        : 'Kéo thả file danh sách sinh viên hoặc giảng viên vào đây'}
                    </strong>
                    <small>
                      Excel (.xlsx) hoặc CSV · tối đa {MAX_BULK_ROWS} dòng · hoặc bấm để chọn file
                    </small>
                  </label>
                )}
              </section>

              <section className="qx-panel">
                <div className="qx-panel-heading">
                  <h2>
                    <Icon name="settings" /> Cấu hình khởi tạo & ghi danh
                  </h2>
                </div>
                <div className="qx-config-grid">
                  <label className="qx-config-field">
                    <span>
                      Vai trò gán mặc định <code>ROLE</code>
                    </span>
                    <select
                      value={defaultRole}
                      onChange={(event) => {
                        const role = event.target.value as Role
                        setDefaultRole(role)
                        if (parsed) void validate(parsed, role)
                      }}
                    >
                      <option value="student">Sinh viên</option>
                      <option value="teacher">Giảng viên</option>
                    </select>
                    <small>Áp dụng cho dòng không có cột Vai trò.</small>
                  </label>
                  <div className="qx-config-field">
                    <span>
                      Quy tắc mật khẩu khởi tạo <code>AUTH</code>
                    </span>
                    <div className="qx-config-static">
                      <Icon name="lock" size={14} /> Tự sinh mật khẩu tạm 12 ký tự
                    </div>
                    <small>Dòng có cột Mật khẩu (≥ 8 ký tự) sẽ dùng mật khẩu đó.</small>
                  </div>
                  <label className="qx-config-field wide">
                    <span>
                      Ghi danh sinh viên vào phòng <code>PRACTICE_ROOM_MEMBERS</code>
                    </span>
                    <select
                      value={roomId ?? ''}
                      onChange={(event) => {
                        const value = event.target.value ? Number(event.target.value) : null
                        setRoomId(value)
                        if (parsed) void validate(parsed, defaultRole, value)
                      }}
                    >
                      <option value="">Không ghi danh</option>
                      {roomOptions.map((room) => (
                        <option key={room.id} value={room.id}>
                          {room.code} — {room.title}
                        </option>
                      ))}
                    </select>
                    <small>Chỉ sinh viên được ghi danh; dùng cho phòng riêng tư của một lớp.</small>
                  </label>
                </div>
              </section>

              {check && parsed && (
                <section className="qx-panel">
                  <div className="qx-panel-heading">
                    <div>
                      <h2>
                        <Icon name="list" /> Xem trước & đối soát dữ liệu học vụ
                      </h2>
                      <p className="qx-panel-sub">
                        Hệ thống đã phân tích <b>{check.rows.length} bản ghi</b> từ tệp đính kèm.
                      </p>
                    </div>
                    <div className="qx-heading-actions">
                      <Chip tone="green">
                        <Icon name="check" size={12} /> {check.valid} đạt chuẩn
                      </Chip>
                      {check.invalid > 0 && (
                        <Chip tone="amber">
                          <Icon name="alert" size={12} /> {check.invalid} cần sửa
                        </Chip>
                      )}
                    </div>
                  </div>
                  {check.invalid > 0 && (
                    <div className="qx-review-tools">
                      <span>Sửa các dòng lỗi trong file rồi bấm “Phân tích lại”.</span>
                      <label className="qx-only-errors">
                        <input
                          type="checkbox"
                          checked={onlyErrors}
                          onChange={(event) => setOnlyErrors(event.target.checked)}
                        />
                        Chỉ xem dòng cần sửa ({check.invalid})
                      </label>
                    </div>
                  )}
                  <Table<BulkRowResult>
                    rowKey="row"
                    size="small"
                    columns={columns}
                    dataSource={rows}
                    rowClassName={(row) => (row.errors.length ? 'qx-row-error' : '')}
                    pagination={{ pageSize: 20, hideOnSinglePage: true, showSizeChanger: false }}
                    scroll={{ x: 680 }}
                  />
                </section>
              )}
            </>
          )}
        </div>

        <aside className="qx-import-side">
          <QuickCreateCard formRef={quickForm} />
          <section className="qx-panel qx-rules-card">
            <h3>
              <Icon name="help" size={16} /> Quy định kiểm soát định danh
            </h3>
            <ul>
              <li>
                Mã định danh: MSSV cho sinh viên, tên đăng nhập cho giảng viên; chỉ gồm chữ không
                dấu, số và <code>. _ -</code>, tối thiểu 3 ký tự.
              </li>
              <li>Mỗi mã định danh là duy nhất trong toàn hệ thống.</li>
              <li>Giảng viên: mã định danh / CCCD không được trùng.</li>
              <li>Không tạo tài khoản Quản trị hàng loạt.</li>
              <li>Tên cột tiếng Việt như “MSSV”, “Họ và tên”, “Vai trò”, “Ngành” đều được nhận.</li>
            </ul>
            <Link className="qx-link" to="/admin/roles">
              Xem quyền của từng vai trò <Icon name="arrow" size={13} />
            </Link>
          </section>
        </aside>
      </div>

      {reviewing && check && (
        <div className="qx-sticky-bar" role="region" aria-label="Xác nhận tạo tài khoản">
          <div>
            <span className={`qx-dot ${check.invalid ? 'amber' : 'green'}`} />
            Đã đối soát:{' '}
            <b>
              {check.valid}/{check.rows.length}
            </b>{' '}
            bản ghi hợp lệ
            {enrollRoom && <span className="qx-muted"> · ghi danh vào {enrollRoom.code}</span>}
          </div>
          <button className="qx-btn" onClick={reset}>
            Huỷ bỏ
          </button>
          <button
            className="qx-btn primary"
            disabled={busy || check.invalid > 0 || check.valid === 0}
            onClick={confirmCreate}
            title={check.invalid ? 'Còn dòng lỗi, sửa file trước khi tạo' : undefined}
          >
            <Icon name="user-plus" size={15} /> Tiến hành tạo {check.valid} tài khoản
          </button>
        </div>
      )}
    </div>
  )
}

/** Khai báo nhanh 1 tài khoản (sinh viên học ghép, giảng viên thỉnh giảng). */
function QuickCreateCard({ formRef }: { formRef: RefObject<HTMLFormElement | null> }) {
  const queryClient = useQueryClient()
  const [role, setRole] = useState<'student' | 'teacher'>('student')
  const [username, setUsername] = useState('')
  const [fullName, setFullName] = useState('')
  const [extra, setExtra] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [created, setCreated] = useState<AccountCreated | null>(null)

  async function submit(event: FormEvent) {
    event.preventDefault()
    setError('')
    if (!/^[A-Za-z0-9._-]{3,100}$/.test(username.trim())) {
      setError('Mã định danh tối thiểu 3 ký tự, chỉ gồm chữ không dấu, số và . _ -')
      return
    }
    if (fullName.trim().length < 2) {
      setError('Nhập họ và tên.')
      return
    }
    setBusy(true)
    try {
      const account = await adminApi.create({
        username: username.trim(),
        role,
        full_name: fullName.trim(),
        major: role === 'student' ? extra.trim() || undefined : undefined,
        identity_id: role === 'teacher' ? extra.trim() || undefined : undefined,
      })
      setCreated(account)
      setUsername('')
      setFullName('')
      setExtra('')
      void queryClient.invalidateQueries({ queryKey: ['admin'] })
    } catch (err) {
      setError(adminError(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="qx-panel qx-quick-create">
      <div className="qx-quick-head">
        <h3>
          <Icon name="user-plus" size={18} /> Khai báo cấp tốc đơn lẻ
        </h3>
        <Chip tone="red" mono>
          30 GIÂY
        </Chip>
      </div>
      <p className="qx-panel-sub">
        Cấp nhanh 1 tài khoản cho giảng viên thỉnh giảng hoặc sinh viên bổ sung muộn.
      </p>
      <form ref={formRef} onSubmit={(event) => void submit(event)} noValidate>
        <label>
          <span>
            Mã định danh (MSSV / Mã GV) <b>*</b>
          </span>
          <input
            value={username}
            onChange={(event) => setUsername(event.target.value)}
            placeholder="Ví dụ: 20214567 hoặc hoa.le"
          />
        </label>
        <label>
          <span>
            Họ và tên <b>*</b>
          </span>
          <input
            value={fullName}
            onChange={(event) => setFullName(event.target.value)}
            placeholder="Nguyễn Văn An"
          />
        </label>
        <div className="qx-quick-row">
          <label>
            <span>Vai trò</span>
            <select
              value={role}
              onChange={(event) => setRole(event.target.value as 'student' | 'teacher')}
            >
              <option value="student">Sinh viên</option>
              <option value="teacher">Giảng viên</option>
            </select>
          </label>
          <label>
            <span>{role === 'student' ? 'Ngành học' : 'Mã GV / CCCD'}</span>
            <input
              value={extra}
              onChange={(event) => setExtra(event.target.value)}
              placeholder={role === 'student' ? 'KHMT' : 'GV0123'}
            />
          </label>
        </div>
        {error && (
          <p className="qx-alert error" role="alert">
            {error}
          </p>
        )}
        <button className="qx-btn primary block" type="submit" disabled={busy}>
          <Icon name="play" size={14} /> {busy ? 'Đang tạo…' : 'Tạo ngay'}
        </button>
      </form>
      <PasswordModal account={created} title="Đã tạo tài khoản" onClose={() => setCreated(null)} />
    </section>
  )
}
