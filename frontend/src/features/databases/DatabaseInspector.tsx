import { useState } from 'react'
import { apiError, workspaceApi } from '@/features/rooms/model'
import type { PracticeDatabase, SqlResultData } from '@/features/rooms/model'
import { SqlResult } from './SqlResult'

export function DatabaseInspector({
  database,
  editable = false,
}: {
  database: PracticeDatabase
  editable?: boolean
}) {
  const [query, setQuery] = useState(
    "SELECT table_schema, table_name FROM information_schema.tables WHERE table_schema NOT IN ('pg_catalog', 'information_schema') ORDER BY table_schema, table_name;",
  )
  const [result, setResult] = useState<SqlResultData | null>(null)
  const [error, setError] = useState('')
  const [tables, setTables] = useState<{ schema: string; name: string }[]>([])
  const [busy, setBusy] = useState(false)
  async function execute(initialize = false) {
    setBusy(true)
    setError('')
    setResult(null)
    try {
      if (initialize) await workspaceApi.databaseInitialize(database.id, query)
      setResult(
        await workspaceApi.databaseRun(
          database.id,
          initialize
            ? "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public' ORDER BY table_name"
            : query,
        ),
      )
    } catch (error) {
      setError(apiError(error))
    } finally {
      setBusy(false)
    }
  }
  async function inspect() {
    setBusy(true)
    setError('')
    try {
      const response = await workspaceApi.databaseRun(
        database.id,
        "SELECT table_schema,table_name,column_name,data_type FROM information_schema.columns WHERE table_schema NOT IN ('pg_catalog','information_schema') ORDER BY table_schema,table_name,ordinal_position",
      )
      setResult(response)
      const found = new Map<string, { schema: string; name: string }>()
      for (const row of response.rows) {
        const schema = String(row[0]),
          name = String(row[1])
        found.set(`${schema}.${name}`, { schema, name })
      }
      setTables([...found.values()])
    } catch (error) {
      setError(apiError(error))
    } finally {
      setBusy(false)
    }
  }
  if (!editable) return <p>Database đầu vào được sao chép riêng khi bắt đầu lượt làm.</p>
  return (
    <div className="qx-database-inspector">
      <p>
        DB mẫu trên Docker: <code>{database.databaseName}</code>. SQL dưới đây thay đổi DB mẫu thật;
        các lượt đã tạo giữ bản sao riêng.
      </p>
      <button className="qx-btn" disabled={busy} onClick={() => void inspect()}>
        Xem bảng và cột
      </button>
      {tables.length > 0 && (
        <label className="qx-field-label">
          Xem dữ liệu mẫu
          <select
            value=""
            onChange={(e) => {
              const table = tables[Number(e.target.value)]
              if (table)
                setQuery(
                  `SELECT * FROM "${table.schema.replaceAll('"', '""')}"."${table.name.replaceAll('"', '""')}" LIMIT 20;`,
                )
            }}
          >
            <option value="">Chọn bảng để tạo câu SELECT</option>
            {tables.map((t, i) => (
              <option key={i} value={i}>
                {t.schema}.{t.name}
              </option>
            ))}
          </select>
        </label>
      )}
      <label className="qx-field-label">
        SQL quản lý DB mẫu
        <textarea
          className="qx-code-input"
          rows={6}
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          disabled={busy}
        />
      </label>
      <div className="qx-database-actions">
        <button className="qx-btn" disabled={busy || !query.trim()} onClick={() => void execute()}>
          Chạy trên DB mẫu
        </button>
        <button
          className="qx-btn"
          disabled={busy || !query.trim()}
          onClick={() => void execute(true)}
        >
          Chuẩn bị DB chưa có trên Docker
        </button>
      </div>
      {error && (
        <div className="qx-alert error" role="alert">
          {error}
        </div>
      )}
      <SqlResult result={result} />
    </div>
  )
}
