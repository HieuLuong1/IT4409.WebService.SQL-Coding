import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { SqlResult } from './SqlResult'

describe('SQL result preview', () => {
  it('shows ten rows and the full result count', () => {
    render(
      <SqlResult
        result={{
          columns: ['id'],
          rows: Array.from({ length: 20 }, (_, i) => [i + 1]),
          rowCount: 1200,
          truncated: false,
          message: 'Thành công',
        }}
      />,
    )
    expect(screen.getByText(/1200 dòng/)).toHaveTextContent('chỉ hiển thị 10 dòng đầu')
    expect(screen.getAllByRole('row')).toHaveLength(11)
    expect(screen.queryByRole('cell', { name: '11' })).not.toBeInTheDocument()
  })
})
