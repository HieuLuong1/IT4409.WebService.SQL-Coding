import { useEffect, useRef, useState } from 'react'
import { apiClient } from '@/api/client'
import { apiError } from '@/api/errors'
import type {
  DatabaseState,
  SqlResultData,
  SqlRowChanges,
  SqlTableCheck,
} from '@/features/workspace/types'

function describeCheck(check: SqlTableCheck) {
  switch (check.kind) {
    case 'rows':
      return check.beforeRowCount === check.afterRowCount
        ? `Dữ liệu thay đổi, bảng có ${check.afterRowCount} dòng.`
        : `Số dòng trong bảng ${check.beforeRowCount} → ${check.afterRowCount}.`
    case 'columns':
      return 'Cột được thêm.'
    case 'drop':
      return check.missing
        ? 'SELECT xác nhận bảng đã biến mất.'
        : 'SELECT vẫn đọc được đối tượng cùng tên.'
  }
}

function changeCell(row: (string | null)[] | null, position: number) {
  if (row === null) return '—'
  if (row[position] === '') return "''"
  return row[position] ?? 'NULL'
}

function RowChanges({ changes }: { changes: SqlRowChanges }) {
  return (
    <>
      {changes.rows.length > 0 && (
        <>
          <p className="qx-muted">
            {changes.primaryKey.length
              ? `Đối chiếu theo khóa chính (${changes.primaryKey.join(', ')}).`
              : 'Bảng thiếu khóa chính ổn định. Các dòng được đối chiếu theo nội dung.'}
          </p>
          <div className="qx-table-scroll">
            <table className="qx-table">
              <thead>
                <tr>
                  <th scope="col">Cột</th>
                  <th scope="col">Trước</th>
                  <th scope="col">Sau</th>
                </tr>
              </thead>
              {changes.rows.map(({ columns, before, after, columnsTruncated }, index) => (
                <tbody key={index}>
                  <tr>
                    <th scope="rowgroup" colSpan={3}>
                      Bản ghi {index + 1} · {before ? 1 : 0} → {after ? 1 : 0}
                    </th>
                  </tr>
                  {columns.map((column, position) => (
                    <tr key={column}>
                      <th scope="row">{column}</th>
                      <td>
                        <code className="db-change-value">{changeCell(before, position)}</code>
                      </td>
                      <td>
                        <code className="db-change-value">{changeCell(after, position)}</code>
                      </td>
                    </tr>
                  ))}
                  {columnsTruncated && (
                    <tr>
                      <td colSpan={3} className="qx-muted">
                        Chỉ hiển thị {columns.length} cột.
                      </td>
                    </tr>
                  )}
                </tbody>
              ))}
            </table>
          </div>
        </>
      )}
      {changes.rows.length < changes.count && (
        <p className="qx-muted">
          Hiển thị {changes.rows.length}/{changes.count} thay đổi dòng.
        </p>
      )}
    </>
  )
}

function AddedColumns({
  names,
  columns,
}: {
  names: string[]
  columns: DatabaseState['tables'][number]['columns'] | undefined
}) {
  return (
    <div className="qx-table-scroll">
      <table className="qx-table">
        <thead>
          <tr>
            <th scope="col">Cột</th>
            <th scope="col">Kiểu dữ liệu</th>
            <th scope="col">Trước</th>
            <th scope="col">Sau</th>
          </tr>
        </thead>
        <tbody>
          {names.map((name) => (
            <tr key={name}>
              <th scope="row">{name}</th>
              <td>{columns?.find((column) => column.name === name)?.type ?? '—'}</td>
              <td>0 · Chưa có</td>
              <td>1 · Có</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function SqlResult({
  result,
  showDatabaseChanges = true,
}: {
  result: SqlResultData | null
  showDatabaseChanges?: boolean
}) {
  if (!result) return null
  const totalRows = result.rowCount ?? result.rows.length
  const preview = result.rows.slice(0, 10)
  const checks = (result.databaseState?.tableChecks ?? []).filter(
    (check) => check.kind !== 'rows' || check.rowChanges?.count !== 0,
  )
  return (
    <div className="qx-panel qx-sql-result" role="status">
      <p>
        {result.message}
        {result.executionCode === -1 && ' (mã -1)'}
        {result.totalRows != null
          ? ` Hiển thị ${preview.length} / ${result.totalRows.toLocaleString('vi-VN')} bản ghi`
          : result.columns.length
            ? ` ${totalRows} dòng`
            : ''}
        {result.truncated ? ' (kết quả đã bị giới hạn)' : ''}
      </p>
      {showDatabaseChanges && result.databaseState && result.comparison !== 'table' && (
        <section className="db-effect-result" aria-label="Trạng thái database sau thực thi">
          <h4>Kết quả thay đổi database</h4>
          {result.databaseChanged === false && (
            <p className="qx-muted">0 thay đổi dữ liệu hoặc cấu trúc sau khi chạy.</p>
          )}
          {checks.length > 0 && (
            <ul>
              {checks.map((check) => (
                <li key={JSON.stringify([check.schema, check.name, check.kind])}>
                  <code>
                    {check.schema}.{check.name}
                  </code>{' '}
                  · {describeCheck(check)}
                  {check.kind === 'rows' && check.rowChanges && (
                    <RowChanges changes={check.rowChanges} />
                  )}
                  {check.kind === 'rows' && check.rowChanges === null && (
                    <p className="qx-muted">Bảng này chỉ có số liệu tổng hợp.</p>
                  )}
                  {check.kind === 'columns' && (
                    <AddedColumns
                      names={check.columns}
                      columns={
                        result.databaseState?.tables.find(
                          (table) => table.schema === check.schema && table.name === check.name,
                        )?.columns
                      }
                    />
                  )}
                </li>
              ))}
            </ul>
          )}
          <div className="qx-table-scroll">
            <table className="qx-table">
              <thead>
                <tr>
                  <th>Bảng / View</th>
                  <th>Cột</th>
                  <th>Số dòng</th>
                </tr>
              </thead>
              <tbody>
                {result.databaseState.tables.map((table) => (
                  <tr key={`${table.schema}.${table.name}`}>
                    <td>
                      {table.schema}.{table.name}
                    </td>
                    <td>{table.columns.map((c) => `${c.name}: ${c.type}`).join(', ')}</td>
                    <td>{table.kind === 'v' ? 'View' : table.rowCount}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
      {result.columns.length > 0 && (
        <ResultRows
          key={result.rowDataId ?? JSON.stringify([result.columns, result.rows])}
          result={result}
        />
      )}
    </div>
  )
}

/** Paging reads captured rows; it must never execute a mutating statement again. */
function ResultRows({ result }: { result: SqlResultData }) {
  const [page, setPage] = useState({ offset: 0, rows: result.rows.slice(0, 10) })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const request = useRef<AbortController | null>(null)
  useEffect(() => () => request.current?.abort(), [])
  const total = result.rowCount ?? result.rows.length
  const available = result.rowDataId ? total : result.rows.length
  // Table-data viewers already have server pagination outside this component.
  const external = 'offset' in result
  async function move(offset: number) {
    if (busy) return
    setError('')
    if (!result.rowDataId) {
      setPage({ offset, rows: result.rows.slice(offset, offset + 10) })
      return
    }
    request.current?.abort()
    const controller = new AbortController()
    request.current = controller
    setBusy(true)
    try {
      const { data } = await apiClient.get<{ rows: unknown[][] }>(
        `/workspace/result-rows/${result.rowDataId}`,
        { params: { offset, limit: 10 }, signal: controller.signal },
      )
      if (!controller.signal.aborted) setPage({ offset, rows: data.rows })
    } catch (e) {
      if (!controller.signal.aborted) setError(apiError(e))
    } finally {
      if (!controller.signal.aborted) setBusy(false)
    }
  }
  return (
    <>
      <div className="qx-table-scroll" aria-busy={busy}>
        <table className="qx-table">
          <thead>
            <tr>
              {result.columns.map((column, i) => (
                <th key={i}>{column}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {page.rows.map((row, i) => (
              <tr key={page.offset + i}>
                {row.map((value, j) => (
                  <td key={j}>
                    {value === null
                      ? 'NULL'
                      : typeof value === 'object'
                        ? JSON.stringify(value)
                        : String(value)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!external && total > 10 && (
        <nav className="sql-result-pagination" aria-label="Phân trang kết quả">
          <span>
            {page.rows.length ? page.offset + 1 : 0}–{page.offset + page.rows.length}/
            {total.toLocaleString('vi-VN')}
          </span>
          <div>
            <button
              type="button"
              className="qx-btn"
              disabled={busy || page.offset === 0}
              onClick={() => void move(Math.max(0, page.offset - 10))}
            >
              Trước
            </button>
            <button
              type="button"
              className="qx-btn"
              disabled={busy || page.offset + page.rows.length >= available}
              onClick={() => void move(page.offset + 10)}
            >
              {busy ? 'Đang tải…' : 'Tiếp'}
            </button>
          </div>
        </nav>
      )}
      {!external && !result.rowDataId && total > result.rows.length && (
        <p className="qx-muted">
          Kết quả cũ chỉ lưu {result.rows.length} dòng đầu; chưa có dữ liệu các trang tiếp theo.
        </p>
      )}
      {error && <p role="alert">{error}</p>}
    </>
  )
}
