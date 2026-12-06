import { useRef, useState } from 'react'
import { Button, Radio } from 'antd'
import { Icon } from '@/components/queryx/Icon'
import { readAccountFile } from './accountFile'
import { adminApi, adminError, MAX_BULK_ROWS } from './api'
import type { AccountUser, BulkCreateResult, BulkUserRow } from './api'
import { studentEmail, studentUsername } from './hust'

type BulkRole = 'student' | 'teacher'

/** Cột trong file. Sinh viên: tên đăng nhập + email tự sinh theo Teams HUST từ MSSV + họ tên. */
const COLUMNS: Record<BulkRole, string[]> = {
  student: ['MSSV', 'Họ và tên', 'Ngành học'],
  teacher: ['Tên đăng nhập', 'Họ và tên', 'Mã giảng viên / CCCD', 'Email'],
}

export type SkippedRows = BulkCreateResult['errors']

/** Tạo nhiều tài khoản từ file Excel/CSV đã tải lên. Dòng sai / trùng bị bỏ qua, dòng hợp lệ
 *  vẫn được tạo; mật khẩu được gửi thẳng tới email từng người (Admin không xem được). */
export function BulkCreateForm({
  defaultRole,
  onCreated,
  onCancel,
}: {
  defaultRole: BulkRole
  onCreated: (accounts: AccountUser[], skipped: SkippedRows) => void
  onCancel: () => void
}) {
  const inputRef = useRef<HTMLInputElement>(null)
  const [role, setRole] = useState<BulkRole>(defaultRole)
  const [rows, setRows] = useState<BulkUserRow[]>([])
  const [fileName, setFileName] = useState('')
  const [fileError, setFileError] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')
  const [rowErrors, setRowErrors] = useState<BulkCreateResult['errors']>([])
  const tooMany = rows.length > MAX_BULK_ROWS

  async function loadFile(file?: File) {
    if (!file) return
    setFileError('')
    setError('')
    setRowErrors([])
    try {
      const parsed = await readAccountFile(file)
      setRows(parsed.rows)
      setFileName(parsed.fileName)
    } catch (err) {
      setRows([])
      setFileName('')
      setFileError(err instanceof Error ? err.message : 'Không đọc được file đã chọn.')
    }
  }

  function clearFile() {
    setRows([])
    setFileName('')
    setFileError('')
    setRowErrors([])
    if (inputRef.current) inputRef.current.value = ''
  }

  async function submit() {
    setSubmitting(true)
    setError('')
    setRowErrors([])
    try {
      const result = await adminApi.bulkCreate(role, rows)
      // Không dòng nào tạo được: giữ form để sửa file. Có dòng tạo được: báo cả dòng bị bỏ qua.
      if (result.created.length === 0) setRowErrors(result.errors)
      else onCreated(result.created, result.errors)
    } catch (err) {
      setError(adminError(err))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="qx-bulk-form">
      <div className="qx-bulk-field">
        <span>Vai trò áp dụng cho toàn bộ file</span>
        <Radio.Group
          optionType="button"
          buttonStyle="solid"
          value={role}
          onChange={(event) => {
            clearFile()
            setRole(event.target.value as BulkRole)
          }}
          options={[
            { value: 'student', label: 'Sinh viên' },
            { value: 'teacher', label: 'Giảng viên' },
          ]}
        />
      </div>

      <div className="qx-bulk-field">
        <span>File danh sách tài khoản</span>
        <input
          ref={inputRef}
          className="qx-bulk-file-input"
          type="file"
          accept=".xlsx,.csv,.tsv,.txt"
          aria-label="Chọn file danh sách tài khoản"
          onChange={(event) => {
            void loadFile(event.target.files?.[0])
            event.currentTarget.value = ''
          }}
        />
        <div className="qx-bulk-upload-box">
          <span className="qx-bulk-upload-icon">
            <Icon name="upload" size={24} />
          </span>
          <div className="qx-bulk-upload-copy">
            <b>{fileName || 'Tải lên file Excel hoặc CSV'}</b>
            <small>.xlsx, .csv, .tsv, .txt · tối đa 10 MB</small>
          </div>
          <Button onClick={() => inputRef.current?.click()}>
            {fileName ? 'Chọn file khác' : 'Chọn file'}
          </Button>
        </div>
        {fileName && (
          <button type="button" className="qx-bulk-clear-file" onClick={clearFile}>
            <Icon name="close" size={13} /> Bỏ file đã chọn
          </button>
        )}
        {fileError && (
          <div className="qx-alert error" role="alert">
            {fileError}
          </div>
        )}
        <small>
          Cột: <b>{COLUMNS[role].join(' · ')}</b>.{' '}
          {role === 'student' ? 'Tên đăng nhập, email tự sinh từ MSSV.' : 'Email bắt buộc.'} Dòng
          lỗi sẽ bị bỏ qua.
        </small>
      </div>

      {rows.length > 0 && (
        <div className="qx-bulk-preview">
          <div className="qx-bulk-preview-heading">
            <div>
              <b>Xem trước dữ liệu</b>
              <small>{rows.length} tài khoản được đọc từ file</small>
            </div>
            <span className={`qx-chip ${tooMany ? 'red' : 'green'}`}>
              {tooMany ? `Vượt giới hạn ${MAX_BULK_ROWS}` : 'Đã đọc file'}
            </span>
          </div>
          <div className="qx-table-scroll">
            <table className="qx-admin-table qx-bulk-preview-table">
              <thead>
                <tr>
                  <th>#</th>
                  {COLUMNS[role].map((column) => (
                    <th key={column}>{column}</th>
                  ))}
                  {role === 'student' && <th>Tên đăng nhập / Email</th>}
                </tr>
              </thead>
              <tbody>
                {rows.slice(0, 8).map((row, index) => (
                  <tr key={`${row.username}-${index}`}>
                    <td>{index + 1}</td>
                    <td>
                      <code className="qx-username">{row.username || '—'}</code>
                    </td>
                    <td>{row.full_name || '—'}</td>
                    <td>{row.extra || '—'}</td>
                    <td>
                      {role === 'student' ? (
                        <StudentAccountPreview fullName={row.full_name} mssv={row.username} />
                      ) : (
                        row.email || '—'
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {rows.length > 8 && (
            <small className="qx-bulk-more">Đang hiển thị 8/{rows.length} dòng đầu tiên.</small>
          )}
        </div>
      )}

      {rowErrors.length > 0 && (
        <div className="qx-alert error" role="alert">
          <div>
            <b>Không có dòng nào tạo được ({rowErrors.length} dòng lỗi).</b> Sửa file rồi tải lên
            lại:
            <ul className="qx-bulk-errors">
              {rowErrors.map((item) => (
                <li key={item.row}>
                  Dòng {item.row}
                  {item.username && (
                    <>
                      {' '}
                      (<code>{item.username}</code>)
                    </>
                  )}
                  : {item.errors.join('; ')}
                </li>
              ))}
            </ul>
          </div>
        </div>
      )}
      {tooMany && (
        <div className="qx-alert error" role="alert">
          Tối đa {MAX_BULK_ROWS} tài khoản mỗi lần; hãy chia danh sách thành nhiều file.
        </div>
      )}
      {error && (
        <div className="qx-alert error" role="alert">
          {error}
        </div>
      )}

      <div className="qx-bulk-footer">
        <span className="qx-cell-sub">
          {submitting ? 'Đang tạo và gửi email…' : `${rows.length} / ${MAX_BULK_ROWS} tài khoản`}
        </span>
        <Button onClick={onCancel}>Huỷ</Button>
        <Button
          type="primary"
          loading={submitting}
          disabled={rows.length === 0 || tooMany || Boolean(fileError)}
          onClick={() => void submit()}
        >
          Tạo {rows.length || ''} tài khoản
        </Button>
      </div>
    </div>
  )
}

/** Tên đăng nhập + email sẽ được sinh cho một dòng sinh viên (xem trước; backend sinh thật). */
function StudentAccountPreview({ fullName, mssv }: { fullName: string; mssv: string }) {
  const username = studentUsername(fullName, mssv)
  if (!username) return <span className="qx-cell-sub">MSSV / họ tên chưa hợp lệ</span>
  return (
    <div>
      <code className="qx-username">{username}</code>
      <div className="qx-cell-sub">{studentEmail(username)}</div>
    </div>
  )
}
