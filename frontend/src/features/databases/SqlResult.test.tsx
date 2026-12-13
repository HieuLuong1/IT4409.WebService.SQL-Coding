
import { fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { apiClient } from '@/api/client'
import { SqlResult } from './SqlResult'

describe('SQL result pagination', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  // Test 1: Hiển thị 10 dòng đầu và tổng số bản ghi.
  it('shows the first ten rows and the full result count', () => {
    render(
      <SqlResult
        result={{
          columns: ['id'],
          rows: Array.from({ length: 20 }, (_, i) => [i + 1]),
          rowCount: 20,
          truncated: false,
          message: 'Thành công',
        }}
      />,
    )

    expect(screen.getByText(/20 dòng/)).toBeInTheDocument()
    expect(screen.getAllByRole('row')).toHaveLength(11)
    expect(screen.getByRole('cell', { name: '1' })).toBeInTheDocument()
    expect(screen.getByRole('cell', { name: '10' })).toBeInTheDocument()
    expect(screen.queryByRole('cell', { name: '11' })).not.toBeInTheDocument()

    expect(screen.getByText('1–10/20')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Trước' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Tiếp' })).toBeEnabled()
  })

  // Test 2: Chuyển trang và quay lại trang trước.
  it('navigates between result pages', () => {
    render(
      <SqlResult
        result={{
          columns: ['id'],
          rows: Array.from({ length: 20 }, (_, i) => [i + 1]),
          rowCount: 20,
          truncated: false,
          message: 'Thành công',
        }}
      />,
    )

    fireEvent.click(screen.getByRole('button', { name: 'Tiếp' }))

    expect(screen.getByText('11–20/20')).toBeInTheDocument()
    expect(screen.getAllByRole('row')).toHaveLength(11)
    expect(screen.getByRole('cell', { name: '11' })).toBeInTheDocument()
    expect(screen.getByRole('cell', { name: '20' })).toBeInTheDocument()
    expect(screen.queryByRole('cell', { name: '1' })).not.toBeInTheDocument()

    expect(screen.getByRole('button', { name: 'Trước' })).toBeEnabled()
    expect(screen.getByRole('button', { name: 'Tiếp' })).toBeDisabled()

    fireEvent.click(screen.getByRole('button', { name: 'Trước' }))

    expect(screen.getByText('1–10/20')).toBeInTheDocument()
    expect(screen.getByRole('cell', { name: '1' })).toBeInTheDocument()
    expect(screen.queryByRole('cell', { name: '11' })).not.toBeInTheDocument()

    expect(screen.getByRole('button', { name: 'Trước' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Tiếp' })).toBeEnabled()
  })

  // Test 3: Không cần phân trang khi kết quả có ít dòng.
  it('does not show pagination for ten rows or fewer', () => {
    render(
      <SqlResult
        result={{
          columns: ['id'],
          rows: [[1], [2], [3], [4], [5]],
          rowCount: 5,
          truncated: false,
          message: 'Thành công',
        }}
      />,
    )

    expect(screen.getByText(/5 dòng/)).toBeInTheDocument()
    expect(screen.getAllByRole('row')).toHaveLength(6)

    expect(
      screen.queryByRole('navigation', { name: 'Phân trang kết quả' }),
    ).not.toBeInTheDocument()
  })

  // Test 4: Kết quả cũ chỉ lưu một phần dữ liệu.
  it('limits pagination to stored rows for legacy results', () => {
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

    expect(screen.getByText(/1200 dòng/)).toBeInTheDocument()

    expect(
      screen.getByText(/Kết quả cũ chỉ lưu 20 dòng đầu/),
    ).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Tiếp' }))

    expect(screen.getByRole('cell', { name: '20' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Tiếp' })).toBeDisabled()
  })

  // Test 5: Lấy dữ liệu trang tiếp theo từ kết quả đã lưu trên server.
  it('fetches the next page using the stored result ID', async () => {
    const get = vi.spyOn(apiClient, 'get').mockResolvedValueOnce({
      data: {
        rows: Array.from({ length: 10 }, (_, i) => [i + 11]),
      },
    })

    render(
      <SqlResult
        result={{
          columns: ['id'],
          rows: Array.from({ length: 10 }, (_, i) => [i + 1]),
          rowCount: 1200,
          rowDataId: 'result-123',
          truncated: false,
          message: 'Thành công',
        }}
      />,
    )

    expect(screen.getByRole('cell', { name: '1' })).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Tiếp' }))

    expect(
      await screen.findByRole('cell', { name: '11' }),
    ).toBeInTheDocument()

    expect(get).toHaveBeenCalledTimes(1)
    expect(get).toHaveBeenCalledWith(
      '/workspace/result-rows/result-123',
      expect.objectContaining({
        params: {
          offset: 10,
          limit: 10,
        },
      }),
    )

    expect(screen.getAllByRole('row')).toHaveLength(11)
    expect(screen.queryByRole('cell', { name: '1' })).not.toBeInTheDocument()
  })
})
