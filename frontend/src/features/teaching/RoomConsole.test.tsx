import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { MemoryRouter } from 'react-router'
import { RoomConsole } from './RoomConsole'
import { blankRoom } from '@/features/workspace/helpers'
import type { Room } from '@/features/workspace/types'

const workspace = vi.hoisted(() => ({ refresh: vi.fn() }))
vi.mock('@/features/workspace/useWorkspace', () => ({
  useWorkspace: () => ({ presence: {}, refresh: workspace.refresh }),
}))
afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
  workspace.refresh.mockClear()
})
function fixture(): Room {
  return {
    ...blankRoom(),
    id: '1',
    questions: [
      {
        id: 'q1',
        content: 'Liệt kê khách hàng',
        referenceSql: 'SELECT * FROM customers',
        expectedResult: null,
        points: 10,
        order: 1,
        unlock: true,
      },
    ],
    attempts: ['1', '2'].map((id) => ({
      id,
      roomId: '1',
      userId: id,
      studentName: `Sinh viên ${id}`,
      databaseId: '1',
      startedAt: '2026-12-04T08:00:00Z',
      submissionCount: 1,
      lastSubmittedAt: null,
      status: 'submitted',
    })),
    submissions: [
      {
        id: '1',
        attemptId: '1',
        userId: '1',
        studentName: 'Sinh viên 1',
        questionId: 'q1',
        query: 'SELECT 1',
        correct: true,
        score: 10,
        createdAt: '2026-12-04T08:01:00Z',
      },
      {
        id: '2',
        attemptId: '1',
        userId: '1',
        studentName: 'Sinh viên 1',
        questionId: 'q1',
        query: 'SELECT 2',
        correct: null,
        score: null,
        createdAt: '2026-12-04T08:02:00Z',
      },
      {
        id: '3',
        attemptId: '2',
        userId: '2',
        studentName: 'Sinh viên 2',
        questionId: 'q1',
        query: 'SELECT 3',
        correct: false,
        score: 0,
        createdAt: '2026-12-04T08:03:00Z',
      },
    ],
  }
}
it('uses the latest submission and distinguishes ungraded work from a graded zero', () => {
  render(
    <MemoryRouter>
      <RoomConsole room={fixture()} view="answers" />
    </MemoryRouter>,
  )
  const rows = screen.getAllByRole('row')
  expect(within(rows[1]).getByText('Chờ kết quả chạy')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: /Sinh viên 2/ }))
  expect(screen.getByText('0/10')).toBeInTheDocument()
  expect(screen.getByText('Sai')).toBeInTheDocument()
})
it('opens the requested attempt and shows submitted SQL beside the reference answer', () => {
  render(
    <MemoryRouter initialEntries={['/?view=answers&attempt=2']}>
      <RoomConsole room={fixture()} view="answers" />
    </MemoryRouter>,
  )
  fireEvent.click(screen.getByRole('button', { name: 'Xem chi tiết' }))
  expect(screen.getByText('SELECT 3')).toBeInTheDocument()
  expect(screen.getByText('SELECT * FROM customers')).toBeInTheDocument()
  expect(screen.queryByText('SELECT 2')).not.toBeInTheDocument()
})
it('explains the pending integration when no attempt exists', () => {
  render(
    <MemoryRouter>
      <RoomConsole room={{ ...fixture(), attempts: [], submissions: [] }} view="monitor" />
    </MemoryRouter>,
  )
  expect(screen.getByText('Chưa có dữ liệu bài làm')).toBeInTheDocument()
  expect(screen.queryByRole('table')).not.toBeInTheDocument()
})

it('shows all four detail sections and the exact captured execution result', () => {
  const room = fixture()
  room.submissions[2].score = 10
  room.submissions[2].correct = true
  room.questions[0].expectedResult = { columns: ['value'], rows: [[3]], truncated: false }
  room.submissions[2].executionResult = {
    columns: ['value'],
    rows: [[3]],
    truncated: false,
    message: 'Truy vấn thành công.',
  }
  render(
    <MemoryRouter initialEntries={['/?view=answers&attempt=2']}>
      <RoomConsole room={room} view="answers" />
    </MemoryRouter>,
  )
  expect(screen.getByText('10/10')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Xem chi tiết' }))
  const dialog = screen.getByRole('dialog')
  for (const name of [
    'Nội dung câu hỏi',
    'Câu trả lời của sinh viên',
    'SQL đáp án',
    'Kết quả chạy của sinh viên',
    'Kết quả đáp án',
  ])
    expect(within(dialog).getByRole('heading', { name })).toBeInTheDocument()
  expect(within(dialog).getAllByText('value')).toHaveLength(2)
})

it('theo dõi chỉ hiển thị kết nối, tiến độ và thời gian, không có bảng điểm', () => {
  const room = fixture()
  room.attempts![0].endsAt = '2026-12-04T09:00:00Z'
  render(
    <MemoryRouter>
      <RoomConsole room={room} view="monitor" />
    </MemoryRouter>,
  )
  for (const name of ['Kết nối', 'Câu đã nộp', 'Hạn làm bài', 'Nộp gần nhất'])
    expect(screen.getByRole('columnheader', { name })).toBeInTheDocument()
  expect(screen.queryByRole('columnheader', { name: 'Điểm' })).not.toBeInTheDocument()
  expect(screen.queryByRole('link', { name: 'Kết quả & Thống kê' })).not.toBeInTheDocument()
})
it('lịch sử nộp chỉ chứa các câu trả lời thuộc lượt đang chọn', async () => {
  render(
    <MemoryRouter initialEntries={['/?view=answers&attempt=1']}>
      <RoomConsole room={fixture()} view="answers" />
    </MemoryRouter>,
  )
  const summary = screen.getByText(/Lịch sử nộp câu trả lời/)
  summary.closest('details')!.open = true
  fireEvent(summary.closest('details')!, new Event('toggle'))
  expect(await screen.findByText('SELECT 1')).toBeInTheDocument()
  expect(screen.getByText('SELECT 2')).toBeInTheDocument()
  expect(screen.queryByText('SELECT 3')).not.toBeInTheDocument()
})

it('audit: chi tiết câu bỏ trống sau nộp toàn bộ phải thống nhất 0 điểm với bảng câu hỏi', () => {
  const room = fixture()
  room.attempts![0].endedAt = '2026-12-04T08:30:00Z'
  room.submissions = room.submissions.filter((s) => s.attemptId !== '1')
  render(
    <MemoryRouter initialEntries={['/?view=answers&attempt=1']}>
      <RoomConsole room={room} view="answers" />
    </MemoryRouter>,
  )
  expect(screen.getByText('0/10')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Xem chi tiết' }))
  expect(within(screen.getByRole('dialog')).getByText(/Không trả lời.*0\/10/)).toBeInTheDocument()
})

it('không còn giao diện nhập hay sửa điểm trong chi tiết bài làm', () => {
  render(
    <MemoryRouter initialEntries={['/?view=answers&attempt=2']}>
      <RoomConsole room={fixture()} view="answers" />
    </MemoryRouter>,
  )
  fireEvent.click(screen.getByRole('button', { name: 'Xem chi tiết' }))
  const dialog = screen.getByRole('dialog')
  expect(within(dialog).queryByRole('spinbutton')).not.toBeInTheDocument()
  expect(within(dialog).queryByRole('button', { name: 'Lưu điểm' })).not.toBeInTheDocument()
})

it('shows the saved questions and rubric of each attempt after the bank was cleared', () => {
  const room = fixture()
  const original = room.questions[0]
  room.questions = []
  room.attempts![0].questions = [{ ...original, content: 'Đề đã giao V1', points: 2 }]
  room.attempts![1].questions = [{ ...original, content: 'Đề đã giao V2', points: 7 }]
  render(
    <MemoryRouter>
      <RoomConsole room={room} view="answers" />
    </MemoryRouter>,
  )
  expect(screen.getByText('Đề đã giao V1')).toBeInTheDocument()
  expect(screen.queryByText('Chưa có câu hỏi')).not.toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: /Sinh viên 2/ }))
  expect(screen.getByText('Đề đã giao V2')).toBeInTheDocument()
  expect(screen.queryByText('Đề đã giao V1')).not.toBeInTheDocument()
  expect(screen.getByText('0/7')).toBeInTheDocument()
})
