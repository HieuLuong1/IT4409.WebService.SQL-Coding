import { useRef, useState } from 'react'
import { Icon } from '@/components/queryx/Icon'
import type { SqlDraft } from '@/features/workspace/design'

export function SqlSourceEditor({
  value,
  onChange,
  disabled = false,
}: {
  value: SqlDraft
  onChange: (patch: Partial<SqlDraft>) => void
  disabled?: boolean
}) {
  const [reading, setReading] = useState(false)
  const [error, setError] = useState('')
  const ddlFile = useRef<HTMLInputElement>(null)
  const seedFile = useRef<HTMLInputElement>(null)
  async function read(file: File | undefined, target: 'ddl' | 'seed') {
    if (!file) return
    setError('')
    if (!file.name.toLowerCase().endsWith('.sql')) return setError('Vui lòng chọn tệp .sql.')
    if (file.size > 100000) return setError('Mỗi tệp SQL tối đa 100 KB. Hãy rút gọn dữ liệu mẫu.')
    setReading(true)
    try {
      const content = await file.text()
      onChange(
        target === 'ddl'
          ? { ddl: content, ddlFile: file.name }
          : { seed: content, seedFile: file.name },
      )
    } catch {
      setError('Không đọc được tệp SQL. Vui lòng thử lại.')
    } finally {
      setReading(false)
    }
  }
  return (
    <div className="qx-sql-source">
      <div className="qx-draft-notice">
        <Icon name="edit" size={15} />
        <span>
          <strong>Cấu hình DB đầu vào</strong> · Được thực thi trên PostgreSQL Docker khi tạo
          database; Supabase chỉ lưu tên DB mẫu.
        </span>
      </div>
      {error && (
        <div className="qx-alert error" role="alert">
          {error}
        </div>
      )}
      <div className="qx-form-grid">
        <div>
          <div className="qx-source-heading">
            <span>SQL tạo bảng (DDL)</span>
            <button
              className="qx-btn"
              disabled={disabled || reading}
              onClick={() => ddlFile.current?.click()}
            >
              <Icon name="upload" size={14} />
              Nhập .sql cấu trúc
            </button>
          </div>
          <textarea
            aria-label="SQL tạo bảng (DDL)"
            className="qx-code-input"
            rows={10}
            spellCheck={false}
            disabled={disabled || reading}
            value={value.ddl}
            onChange={(e) => onChange({ ddl: e.target.value, ddlFile: undefined })}
            placeholder="Nhập CREATE TABLE, ràng buộc và các đối tượng cần có…"
          />
          <small className="qx-muted">
            {value.ddlFile || 'Có thể nhập trực tiếp hoặc chọn tệp .sql.'}
          </small>
        </div>
        <div>
          <div className="qx-source-heading">
            <span>Dữ liệu mẫu (SQL)</span>
            <button
              className="qx-btn"
              disabled={disabled || reading}
              onClick={() => seedFile.current?.click()}
            >
              <Icon name="upload" size={14} />
              Nhập .sql dữ liệu
            </button>
          </div>
          <textarea
            aria-label="Dữ liệu mẫu (SQL)"
            className="qx-code-input"
            rows={10}
            spellCheck={false}
            disabled={disabled || reading}
            value={value.seed}
            onChange={(e) => onChange({ seed: e.target.value, seedFile: undefined })}
            placeholder="Nhập INSERT INTO… (không bắt buộc)"
          />
          <small className="qx-muted">
            {value.seedFile || 'Dữ liệu mẫu là tùy chọn theo đề bài.'}
          </small>
        </div>
      </div>
      <input
        ref={ddlFile}
        aria-label="Tệp SQL cấu trúc"
        type="file"
        accept=".sql"
        hidden
        onChange={(e) => {
          void read(e.target.files?.[0], 'ddl')
          e.target.value = ''
        }}
      />
      <input
        ref={seedFile}
        aria-label="Tệp SQL dữ liệu"
        type="file"
        accept=".sql"
        hidden
        onChange={(e) => {
          void read(e.target.files?.[0], 'seed')
          e.target.value = ''
        }}
      />
      {reading && <p role="status">Đang đọc tệp…</p>}
    </div>
  )
}
