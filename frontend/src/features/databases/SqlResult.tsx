import type { SqlResultData, SqlTableCheck } from '@/features/rooms/model'

function describeCheck(check: SqlTableCheck) {
  switch (check.kind) {
    case 'rows':
      return check.beforeRowCount === check.afterRowCount
        ? `SELECT ghi nhận dữ liệu đã thay đổi, còn ${check.afterRowCount} dòng.`
        : `SELECT ghi nhận ${check.afterRowCount} dòng sau khi chạy, trước đó có ${check.beforeRowCount} dòng.`
    case 'columns':
      return `SELECT tìm thấy cột mới ${check.columns.join(', ')}.`
    case 'drop':
      return check.missing
        ? 'SELECT xác nhận bảng đã biến mất.'
        : 'SELECT vẫn đọc được đối tượng cùng tên.'
  }
}

export function SqlResult({ result }: { result: SqlResultData | null }) {
  if (!result) return null
  const totalRows = result.rowCount ?? result.rows.length
  const preview = result.rows.slice(0, 10)
  const checks = result.databaseState?.tableChecks ?? []
  return (
    <div className="qx-panel qx-sql-result" role="status">
      <p>
        {result.message} {result.columns.length ? `${totalRows} dòng` : ''}
        {result.executionCode === -1 && ' (mã -1)'}
        {result.message}{' '}
        {result.totalRows != null
          ? `Hiển thị ${preview.length} / ${result.totalRows.toLocaleString('vi-VN')} bản ghi`
          : result.columns.length
            ? `${totalRows} dòng`
            : ''}
        {result.truncated || totalRows > 10 ? ' (chỉ hiển thị 10 dòng đầu)' : ''}.
      </p>
      {result.databaseState && result.comparison !== 'table' && (
        <section className="db-effect-result" aria-label="Trạng thái database sau thực thi">
          <h4>Kết quả thay đổi database</h4>
          {checks.length > 0 && (
            <ul>
              {checks.map((check) => (
                <li key={JSON.stringify([check.schema, check.name, check.kind])}>
                  <code>
                    {check.schema}.{check.name}
                  </code>{' '}
                  · {describeCheck(check)}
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
        <table className="qx-table">
          <thead>
            <tr>
              {result.columns.map((c, i) => (
                <th key={i}>{c}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {preview.map((row, i) => (
              <tr key={i}>
                {row.map((v, j) => (
                  <td key={j}>
                    {v === null ? 'NULL' : typeof v === 'object' ? JSON.stringify(v) : String(v)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  )
}
