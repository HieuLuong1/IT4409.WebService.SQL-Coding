import type { SqlResultData } from '@/features/rooms/model'
export function SqlResult({ result }: { result: SqlResultData | null }) {
  if (!result) return null
  const totalRows = result.rowCount ?? result.rows.length
  const preview = result.rows.slice(0, 10)
  return (
    <div className="qx-panel qx-sql-result" role="status">
      <p>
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
          <p>Đã ghi nhận cấu trúc và dữ liệu để tự động đối chiếu với đáp án.</p>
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
