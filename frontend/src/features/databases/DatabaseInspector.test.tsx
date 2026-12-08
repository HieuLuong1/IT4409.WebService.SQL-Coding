import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { workspaceApi } from '@/features/rooms/model'
import type { DatabaseInspection } from '@/features/rooms/model'
import { DatabaseInspector } from './DatabaseInspector'

vi.mock('@/features/rooms/model', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/features/rooms/model')>()
  return {
    ...real,
    workspaceApi: {
      databaseInspect: vi.fn(),
      databaseData: vi.fn(),
      databaseRun: vi.fn(),
      databaseInitialize: vi.fn(),
    },
  }
})
const database = { id: '3', databaseName: 'library_demo', note: '' }
const inspection: DatabaseInspection = {
  databaseName: 'library_demo',
  available: true,
  databaseBytes: 8192000,
  dataBytes: 8192,
  indexBytes: 16384,
  tableCount: 1,
  tablesTruncated: false,
  tables: [
    {
      schema: 'library_demo',
      name: 'books',
      bytes: 24576,
      dataBytes: 8192,
      indexBytes: 16384,
      estimatedRows: null,
      columns: [{ name: 'id', type: 'integer', nullable: false, default: null }],
      constraints: [{ name: 'books_pkey', type: 'p', definition: 'PRIMARY KEY (id)' }],
      indexes: [
        {
          name: 'books_pkey',
          definition: 'CREATE UNIQUE INDEX books_pkey ON books(id)',
          bytes: 16384,
        },
      ],
    },
  ],
}
beforeEach(() => {
  vi.resetAllMocks()
  vi.mocked(workspaceApi.databaseInspect).mockResolvedValue(structuredClone(inspection))
})
afterEach(cleanup)

it('khám phá cấu trúc và phân trang dữ liệu mà không cần viết SQL', async () => {
  vi.mocked(workspaceApi.databaseData).mockImplementation(
    async (_id, _schema, _table, offset = 0) => ({
      columns: ['id'],
      rows: Array.from({ length: offset ? 3 : 20 }, (_, n) => [offset + n + 1]),
      offset,
      limit: 20,
      hasNext: offset === 0,
      truncated: false,
      message: 'Dữ liệu mẫu.',
    }),
  )
  render(<DatabaseInspector database={database} editable />)
  await screen.findByRole('heading', { name: 'library_demo.books' })
  expect(screen.getByText('integer')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Xem dữ liệu' }))
  await screen.findByText('Dòng 1–20')
  fireEvent.click(screen.getByRole('button', { name: 'Tiếp' }))
  await screen.findByText('Dòng 21–23')
  expect(workspaceApi.databaseData).toHaveBeenLastCalledWith('3', 'library_demo', 'books', 20)
  expect(screen.getByRole('button', { name: 'Tiếp' })).toBeDisabled()
  fireEvent.click(screen.getByRole('tab', { name: 'Dung lượng' }))
  expect(screen.getByText('7,81 MiB')).toBeInTheDocument()
  expect(screen.getByText('Chưa thống kê')).toBeInTheDocument()
})

it('nhập file SQL chỉ điền editor, bấm chạy mới thực thi và đọc lại cấu trúc', async () => {
  vi.mocked(workspaceApi.databaseRun).mockResolvedValue({
    columns: ['count'],
    rows: [[1]],
    truncated: false,
    message: 'Thành công',
  })
  render(<DatabaseInspector database={database} editable />)
  await screen.findByRole('heading', { name: 'library_demo.books' })
  fireEvent.click(screen.getByRole('tab', { name: 'Chạy SQL' }))
  const file = new File(['SELECT 1'], 'demo.sql', { type: 'text/plain' })
  Object.defineProperty(file, 'text', { value: async () => 'SELECT 1' })
  fireEvent.change(screen.getByLabelText('Tệp SQL quản lý database'), { target: { files: [file] } })
  await waitFor(() => expect(screen.getByLabelText('SQL quản lý DB mẫu')).toHaveValue('SELECT 1'))
  expect(workspaceApi.databaseRun).not.toHaveBeenCalled()
  fireEvent.click(screen.getByRole('button', { name: 'Chạy trên DB mẫu' }))
  await screen.findByText('count')
  expect(workspaceApi.databaseRun).toHaveBeenCalledWith('3', 'SELECT 1')
  expect(workspaceApi.databaseInspect).toHaveBeenCalledTimes(2)
})

it('chuẩn bị DB chưa có rồi chuyển sang chế độ chạy DB hiện hữu', async () => {
  vi.mocked(workspaceApi.databaseInspect).mockResolvedValueOnce({
    ...inspection,
    available: false,
    databaseBytes: null,
    tableCount: 0,
    tables: [],
  })
  vi.mocked(workspaceApi.databaseInitialize).mockResolvedValue({ message: 'OK' })
  render(<DatabaseInspector database={database} editable />)
  fireEvent.click(await screen.findByRole('button', { name: 'Chuẩn bị database' }))
  fireEvent.change(screen.getByLabelText('SQL quản lý DB mẫu'), {
    target: { value: 'CREATE TABLE books(id int)' },
  })
  fireEvent.click(screen.getByRole('button', { name: 'Chuẩn bị DB chưa có trên Docker' }))
  await screen.findByRole('button', { name: 'Chạy trên DB mẫu' })
  expect(workspaceApi.databaseInitialize).toHaveBeenCalledWith('3', 'CREATE TABLE books(id int)')
  expect(workspaceApi.databaseRun).not.toHaveBeenCalled()
})

it('xem chi tiết từ phòng chỉ đọc cấu trúc và không hiện thao tác thay đổi DB', async () => {
  render(<DatabaseInspector database={database} editable readOnly />)
  await screen.findByRole('heading', { name: 'library_demo.books' })
  expect(screen.getByText('integer')).toBeInTheDocument()
  expect(screen.queryByRole('tab', { name: 'Chạy SQL' })).not.toBeInTheDocument()
  expect(workspaceApi.databaseRun).not.toHaveBeenCalled()
  expect(workspaceApi.databaseInitialize).not.toHaveBeenCalled()
})
