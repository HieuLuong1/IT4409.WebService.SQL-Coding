import type { SqlResultData } from '@/features/rooms/model'
export function SqlResult({ result }: { result: SqlResultData | null }) {
  if (!result) return null
  return (
    <div className="qx-panel qx-sql-result" role="status">
      <p>
        {result.message} {result.rows.length} dòng
        {result.truncated ? ' (chỉ hiển thị 500 dòng đầu)' : ''}.
      </p>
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
            {result.rows.map((row, i) => (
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
