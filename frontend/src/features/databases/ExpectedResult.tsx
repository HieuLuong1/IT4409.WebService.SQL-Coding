import type { SqlResultData } from '@/features/workspace/types'
import { SqlResult } from './SqlResult'

/** Legacy JSON stays a storage detail; teachers see an ordinary result table. */
export function ExpectedResult({ value }: { value: unknown }) {
  if (value === null || value === undefined)
    return <p className="qx-muted">Chưa lấy kết quả. Hãy chạy SQL đáp án.</p>
  if (typeof value === 'object' && !Array.isArray(value) && 'columns' in value && 'rows' in value) {
    const result = value as { columns: string[]; rows: unknown[][] }
    if (Array.isArray(result.columns) && Array.isArray(result.rows))
      return (
        <SqlResult
          result={{
            ...result,
            rowCount:
              'rowCount' in value && typeof value.rowCount === 'number'
                ? value.rowCount
                : undefined,
            ...('databaseState' in value
              ? {
                  databaseState: value.databaseState as SqlResultData['databaseState'],
                  comparison:
                    'comparison' in value
                      ? (value.comparison as SqlResultData['comparison'])
                      : undefined,
                }
              : {}),
            message: result.columns.length
              ? 'Kết quả làm đáp án.'
              : 'Lệnh hoàn thành, không trả bảng kết quả.',
            truncated: 'truncated' in value && value.truncated === true,
          }}
        />
      )
  }
  if (Array.isArray(value)) {
    const columns =
      value.length && typeof value[0] === 'object' && value[0] !== null
        ? Object.keys(value[0])
        : ['Kết quả']
    const rows = value.map((row) =>
      columns.map((c) => (typeof row === 'object' && row !== null ? row[c] : row)),
    )
    return (
      <SqlResult result={{ columns, rows, message: 'Kết quả làm đáp án.', truncated: false }} />
    )
  }
  return <p>{String(value)}</p>
}
