import type { ReactNode } from 'react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { Icon } from '@/components/queryx/Icon'
import { apiError, workspaceApi } from '@/features/rooms/model'
import type {
  DatabaseInspection,
  DatabasePage,
  DatabaseTable,
  PracticeDatabase,
  SqlResultData,
} from '@/features/rooms/model'
import { SqlResult } from './SqlResult'
import './database-inspector.css'

function formatBytes(value: number | null) {
  if (value === null) return '—'
  if (value === 0) return '0 B'
  const units = ['B', 'KiB', 'MiB', 'GiB', 'TiB']
  const exponent = Math.min(Math.floor(Math.log(value) / Math.log(1024)), units.length - 1)
  return `${new Intl.NumberFormat('vi-VN', { maximumFractionDigits: exponent ? 2 : 0 }).format(value / 1024 ** exponent)} ${units[exponent]}`
}

export function DatabaseInspector({
  database,
  editable = false,
  initialTab = 'tables',
  questionsPanel,
  questionCount = 0,
}: {
  database: PracticeDatabase
  editable?: boolean
  initialTab?: 'tables' | 'questions'
  questionsPanel?: ReactNode
  questionCount?: number
}) {
  const [tab, setTab] = useState<'tables' | 'sql' | 'storage' | 'questions'>(initialTab)
  const [inspection, setInspection] = useState<DatabaseInspection | null>(null)
  const [query, setQuery] = useState('SELECT current_database();')
  const [result, setResult] = useState<SqlResultData | null>(null)
  const [selected, setSelected] = useState('')
  const [page, setPage] = useState<DatabasePage | null>(null)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [reading, setReading] = useState(false)
  const fileInput = useRef<HTMLInputElement>(null)
  const pageRequest = useRef<symbol | null>(null)
  const tableKey = (table: DatabaseTable) => JSON.stringify([table.schema, table.name])
  const activeTable = inspection?.tables.find((t) => tableKey(t) === selected)
  const refresh = useCallback(async () => {
    const data = await workspaceApi.databaseInspect(database.id)
    setInspection(data)
    setSelected((previous) =>
      data.tables.some((t) => JSON.stringify([t.schema, t.name]) === previous)
        ? previous
        : data.tables[0]
          ? JSON.stringify([data.tables[0].schema, data.tables[0].name])
          : '',
    )
    return data
  }, [database.id])
  useEffect(() => {
    if (!editable) return
    let active = true
    workspaceApi
      .databaseInspect(database.id)
      .then((data) => {
        if (!active) return
        setInspection(data)
        setSelected(data.tables[0] ? tableKey(data.tables[0]) : '')
      })
      .catch((e) => {
        if (active) setError(apiError(e))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
      pageRequest.current = null
    }
  }, [database.id, editable])

  async function loadPage(offset = 0) {
    if (!activeTable) return
    const request = Symbol()
    pageRequest.current = request
    setBusy(true)
    setError('')
    setPage(null)
    try {
      const data = await workspaceApi.databaseData(
        database.id,
        activeTable.schema,
        activeTable.name,
        offset,
      )
      if (request === pageRequest.current) setPage(data)
    } catch (e) {
      if (request === pageRequest.current) setError(apiError(e))
    } finally {
      if (request === pageRequest.current) setBusy(false)
    }
  }
  async function execute(initialize = false) {
    setBusy(true)
    setError('')
    setNotice('')
    setResult(null)
    setPage(null)
    try {
      if (initialize) {
        await workspaceApi.databaseInitialize(database.id, query)
        setNotice('Đã chuẩn bị database và chạy SQL đầu vào.')
      } else {
        setResult(await workspaceApi.databaseRun(database.id, query))
      }
      await refresh()
    } catch (e) {
      setError(apiError(e))
    } finally {
      setBusy(false)
    }
  }
  async function importSql(file: File | undefined) {
    if (!file) return
    if (!file.name.toLowerCase().endsWith('.sql')) return setError('Vui lòng chọn tệp .sql.')
    if (file.size > 100000)
      return setError('Tệp SQL tối đa 100 KB. Có thể chia dữ liệu thành nhiều tệp.')
    setReading(true)
    setError('')
    try {
      setQuery(await file.text())
      setNotice(`Đã nạp ${file.name}. Bấm chạy để áp dụng vào DB mẫu.`)
      setResult(null)
    } catch {
      setError('Không đọc được tệp SQL.')
    } finally {
      setReading(false)
    }
  }
  const disabled = busy || reading || loading
  if (!editable) return <p>Database đầu vào được sao chép riêng khi bắt đầu lượt làm.</p>
  return (
    <div className="qx-database-inspector db-manager">
      <div className="db-toolbar">
        <div className="db-manager-top">
          <span className={`db-state ${inspection?.available ? 'ready' : ''}`}>
            <Icon name="database" size={15} />
            {loading
              ? 'Đang kết nối…'
              : inspection
                ? inspection.available
                  ? 'Sẵn sàng'
                  : 'Chưa có DB trên máy chủ này'
                : 'Chưa kết nối được'}
          </span>
          <button
            className="qx-btn"
            disabled={disabled}
            onClick={async () => {
              setBusy(true)
              setError('')
              try {
                await refresh()
                setPage(null)
              } catch (e) {
                setError(apiError(e))
              } finally {
                setBusy(false)
              }
            }}
          >
            <Icon name="refresh" size={14} />
            Làm mới
          </button>
        </div>
        <div className="rm-tabs db-tabs" role="tablist" aria-label="Quản lý database">
          {(
            [
              ['tables', 'Bảng & dữ liệu'],
              ['sql', 'Chạy SQL'],
              ['storage', 'Dung lượng'],
              ...(questionsPanel ? [['questions', `Câu hỏi (${questionCount})`] as const] : []),
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              role="tab"
              id={`db-tab-${key}`}
              aria-controls={`db-panel-${key}`}
              aria-selected={tab === key}
              className={`rm-tab ${tab === key ? 'active' : ''}`}
              onClick={() => setTab(key)}
            >
              {label}
            </button>
          ))}
        </div>
      </div>
      {error && (
        <div className="qx-alert error" role="alert">
          {error}
        </div>
      )}
      {notice && (
        <div className="qx-alert info" role="status">
          {notice}
        </div>
      )}
      <div role="tabpanel" id={`db-panel-${tab}`} aria-labelledby={`db-tab-${tab}`}>
        {tab === 'questions' && questionsPanel}
        {tab === 'tables' && (
          <>
            {loading ? (
              <p role="status">Đang đọc cấu trúc database…</p>
            ) : !inspection ? (
              <div className="db-empty">Không đọc được cấu trúc. Bấm Làm mới để thử lại.</div>
            ) : !inspection.available ? (
              <div className="db-empty">
                <p>Chưa có dữ liệu để khám phá.</p>
                <button className="qx-btn" onClick={() => setTab('sql')}>
                  Chuẩn bị database
                </button>
              </div>
            ) : !inspection.tables.length ? (
              <div className="db-empty">
                Database đang rỗng. Chuyển sang Chạy SQL để tạo bảng và thêm dữ liệu.
              </div>
            ) : (
              <div className="db-explorer">
                <nav className="db-table-list" aria-label="Các bảng dữ liệu">
                  {inspection.tables.map((t) => (
                    <button
                      key={tableKey(t)}
                      disabled={busy}
                      aria-pressed={selected === tableKey(t)}
                      onClick={() => {
                        pageRequest.current = null
                        setSelected(tableKey(t))
                        setPage(null)
                        setError('')
                      }}
                    >
                      <strong>{t.name}</strong>
                      <span>
                        {t.schema} · {formatBytes(t.bytes)}
                      </span>
                    </button>
                  ))}
                </nav>
                {activeTable && (
                  <div className="db-table-detail">
                    <div className="db-section-heading">
                      <h3>
                        {activeTable.schema}.{activeTable.name}
                      </h3>
                      <button
                        className="qx-btn"
                        disabled={disabled}
                        onClick={() => void loadPage()}
                      >
                        Xem dữ liệu
                      </button>
                    </div>
                    <div className="qx-table-scroll">
                      <table className="qx-table db-structure-table">
                        <thead>
                          <tr>
                            <th>Cột</th>
                            <th>Kiểu dữ liệu</th>
                            <th>Cho phép NULL</th>
                            <th>Mặc định</th>
                          </tr>
                        </thead>
                        <tbody>
                          {activeTable.columns.map((c) => (
                            <tr key={c.name}>
                              <td>
                                <code>{c.name}</code>
                              </td>
                              <td>{c.type}</td>
                              <td>{c.nullable ? 'Có' : 'Không'}</td>
                              <td>
                                <code>{c.default || '—'}</code>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                    {page && (
                      <>
                        <SqlResult result={page} />
                        <div className="db-pagination">
                          <span>
                            {page.rows.length
                              ? `Dòng ${page.offset + 1}–${page.offset + page.rows.length}`
                              : 'Chưa có dòng dữ liệu'}
                          </span>
                          <div>
                            <button
                              className="qx-btn"
                              disabled={disabled || page.offset === 0}
                              onClick={() => void loadPage(Math.max(0, page.offset - page.limit))}
                            >
                              Trước
                            </button>
                            <button
                              className="qx-btn"
                              disabled={disabled || !page.hasNext}
                              onClick={() => void loadPage(page.offset + page.limit)}
                            >
                              Tiếp
                            </button>
                          </div>
                        </div>
                      </>
                    )}
                    <div className="db-additional-details">
                      {activeTable.constraints.length > 0 && (
                        <details className="db-details">
                          <summary>Khóa và ràng buộc ({activeTable.constraints.length})</summary>
                          {activeTable.constraints.map((c) => (
                            <div key={c.name}>
                              <strong>{c.name}</strong>
                              <code>{c.definition}</code>
                            </div>
                          ))}
                        </details>
                      )}
                      {activeTable.indexes.length > 0 && (
                        <details className="db-details">
                          <summary>Index ({activeTable.indexes.length})</summary>
                          {activeTable.indexes.map((i) => (
                            <div key={i.name}>
                              <strong>
                                {i.name} · {formatBytes(i.bytes)}
                              </strong>
                              <code>{i.definition}</code>
                            </div>
                          ))}
                        </details>
                      )}
                    </div>
                  </div>
                )}
              </div>
            )}
            {inspection?.tablesTruncated && (
              <p className="qx-muted">
                Chỉ hiển thị 200 bảng đầu. Tổng dung lượng vẫn tính toàn bộ DB.
              </p>
            )}
          </>
        )}
        {tab === 'sql' && (
          <div className="db-sql-panel">
            <div className="db-section-heading">
              <label htmlFor="db-management-query">SQL quản lý DB mẫu</label>
              <button
                className="qx-btn"
                disabled={disabled}
                onClick={() => fileInput.current?.click()}
              >
                <Icon name="upload" size={14} />
                Nhập .sql
              </button>
            </div>
            <input
              ref={fileInput}
              type="file"
              hidden
              accept=".sql"
              aria-label="Tệp SQL quản lý database"
              onChange={(e) => {
                void importSql(e.target.files?.[0])
                e.target.value = ''
              }}
            />
            <textarea
              id="db-management-query"
              className="qx-code-input"
              rows={9}
              value={query}
              disabled={disabled}
              spellCheck={false}
              onChange={(e) => {
                setQuery(e.target.value)
                setNotice('')
              }}
            />
            <p className="qx-muted">
              SQL được áp dụng vào DB mẫu. Sandbox đã tạo trước đó giữ bản sao riêng.
            </p>
            <div className="qx-database-actions">
              {inspection?.available ? (
                <button
                  className="qx-btn primary"
                  disabled={disabled || !query.trim()}
                  onClick={() => void execute()}
                >
                  <Icon name="play" size={14} />
                  Chạy trên DB mẫu
                </button>
              ) : inspection?.available === false ? (
                <button
                  className="qx-btn primary"
                  disabled={disabled || !query.trim()}
                  onClick={() => void execute(true)}
                >
                  Chuẩn bị DB chưa có trên Docker
                </button>
              ) : null}
            </div>
            <SqlResult result={result} />
          </div>
        )}
        {tab === 'storage' && (
          <div className="db-storage-panel">
            <div className="db-metrics">
              {[
                ['Tổng DB', formatBytes(inspection?.databaseBytes ?? null)],
                ['Dữ liệu bảng', formatBytes(inspection?.available ? inspection.dataBytes : null)],
                ['Index', formatBytes(inspection?.available ? inspection.indexBytes : null)],
                ['Số bảng', inspection?.available ? inspection.tableCount : '—'],
              ].map(([label, value]) => (
                <div key={label}>
                  <span>{label}</span>
                  <strong>{value}</strong>
                </div>
              ))}
            </div>
            <p className="qx-muted">
              Dung lượng trên ổ đĩa, không phải RAM. Tổng DB gồm cả dữ liệu hệ thống; số dòng dưới
              đây là ước tính của PostgreSQL.
            </p>
            {inspection?.available && (
              <div className="qx-table-scroll">
                <table className="qx-table">
                  <thead>
                    <tr>
                      <th>Bảng</th>
                      <th>Dòng ước tính</th>
                      <th>Dữ liệu</th>
                      <th>Index</th>
                      <th>Tổng</th>
                    </tr>
                  </thead>
                  <tbody>
                    {inspection.tables.map((t) => (
                      <tr key={tableKey(t)}>
                        <td>
                          {t.schema}.{t.name}
                        </td>
                        <td>{t.estimatedRows ?? 'Chưa thống kê'}</td>
                        <td>{formatBytes(t.dataBytes)}</td>
                        <td>{formatBytes(t.indexBytes)}</td>
                        <td>{formatBytes(t.bytes)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <details className="db-details">
              <summary>Lưu trữ và khôi phục</summary>
              <p>
                DB mẫu được giữ trên volume PostgreSQL của máy chủ. Dừng container không xóa volume.
                Bản sao lưu cần được giữ ở nơi khác máy chủ để khôi phục khi mất ổ đĩa.
              </p>
              <p>Xuất và khôi phục bản sao lưu hiện do người quản trị server thực hiện.</p>
            </details>
          </div>
        )}
      </div>
    </div>
  )
}
