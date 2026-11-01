import { App as AntApp } from 'antd'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { QueryXLayout } from '@/layouts/QueryXLayout'
import { RoomDetail } from './RoomDetail'
import { RoomsWorkspace } from './RoomsWorkspace'
import { StudentWorkspace } from '@/features/practice/StudentWorkspace'
import { DatabasesWorkspace } from '@/features/databases/DatabasesWorkspace'
import { roomPayload, workspaceApi } from './model'
import { DESIGN_KEY } from './design'
import type { Room } from './model'

vi.mock('./model', async (importOriginal) => {
  const real = await importOriginal<typeof import('./model')>()
  return {
    ...real,
    workspaceApi: {
      rooms: vi.fn(),
      save: vi.fn(),
      remove: vi.fn(),
      students: vi.fn(),
      join: vi.fn(),
      submit: vi.fn(),
    },
  }
})
const fixture: Room = {
  id: '1',
  code: 'SQL-01',
  name: 'Phòng PostgreSQL',
  description: 'Dữ liệu thật',
  visibility: 'public',
  status: 'open',
  duration: 60,
  startsAt: null,
  endsAt: null,
  createdAt: '2026-11-01T10:00:00',
  memberCount: 0,
  databases: [{ id: '1', schemaName: 'ecommerce_exam', note: 'Dữ liệu mẫu thương mại' }],
  questions: [
    {
      id: '1',
      content: 'Tìm khách hàng Hà Nội',
      referenceSql: 'SELECT * FROM customers',
      expectedResult: [],
      points: 2.5,
      order: 1,
      unlock: true,
    },
  ],
  submissions: [],
}
let stored: Room[] = []
function renderWorkspace(path = '/workspace') {
  return render(
    <AntApp>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/workspace" element={<QueryXLayout />}>
            <Route index element={<RoomsWorkspace />} />
            <Route path="rooms/:id" element={<RoomDetail />} />
            <Route path="student/:id" element={<StudentWorkspace />} />
            <Route path="databases" element={<DatabasesWorkspace />} />
          </Route>
        </Routes>
      </MemoryRouter>
    </AntApp>,
  )
}
beforeEach(() => {
  vi.resetAllMocks()
  localStorage.clear()
  stored = [structuredClone(fixture)]
  vi.mocked(workspaceApi.rooms).mockImplementation(async () => structuredClone(stored))
  vi.mocked(workspaceApi.save).mockImplementation(async (room) => {
    const result = { ...room, id: room.id.startsWith('new-') ? '2' : room.id }
    stored = stored.some((r) => r.id === result.id)
      ? stored.map((r) => (r.id === result.id ? result : r))
      : [result, ...stored]
    return result
  })
  vi.mocked(workspaceApi.students).mockResolvedValue([
    { id: 4, name: 'Sinh viên thử', username: 'student' },
  ])
  vi.mocked(workspaceApi.join).mockResolvedValue({ id: '8', userId: '4', roomId: '1' })
  vi.stubGlobal(
    'matchMedia',
    vi.fn().mockImplementation(() => ({
      matches: false,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    })),
  )
})
afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})
describe('QueryX PostgreSQL integration', () => {
  it('tải từ API, tạo phòng và lưu các trường database hỗ trợ', async () => {
    renderWorkspace()
    await screen.findByRole('link', { name: 'Phòng PostgreSQL' })
    fireEvent.click(screen.getByRole('button', { name: 'Tạo phòng mới' }))
    const dialog = await screen.findByRole('dialog')
    fireEvent.change(within(dialog).getByLabelText(/Tên phòng/), {
      target: { value: 'Phòng mới từ API' },
    })
    fireEvent.change(within(dialog).getByLabelText(/Chủ đề \/ kịch bản/), {
      target: { value: 'Đào vàng' },
    })
    fireEvent.change(within(dialog).getByLabelText(/Người tạo/), {
      target: { value: 'Giảng viên lớp SQL' },
    })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Tiếp tục' }))
    fireEvent.click(within(dialog).getByRole('button', { name: 'Thêm database' }))
    fireEvent.change(within(dialog).getByLabelText(/Tên schema/), {
      target: { value: 'gold_schema' },
    })
    const sqlFile = new File(['CREATE TABLE gold (id INT);'], 'gold.sql', { type: 'text/plain' })
    Object.defineProperty(sqlFile, 'text', { value: async () => 'CREATE TABLE gold (id INT);' })
    fireEvent.change(within(dialog).getByLabelText('Tệp SQL cấu trúc'), {
      target: { files: [sqlFile] },
    })
    await waitFor(() =>
      expect(within(dialog).getByRole('textbox', { name: 'SQL tạo bảng (DDL)' })).toHaveValue(
        'CREATE TABLE gold (id INT);',
      ),
    )
    fireEvent.click(within(dialog).getByRole('button', { name: 'Tiếp tục' }))
    fireEvent.click(within(dialog).getByRole('button', { name: 'Thêm câu hỏi' }))
    fireEvent.change(within(dialog).getByLabelText(/Nội dung câu hỏi/), {
      target: { value: 'Tìm tất cả vàng' },
    })
    fireEvent.change(within(dialog).getByLabelText(/SQL đáp án/), {
      target: { value: 'SELECT * FROM gold' },
    })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Lưu phòng' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(workspaceApi.save).toHaveBeenCalled()
    const saved = vi.mocked(workspaceApi.save).mock.calls[0][0]
    expect(saved.databases[0].schemaName).toBe('gold_schema')
    expect(saved.questions[0].content).toBe('Tìm tất cả vàng')
    const local = JSON.parse(localStorage.getItem(DESIGN_KEY) || '{}')['2']
    expect(local.mode).toBe('practice')
    expect(local.topic).toBe('Đào vàng')
    expect(local.creatorName).toBe('Giảng viên lớp SQL')
    expect(local.databaseSql.gold_schema.ddl).toBe('CREATE TABLE gold (id INT);')
    const sent = roomPayload(saved)
    expect(sent).not.toHaveProperty('mode')
    expect(sent).not.toHaveProperty('topic')
    expect(sent.databases[0]).not.toHaveProperty('ddl')
    expect(screen.getByRole('link', { name: 'Phòng mới từ API' })).toBeInTheDocument()
    cleanup()
    renderWorkspace()
    expect(await screen.findByRole('link', { name: 'Phòng mới từ API' })).toBeInTheDocument()
  })
  it('báo lỗi kết nối và tải lại thay vì dùng dữ liệu giả', async () => {
    vi.mocked(workspaceApi.rooms).mockRejectedValueOnce(new Error('PostgreSQL chưa chạy'))
    renderWorkspace()
    expect(await screen.findByRole('alert')).toHaveTextContent('PostgreSQL chưa chạy')
    expect(screen.queryByRole('link', { name: 'Phòng PostgreSQL' })).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Thử lại' }))
    expect(await screen.findByRole('link', { name: 'Phòng PostgreSQL' })).toBeInTheDocument()
  })
  it('tạo lượt làm rồi nộp SQL qua API, hiển thị trạng thái chưa chấm', async () => {
    vi.mocked(workspaceApi.submit).mockImplementation(async () => {
      stored[0].submissions.push({
        id: '9',
        attemptId: '8',
        userId: '4',
        studentName: 'Sinh viên thử',
        questionId: '1',
        query: 'SELECT * FROM customers;',
        correct: null,
        score: null,
        createdAt: '2026-11-01T10:00:00',
      })
      return { id: '9' }
    })
    renderWorkspace('/workspace/student/1')
    await screen.findByRole('option', { name: /Sinh viên thử/ })
    fireEvent.change(screen.getByRole('combobox', { name: 'Sinh viên' }), {
      target: { value: '4' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Bắt đầu lượt làm bài' }))
    await screen.findByText(/Lượt làm #8/)
    await waitFor(() => expect(screen.getByRole('textbox', { name: 'SQL bài làm' })).toBeEnabled())
    fireEvent.change(screen.getByRole('textbox', { name: 'SQL bài làm' }), {
      target: { value: 'SELECT * FROM customers;' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Nộp bài' }))
    expect(await screen.findByRole('cell', { name: 'Chưa chấm' })).toBeInTheDocument()
    expect(workspaceApi.submit).toHaveBeenCalledWith(
      { id: '8', userId: '4', roomId: '1' },
      '1',
      'SELECT * FROM customers;',
    )
    expect(screen.getByRole('button', { name: /Chạy thử/ })).toBeDisabled()
  })
  it('xem schema riêng theo dữ liệu trả về', async () => {
    renderWorkspace('/workspace/databases')
    expect(await screen.findByRole('heading', { name: 'ecommerce_exam' })).toBeInTheDocument()
    expect(screen.getByText('Dữ liệu mẫu thương mại')).toBeInTheDocument()
    expect(screen.queryByText(/CREATE TABLE/)).not.toBeInTheDocument()
  })
  it('phòng thi yêu cầu lịch và thời lượng trước khi chuyển bước', async () => {
    renderWorkspace()
    await screen.findByRole('link', { name: 'Phòng PostgreSQL' })
    fireEvent.click(screen.getByRole('button', { name: 'Tạo phòng mới' }))
    const dialog = await screen.findByRole('dialog')
    fireEvent.change(within(dialog).getByLabelText(/Tên phòng/), { target: { value: 'Thi SQL' } })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Phòng thi' }))
    fireEvent.change(within(dialog).getByLabelText(/Chủ đề \/ kịch bản/), {
      target: { value: 'SQL tổng hợp' },
    })
    fireEvent.change(within(dialog).getByLabelText(/Người tạo/), {
      target: { value: 'Giảng viên lớp SQL' },
    })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Tiếp tục' }))
    expect(within(dialog).getByRole('alert')).toHaveTextContent('Phòng thi cần giờ bắt đầu')
    fireEvent.change(within(dialog).getByLabelText(/Thời lượng bài thi/), {
      target: { value: '60' },
    })
    fireEvent.change(within(dialog).getByLabelText(/Bắt đầu thi/), {
      target: { value: '2026-11-10T08:00' },
    })
    fireEvent.change(within(dialog).getByLabelText(/Kết thúc thi/), {
      target: { value: '2026-11-10T09:00' },
    })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Tiếp tục' }))
    expect(
      within(dialog).getByRole('heading', { name: 'Schema dùng trong phòng' }),
    ).toBeInTheDocument()
    expect(workspaceApi.save).not.toHaveBeenCalled()
  })
  it('phòng từ database không bị tự phân loại theo tên hoặc thời lượng', async () => {
    stored[0].name = 'Thi SQL giữa kỳ'
    stored[0].duration = 60
    renderWorkspace()
    await screen.findByRole('link', { name: 'Thi SQL giữa kỳ' })
    expect(screen.getByText('Chưa phân loại')).toBeInTheDocument()
    expect(localStorage.getItem(DESIGN_KEY)).toBeNull()
  })
})
