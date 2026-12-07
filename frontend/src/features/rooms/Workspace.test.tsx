import { saveSession, clearSession } from '@/features/auth/session'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { App as AntApp } from 'antd'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Navigate, Route, Routes } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { QueryXLayout } from '@/layouts/QueryXLayout'
import { RoomDetail } from './RoomDetail'
import { RoomsWorkspace } from './RoomsWorkspace'
import { StudentWorkspace } from '@/features/practice/StudentWorkspace'
import { RoomContentWorkspace } from '@/features/content/RoomContentWorkspace'
import { roomPayload, workspaceApi } from './model'
import { blankDesign } from './design'
import type { Room } from './model'

vi.mock('@/api/realtime', () => ({ useRealtimeChannel: () => 'open' }))

vi.mock('./model', async (importOriginal) => {
  const real = await importOriginal<typeof import('./model')>()
  return {
    ...real,
    workspaceApi: {
      rooms: vi.fn(),
      room: vi.fn(),
      save: vi.fn(),
      remove: vi.fn(),
      students: vi.fn(),
      join: vi.fn(),
      joinByCode: vi.fn(),
      grade: vi.fn(),
      submit: vi.fn(),
      run: vi.fn(),
      attempt: vi.fn(),
      attemptSampleData: vi.fn(),
      finish: vi.fn(),
      preview: vi.fn(),
      questionPreview: vi.fn(),
      databases: vi.fn(),
      questions: vi.fn(),
      saveQuestion: vi.fn(),
      createDatabase: vi.fn(),
      updateDatabase: vi.fn(),
      copyQuestion: vi.fn(),
      deleteQuestion: vi.fn(),
      databaseRun: vi.fn(),
      databaseInspect: vi.fn(),
      databaseInitialize: vi.fn(),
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
  databases: [{ id: '1', databaseName: 'ecommerce_exam', note: 'Dữ liệu mẫu thương mại' }],
  questions: [
    {
      id: '1',
      databaseId: '1',
      databaseName: 'ecommerce_exam',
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
    <QueryClientProvider client={new QueryClient()}>
      <AntApp>
        <MemoryRouter initialEntries={[path]}>
          <Routes>
            <Route path="/workspace" element={<QueryXLayout />}>
              <Route index element={<RoomsWorkspace />} />
              <Route path="practice" element={<Navigate to="/workspace?type=practice" replace />} />
              <Route path="exams" element={<Navigate to="/workspace?type=exam" replace />} />
              <Route path="rooms/:id" element={<RoomDetail />} />
              <Route path="student/:id" element={<StudentWorkspace />} />
              <Route path="resources" element={<RoomContentWorkspace />} />
              <Route path="databases" element={<Navigate to="/workspace/resources" replace />} />
              <Route
                path="questions"
                element={<Navigate to="/workspace/resources?view=questions" replace />}
              />
            </Route>
          </Routes>
        </MemoryRouter>
      </AntApp>
    </QueryClientProvider>,
  )
}
beforeEach(() => {
  clearSession()
  vi.resetAllMocks()
  localStorage.clear()
  sessionStorage.clear()
  stored = [structuredClone(fixture)]
  vi.mocked(workspaceApi.rooms).mockImplementation(async () => structuredClone(stored))
  vi.mocked(workspaceApi.room).mockImplementation(async (id) => {
    const room = stored.find((entry) => entry.id === id)
    if (!room) throw new Error('Không tìm thấy phòng.')
    return structuredClone(room)
  })
  vi.mocked(workspaceApi.save).mockImplementation(async (room, design) => {
    const result = { ...room, design, id: room.id.startsWith('new-') ? '2' : room.id }
    stored = stored.some((r) => r.id === result.id)
      ? stored.map((r) => (r.id === result.id ? result : r))
      : [result, ...stored]
    return result
  })
  vi.mocked(workspaceApi.databases).mockResolvedValue([fixture.databases[0]])
  vi.mocked(workspaceApi.questions).mockResolvedValue([
    { ...fixture.questions[0], roomId: null, roomName: null },
  ])
  vi.mocked(workspaceApi.databaseInspect).mockResolvedValue({
    databaseName: 'ecommerce_exam',
    available: true,
    databaseBytes: 8192,
    dataBytes: 0,
    indexBytes: 0,
    tableCount: 0,
    tablesTruncated: false,
    tables: [],
  })
  vi.mocked(workspaceApi.students).mockResolvedValue([
    { id: 4, name: 'Sinh viên thử', username: 'student' },
  ])
  vi.mocked(workspaceApi.join).mockResolvedValue({ id: '8', userId: '4', roomId: '1' })
  vi.mocked(workspaceApi.attemptSampleData).mockResolvedValue({
    tables: [],
    tablesTruncated: false,
    table: null,
    structure: null,
    page: null,
  })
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
  clearSession()
  vi.unstubAllGlobals()
})
describe('QueryX PostgreSQL integration', () => {
  it('tạo phòng chỉ chọn database, không soạn câu hỏi hoặc tạo DB tại phòng', async () => {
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
    fireEvent.click(within(dialog).getByRole('button', { name: 'Tiếp tục' }))
    fireEvent.mouseDown(within(dialog).getByRole('combobox', { name: 'Dùng DB mẫu có sẵn' }))
    fireEvent.click(await screen.findByRole('option', { name: 'ecommerce_exam' }))
    await within(dialog).findByText('1 câu hỏi trong database')
    expect(within(dialog).queryByRole('button', { name: 'Thêm câu hỏi' })).not.toBeInTheDocument()
    expect(within(dialog).queryByRole('button', { name: 'Tạo DB mẫu mới' })).not.toBeInTheDocument()
    fireEvent.click(within(dialog).getByRole('button', { name: 'Lưu phòng' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    const saved = vi.mocked(workspaceApi.save).mock.calls[0][0]
    expect(saved.databases[0].databaseName).toBe('ecommerce_exam')
    expect(roomPayload(saved)).not.toHaveProperty('questions')
    expect(vi.mocked(workspaceApi.save).mock.calls[0][1]!.databaseSql).toEqual({})
    expect(workspaceApi.saveQuestion).not.toHaveBeenCalled()
    expect(screen.getByRole('link', { name: 'Phòng mới từ API' })).toBeInTheDocument()
  })
  it('báo lỗi kết nối và tải lại thay vì dùng dữ liệu giả', async () => {
    vi.mocked(workspaceApi.rooms).mockRejectedValueOnce(new Error('PostgreSQL chưa chạy'))
    renderWorkspace()
    expect(await screen.findByRole('alert')).toHaveTextContent('PostgreSQL chưa chạy')
    expect(screen.queryByRole('link', { name: 'Phòng PostgreSQL' })).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Thử lại' }))
    expect(await screen.findByRole('link', { name: 'Phòng PostgreSQL' })).toBeInTheDocument()
  })
  it('tạo lượt làm rồi nộp SQL qua API và hiển thị điểm trả về', async () => {
    vi.mocked(workspaceApi.submit).mockImplementation(async () => {
      stored[0].submissions.push({
        id: '9',
        attemptId: '8',
        userId: '4',
        studentName: 'Sinh viên thử',
        questionId: '1',
        query: 'SELECT * FROM customers;',
        correct: true,
        score: 2.5,
        createdAt: '2026-11-01T10:00:00',
      })
      return {
        id: '9',
        score: 2.5,
        maxScore: 2.5,
        correct: true,
        message: 'Kết quả khớp đáp án.',
      }
    })
    renderWorkspace('/workspace/student/1')
    const studentSelect = await screen.findByRole('combobox', { name: 'Sinh viên' })
    await waitFor(() => expect(studentSelect).toBeEnabled())
    fireEvent.mouseDown(studentSelect)
    fireEvent.click(await screen.findByRole('option', { name: /Sinh viên thử/ }))
    const startButton = await screen.findByRole('button', { name: 'Bắt đầu lượt làm bài' })
    await waitFor(() => expect(startButton).toBeEnabled())
    fireEvent.click(startButton)
    await screen.findByText(/Lượt làm #8/)
    await waitFor(() => expect(screen.getByRole('textbox', { name: 'SQL bài làm' })).toBeEnabled())
    fireEvent.change(screen.getByRole('textbox', { name: 'SQL bài làm' }), {
      target: { value: 'SELECT * FROM customers;' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Nộp bài' }))
    expect(await screen.findByText('2.5/2.5 điểm')).toBeInTheDocument()
    expect(await screen.findByRole('cell', { name: /Đạt điểm tối đa/ })).toBeInTheDocument()
    expect(workspaceApi.submit).toHaveBeenCalledWith(
      { id: '8', userId: '4', roomId: '1' },
      '1',
      'SELECT * FROM customers;',
    )
    vi.mocked(workspaceApi.run).mockResolvedValue({
      columns: ['name'],
      rows: [['An']],
      truncated: false,
      message: 'Truy vấn thành công.',
    })
    fireEvent.click(screen.getByRole('button', { name: /Chạy thử/ }))
    expect(await screen.findByRole('cell', { name: 'An' })).toBeInTheDocument()
    expect(workspaceApi.run).toHaveBeenCalledWith(
      { id: '8', userId: '4', roomId: '1' },
      '1',
      'SELECT * FROM customers;',
    )
  })
  it('xem schema riêng theo dữ liệu trả về', async () => {
    renderWorkspace('/workspace/databases')
    expect(
      await screen.findByRole('heading', { name: 'DB & Ngân hàng câu hỏi' }),
    ).toBeInTheDocument()
    expect(await screen.findByLabelText('Danh sách database')).toHaveTextContent('ecommerce_exam')
    expect(screen.getByText('Dữ liệu mẫu thương mại')).toBeInTheDocument()
    expect(screen.queryByText(/CREATE TABLE/)).not.toBeInTheDocument()
  })
  it('tiếp tục lượt đang làm khi tải lại và kết thúc lượt thử', async () => {
    sessionStorage.setItem(
      'queryx.attempt.demo.1',
      JSON.stringify({ id: '8', userId: '4', roomId: '1' }),
    )
    vi.mocked(workspaceApi.attempt).mockResolvedValue({
      id: '8',
      userId: '4',
      roomId: '1',
      databaseId: '1',
      status: 'active',
    })
    vi.mocked(workspaceApi.finish).mockResolvedValue({
      id: '8',
      userId: '4',
      roomId: '1',
      status: 'finished',
    })
    renderWorkspace('/workspace/student/1')
    await screen.findByText(/Lượt làm #8/)
    expect(workspaceApi.join).not.toHaveBeenCalled()
    expect(screen.getByRole('textbox', { name: 'SQL bài làm' })).toBeEnabled()
    fireEvent.click(screen.getByRole('button', { name: 'Nộp toàn bộ & kết thúc' }))
    fireEvent.click(await screen.findByRole('button', { name: /^Nộp toàn bộ$/ }))
    await screen.findByText(/Đã nộp toàn bộ và dọn database/)
    expect(sessionStorage.getItem('queryx.attempt.demo.1')).toBeNull()
    expect(workspaceApi.finish).toHaveBeenCalledWith(expect.objectContaining({ id: '8' }))
  })
  it('chuyển từ phòng sang ngân hàng đúng DB, sửa thứ tự và chạy đáp án tại đây', async () => {
    vi.mocked(workspaceApi.questionPreview).mockResolvedValue({
      columns: ['id'],
      rows: [[1]],
      truncated: false,
      message: 'OK',
    })
    renderWorkspace('/workspace/rooms/1')
    fireEvent.click(await screen.findByRole('link', { name: 'Quản lý câu hỏi' }))
    await screen.findByText('Lọc theo database')
    fireEvent.click(screen.getByRole('button', { name: 'Chỉnh sửa & chạy đáp án' }))
    const dialog = await screen.findByRole('dialog')
    fireEvent.change(within(dialog).getByLabelText(/Thứ tự câu hỏi/), { target: { value: '3' } })
    fireEvent.click(
      within(dialog).getByRole('button', { name: 'Chạy SQL và dùng kết quả làm đáp án' }),
    )
    await waitFor(() =>
      expect(workspaceApi.questionPreview).toHaveBeenCalledWith(
        expect.objectContaining({ databaseId: '1', order: 3 }),
      ),
    )
    expect((await within(dialog).findAllByRole('cell', { name: '1' })).length).toBeGreaterThan(0)
    expect(workspaceApi.save).not.toHaveBeenCalled()
  })
  it('hiển thị cố định sinh viên và database của phòng luyện tập', async () => {
    stored[0] = { ...stored[0], duration: null, joined: false, questions: [] }
    saveSession(
      {
        token: 'test-token',
        expiresAt: Date.now() + 3600000,
        user: {
          id: 4,
          username: 'student',
          role: 'student',
          full_name: 'Sinh viên đăng nhập',
          major: null,
          identity_id: null,
          gender: null,
          created_at: null,
        },
      },
      false,
    )
    renderWorkspace('/workspace/student/1')
    expect(await screen.findByText('Sinh viên đăng nhập')).toBeVisible()
    expect(workspaceApi.students).not.toHaveBeenCalled()
    expect(screen.queryByRole('combobox', { name: 'Sinh viên' })).not.toBeInTheDocument()
    expect(screen.queryByRole('combobox', { name: 'Database của lượt làm' })).not.toBeInTheDocument()
    expect(screen.getByText('Database của lượt làm')).toHaveTextContent('ecommerce_exam')
    const startButton = await screen.findByRole('button', { name: 'Bắt đầu lượt làm bài' })
    await waitFor(() => expect(startButton).toBeEnabled())
    fireEvent.click(startButton)
    await waitFor(() => expect(workspaceApi.join).toHaveBeenCalledWith('1', 4, ''))
  })
  it('chọn một DB mẫu có sẵn thay vì khai báo nhiều database', async () => {
    renderWorkspace()
    await screen.findByRole('link', { name: 'Phòng PostgreSQL' })
    fireEvent.click(screen.getByRole('button', { name: 'Tạo phòng mới' }))
    const dialog = await screen.findByRole('dialog')
    fireEvent.change(within(dialog).getByLabelText(/Tên phòng/), {
      target: { value: 'Dùng lại DB' },
    })
    fireEvent.change(within(dialog).getByLabelText(/Chủ đề/), { target: { value: 'Kịch bản' } })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Tiếp tục' }))
    fireEvent.mouseDown(within(dialog).getByRole('combobox', { name: 'Dùng DB mẫu có sẵn' }))
    fireEvent.click(await screen.findByRole('option', { name: 'ecommerce_exam' }))
    expect(await within(dialog).findByText('1 câu hỏi trong database')).toBeInTheDocument()
    expect(within(dialog).queryByRole('button', { name: 'Tạo DB mẫu mới' })).not.toBeInTheDocument()
    expect(within(dialog).queryByLabelText('SQL tạo bảng (DDL)')).not.toBeInTheDocument()
  })
  it('giữ form phòng và cập nhật DB khi quay lại tab', async () => {
    renderWorkspace()
    fireEvent.click(await screen.findByRole('button', { name: 'Tạo phòng mới' }))
    const dialog = await screen.findByRole('dialog')
    fireEvent.change(within(dialog).getByLabelText(/Tên phòng/), {
      target: { value: 'Phòng đang soạn' },
    })
    fireEvent.change(within(dialog).getByLabelText(/Mã phòng/), {
      target: { value: 'DRAFT-01' },
    })
    fireEvent.change(within(dialog).getByLabelText(/Chủ đề/), {
      target: { value: 'Nội dung chưa lưu' },
    })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Tiếp tục' }))
    fireEvent.mouseDown(within(dialog).getByRole('combobox', { name: 'Dùng DB mẫu có sẵn' }))
    fireEvent.click(await screen.findByRole('option', { name: 'ecommerce_exam' }))
    await within(dialog).findByText('1 câu hỏi trong database')
    expect(workspaceApi.save).not.toHaveBeenCalled()

    const addedDatabase = { id: '4', databaseName: 'new_library', note: 'DB vừa tạo' }
    const addedQuestion = {
      ...fixture.questions[0],
      id: '8',
      databaseId: '4',
      roomId: null,
      roomName: null,
    }
    vi.mocked(workspaceApi.databases).mockResolvedValue([fixture.databases[0], addedDatabase])
    vi.mocked(workspaceApi.questions).mockResolvedValue([
      { ...fixture.questions[0], roomId: null, roomName: null },
      { ...fixture.questions[0], id: '7', order: 2, roomId: null, roomName: null },
      addedQuestion,
    ])
    fireEvent.focus(window)
    await within(dialog).findByText('2 câu hỏi trong database')
    fireEvent.mouseDown(within(dialog).getByRole('combobox', { name: 'Dùng DB mẫu có sẵn' }))
    fireEvent.click(await screen.findByRole('option', { name: 'new_library' }))
    await within(dialog).findByText('1 câu hỏi trong database')
    fireEvent.click(within(dialog).getByRole('button', { name: 'Quay lại' }))
    expect(within(dialog).getByLabelText(/Tên phòng/)).toHaveValue('Phòng đang soạn')
    expect(within(dialog).getByLabelText(/Mã phòng/)).toHaveValue('DRAFT-01')
    expect(within(dialog).getByLabelText(/Chủ đề/)).toHaveValue('Nội dung chưa lưu')
    fireEvent.click(within(dialog).getByRole('button', { name: 'Tiếp tục' }))
    fireEvent.click(within(dialog).getByRole('button', { name: 'Lưu phòng' }))
    await waitFor(() =>
      expect(workspaceApi.save).toHaveBeenCalledWith(
        expect.objectContaining({
          name: 'Phòng đang soạn',
          code: 'DRAFT-01',
          description: 'Nội dung chưa lưu',
          databases: [addedDatabase],
          questions: [addedQuestion],
        }),
        expect.anything(),
      ),
    )
  })
  it('gộp điều hướng phòng và nội dung, lọc luyện tập/thi ngay trong một trang', async () => {
    stored.push({
      ...structuredClone(fixture),
      id: '2',
      code: 'LAB-02',
      name: 'Phòng luyện tập mới',
      duration: null,
    })
    renderWorkspace()
    await screen.findByRole('link', { name: 'Phòng luyện tập mới' })
    expect(screen.getByRole('link', { name: 'DB & Câu hỏi' })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Tất cả phòng' })).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Ngân hàng câu hỏi' })).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /^Phòng thi/ }))
    expect(screen.queryByRole('link', { name: 'Phòng luyện tập mới' })).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Phòng PostgreSQL' })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /^Luyện tập/ }))
    expect(screen.getByRole('link', { name: 'Phòng luyện tập mới' })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Phòng PostgreSQL' })).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /^Tất cả/ }))
    expect(screen.getByRole('link', { name: 'Phòng PostgreSQL' })).toBeInTheDocument()
  })

  it('dùng DB xác định từ quan hệ hiện có, chạy đáp án không phải chọn DB', async () => {
    vi.mocked(workspaceApi.questions).mockResolvedValue([
      {
        ...fixture.questions[0],
        databaseId: '1',
        databaseName: 'ecommerce_exam',
        roomId: '1',
        roomName: fixture.name,
      },
    ])
    vi.mocked(workspaceApi.questionPreview).mockResolvedValue({
      columns: ['id'],
      rows: [[1]],
      message: 'OK',
      truncated: false,
    })
    renderWorkspace('/workspace/resources?view=questions')
    await screen.findByText('Tìm khách hàng Hà Nội')
    fireEvent.click(screen.getByRole('button', { name: 'Chỉnh sửa & chạy đáp án' }))
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByLabelText('Database của câu hỏi')).toHaveValue('ecommerce_exam')
    expect(within(dialog).getByLabelText('Database của câu hỏi')).toHaveAttribute('readonly')
    expect(
      within(dialog).queryByRole('combobox', { name: 'Database của câu hỏi' }),
    ).not.toBeInTheDocument()
    fireEvent.click(
      within(dialog).getByRole('button', { name: 'Chạy SQL và dùng kết quả làm đáp án' }),
    )
    await waitFor(() =>
      expect(workspaceApi.questionPreview).toHaveBeenCalledWith(
        expect.objectContaining({
          id: '1',
          databaseId: '1',
          referenceSql: 'SELECT * FROM customers',
        }),
      ),
    )
    await within(dialog).findByText('id')
    fireEvent.click(within(dialog).getByRole('button', { name: 'Lưu câu hỏi' }))
    await waitFor(() =>
      expect(workspaceApi.saveQuestion).toHaveBeenCalledWith(
        expect.objectContaining({ expectedResult: { columns: ['id'], rows: [[1]] } }),
      ),
    )
  })
  it('phòng chưa có DB chỉ hiển thị lựa chọn, không còn form soạn câu hỏi', async () => {
    stored[0].databases = []
    renderWorkspace('/workspace/rooms/1')
    fireEvent.click(await screen.findByRole('button', { name: 'Chỉnh sửa phòng' }))
    const dialog = await screen.findByRole('dialog')
    expect(
      within(dialog).queryByRole('button', { name: /Câu hỏi & đáp án/ }),
    ).not.toBeInTheDocument()
    expect(within(dialog).queryByLabelText(/SQL đáp án/)).not.toBeInTheDocument()
    fireEvent.click(within(dialog).getByRole('button', { name: /Database sử dụng/ }))
    expect(within(dialog).getByRole('combobox', { name: 'Dùng DB mẫu có sẵn' })).toBeInTheDocument()
  })
  it('đường dẫn câu hỏi cũ mở ngân hàng, tìm kiếm không cần chọn phòng', async () => {
    renderWorkspace('/workspace/questions')
    await screen.findByText('Tìm khách hàng Hà Nội')
    fireEvent.change(screen.getByRole('textbox', { name: 'Tìm tài nguyên' }), {
      target: { value: 'không có' },
    })
    expect(screen.getByText('Không tìm thấy câu hỏi')).toBeInTheDocument()
  })
  it('tạo DB độc lập khi không có phòng', async () => {
    stored = []
    renderWorkspace('/workspace/resources')
    await screen.findByText('ecommerce_exam')
    fireEvent.click(screen.getByRole('button', { name: 'Tạo database' }))
    const dialog = await screen.findByRole('dialog')
    fireEvent.change(within(dialog).getByLabelText(/Tên database/), {
      target: { value: 'library_demo' },
    })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Tạo database' }))
    await waitFor(() =>
      expect(workspaceApi.createDatabase).toHaveBeenCalledWith(
        expect.objectContaining({ databaseName: 'library_demo' }),
      ),
    )
    expect(workspaceApi.save).not.toHaveBeenCalled()
  })
  it('kiểm tra SQL đầu vào tại form tạo DB độc lập', async () => {
    vi.mocked(workspaceApi.preview).mockResolvedValue({
      columns: ['table_name'],
      rows: [['products']],
      truncated: false,
      message: 'OK',
    })
    renderWorkspace('/workspace/resources')
    fireEvent.click(await screen.findByRole('button', { name: 'Tạo database' }))
    const dialog = await screen.findByRole('dialog')
    fireEvent.click(within(dialog).getByRole('button', { name: 'Kiểm tra SQL đầu vào' }))
    const result = await within(dialog).findByText('products')
    expect(within(dialog).getByRole('region', { name: 'Nội dung database' })).toContainElement(
      result,
    )
    expect(workspaceApi.save).not.toHaveBeenCalled()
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
      within(dialog).getByRole('heading', { name: 'DB mẫu dùng trong phòng' }),
    ).toBeInTheDocument()
    expect(workspaceApi.save).not.toHaveBeenCalled()
  })
  it('đọc loại phòng từ backend khi trình duyệt chưa có bản thiết kế', async () => {
    stored[0].design = { ...blankDesign('exam'), topic: 'Thi SQL' }
    renderWorkspace()
    await screen.findByRole('link', { name: 'Phòng PostgreSQL' })
    expect(screen.queryByText('Chưa phân loại')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Phòng thi/ })).toBeInTheDocument()
  })
  it('phân loại phòng thi theo thời lượng, bỏ qua bản thiết kế cũ', async () => {
    stored[0].design = blankDesign('practice')
    renderWorkspace('/workspace/exams')
    expect(await screen.findByRole('link', { name: 'Phòng PostgreSQL' })).toBeInTheDocument()
    expect(screen.queryByText('Chưa phân loại')).not.toBeInTheDocument()
  })
  it('phòng không có thời lượng là luyện tập dù tên có chữ thi', async () => {
    stored[0].name = 'Thi SQL giữa kỳ'
    stored[0].duration = null
    stored[0].design = blankDesign('exam')
    renderWorkspace('/workspace/practice')
    expect(await screen.findByRole('link', { name: 'Thi SQL giữa kỳ' })).toBeInTheDocument()
  })
  it('không đưa phòng thi vào danh sách luyện tập', async () => {
    renderWorkspace('/workspace/practice')
    expect(await screen.findByText('Chưa có phòng phù hợp')).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Phòng PostgreSQL' })).not.toBeInTheDocument()
  })
  it('đổi sang luyện tập sẽ xóa lịch và thời lượng', async () => {
    renderWorkspace('/workspace/rooms/1')
    fireEvent.click(await screen.findByRole('button', { name: 'Chỉnh sửa phòng' }))
    const dialog = await screen.findByRole('dialog')
    fireEvent.click(within(dialog).getByRole('button', { name: 'Luyện tập' }))
    expect(within(dialog).queryByLabelText(/Thời lượng bài thi/)).not.toBeInTheDocument()
    fireEvent.click(within(dialog).getByRole('button', { name: 'Phòng thi' }))
    expect(within(dialog).getByLabelText(/Thời lượng bài thi/)).toHaveValue(null)
  })
  it('thêm câu hỏi mới từ ngân hàng, yêu cầu chọn DB trước khi chạy', async () => {
    stored = []
    vi.mocked(workspaceApi.questionPreview).mockResolvedValue({
      columns: ['n'],
      rows: [[5]],
      message: 'OK',
      truncated: false,
    })
    renderWorkspace('/workspace/resources?view=questions')
    fireEvent.click(await screen.findByRole('button', { name: 'Thêm câu hỏi' }))
    const dialog = await screen.findByRole('dialog')
    fireEvent.change(within(dialog).getByRole('textbox', { name: /Nội dung câu hỏi/ }), {
      target: { value: 'Đếm khách hàng' },
    })
    fireEvent.change(within(dialog).getByLabelText(/SQL đáp án/), {
      target: { value: 'SELECT count(*) AS n FROM customers' },
    })
    expect(
      within(dialog).getByRole('button', { name: 'Chạy SQL và dùng kết quả làm đáp án' }),
    ).toBeDisabled()
    fireEvent.click(within(dialog).getByRole('button', { name: 'Lưu câu hỏi' }))
    expect(await within(dialog).findByRole('alert')).toHaveTextContent('Hãy chọn database')
    fireEvent.mouseDown(within(dialog).getByRole('combobox', { name: 'Database của câu hỏi' }))
    fireEvent.click(await screen.findByRole('option', { name: 'ecommerce_exam' }))
    expect(within(dialog).getByLabelText(/Thứ tự câu hỏi/)).toHaveValue(2)
    fireEvent.click(
      within(dialog).getByRole('button', { name: 'Chạy SQL và dùng kết quả làm đáp án' }),
    )
    await within(dialog).findByRole('cell', { name: '5' })
    expect(workspaceApi.saveQuestion).not.toHaveBeenCalled()
    fireEvent.click(within(dialog).getByRole('button', { name: 'Lưu câu hỏi' }))
    await waitFor(() =>
      expect(workspaceApi.saveQuestion).toHaveBeenCalledWith(
        expect.objectContaining({
          databaseId: '1',
          expectedResult: { columns: ['n'], rows: [[5]] },
        }),
      ),
    )
  })
  it('mỗi DB xem đúng câu hỏi và có thể thêm sửa xóa ngay trong cửa sổ DB', async () => {
    const original = { ...fixture.questions[0], roomId: null, roomName: null }
    const other = { ...original, id: '9', databaseId: '2', content: 'Câu hỏi DB khác' }
    const created = { ...original, id: '2', content: 'Câu mới trong DB', order: 2 }
    vi.mocked(workspaceApi.questions).mockResolvedValue([original, other])
    vi.mocked(workspaceApi.saveQuestion).mockImplementation(async () => {
      vi.mocked(workspaceApi.questions).mockResolvedValue([original, other, created])
      return created
    })
    vi.mocked(workspaceApi.deleteQuestion).mockImplementation(async () => {
      vi.mocked(workspaceApi.questions).mockResolvedValue([other, created])
    })
    renderWorkspace('/workspace/resources')
    fireEvent.click(await screen.findByRole('button', { name: 'Câu hỏi (1)' }))
    let dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByText(original.content)).toBeInTheDocument()
    expect(within(dialog).queryByText(other.content)).not.toBeInTheDocument()
    fireEvent.click(within(dialog).getByRole('button', { name: 'Thêm câu hỏi' }))
    dialog = (await screen.findByRole('heading', { name: 'Soạn câu hỏi' })).closest(
      '[role=dialog]',
    ) as HTMLElement
    expect(within(dialog).getByLabelText('Database của câu hỏi')).toHaveValue('ecommerce_exam')
    expect(within(dialog).getByLabelText('Database của câu hỏi')).toHaveAttribute('readonly')
    fireEvent.change(within(dialog).getByRole('textbox', { name: /Nội dung câu hỏi/ }), {
      target: { value: created.content },
    })
    fireEvent.change(within(dialog).getByLabelText(/SQL đáp án/), { target: { value: 'SELECT 1' } })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Lưu câu hỏi' }))
    dialog = await waitFor(() => {
      const current = screen
        .queryAllByRole('dialog')
        .find((element) => within(element).queryByRole('heading', { name: 'ecommerce_exam' }))
      expect(current).toBeDefined()
      return current!
    })
    await within(dialog).findByText(created.content)
    expect(within(dialog).getByRole('tab', { name: 'Câu hỏi (2)' })).toHaveAttribute(
      'aria-selected',
      'true',
    )
    fireEvent.click(within(dialog).getAllByRole('button', { name: 'Chỉnh sửa & chạy đáp án' })[0])
    dialog = (await screen.findByRole('heading', { name: 'Chỉnh sửa câu hỏi' })).closest(
      '[role=dialog]',
    ) as HTMLElement
    expect(within(dialog).getByRole('textbox', { name: /Nội dung câu hỏi/ })).toHaveValue(
      original.content,
    )
    fireEvent.click(within(dialog).getByRole('button', { name: 'Hủy bỏ' }))
    dialog = await waitFor(() => {
      const current = screen
        .queryAllByRole('dialog')
        .find((element) => within(element).queryByRole('heading', { name: 'ecommerce_exam' }))
      expect(current).toBeDefined()
      return current!
    })
    fireEvent.click(within(dialog).getAllByRole('button', { name: 'Xóa' })[0])
    fireEvent.click(await screen.findByRole('button', { name: 'Xóa câu hỏi' }))
    await waitFor(() => expect(workspaceApi.deleteQuestion).toHaveBeenCalledWith('1'))
    await waitFor(() =>
      expect(within(dialog).queryByText(original.content)).not.toBeInTheDocument(),
    )
    expect(within(dialog).getByText(created.content)).toBeInTheDocument()
    expect(workspaceApi.save).not.toHaveBeenCalled()
  })
})
