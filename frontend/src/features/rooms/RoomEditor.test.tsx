import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App as AntApp, ConfigProvider } from 'antd'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { RoomEditor } from './RoomEditor'
import { blankRoom, roomPayload } from '@/features/workspace/helpers'
import { workspaceApi } from '@/features/workspace/api'
import type { BankQuestion } from '@/features/workspace/types'
import { blankDesign } from '@/features/workspace/design'

vi.mock('@/features/workspace/api', async (original) => {
  const actual = await original<typeof import('@/features/workspace/api')>()
  return {
    ...actual,
    workspaceApi: { databases: vi.fn(), questions: vi.fn(), databaseInspect: vi.fn() },
  }
})
const database = { id: '1', databaseName: 'exam_db', note: 'Ngân hàng dùng chung' }
const questions: BankQuestion[] = [1, 2, 3].map((id) => ({
  id: String(id),
  databaseId: '1',
  databaseName: 'exam_db',
  content: `Nội dung ${id}`,
  referenceSql: `SELECT ${id}`,
  expectedResult: null,
  order: id,
  points: id,
  unlock: id !== 2,
  revision: String(id).repeat(64),
  roomId: null,
  roomName: null,
}))
beforeEach(() => {
  vi.resetAllMocks()
  vi.mocked(workspaceApi.databases).mockResolvedValue([database])
  vi.mocked(workspaceApi.questions).mockResolvedValue(questions)
  vi.mocked(workspaceApi.databaseInspect).mockResolvedValue({
    databaseName: 'exam_db',
    available: true,
    databaseBytes: 0,
    dataBytes: 0,
    indexBytes: 0,
    tableCount: 0,
    tablesTruncated: false,
    tables: [],
  })
})
afterEach(cleanup)
function initial() {
  return {
    ...blankRoom(),
    id: 'new-exam',
    name: 'Phòng thi',
    code: 'EXAM',
    description: 'Đề đã chọn',
    duration: 60,
    startsAt: '2026-12-09T08:00:00Z',
    endsAt: '2026-12-10T08:00:00Z',
    databases: [database],
  }
}
it('only shows unlocked bank questions and saves the checked subset with revisions', async () => {
  const onSave = vi.fn().mockResolvedValue(true)
  render(
    <AntApp>
      <RoomEditor
        initial={initial()}
        initialStep={1}
        initialDesign={{ ...blankDesign(), mode: 'exam' }}
        onClose={vi.fn()}
        onSave={onSave}
      />
    </AntApp>,
  )
  const first = await screen.findByRole('checkbox', { name: /Chọn câu 1/ })
  expect(screen.queryByText('Nội dung 2')).not.toBeInTheDocument()
  expect(first).not.toBeChecked()
  fireEvent.click(screen.getByRole('button', { name: 'Lưu phòng' }))
  expect(await screen.findByText('Chọn ít nhất một câu hỏi cho đề thi.')).toBeInTheDocument()
  expect(onSave).not.toHaveBeenCalled()
  fireEvent.click(screen.getByRole('button', { name: 'OK' }))
  fireEvent.click(first)
  fireEvent.click(screen.getByRole('button', { name: 'Lưu phòng' }))
  await waitFor(() => expect(onSave).toHaveBeenCalled())
  const saved = onSave.mock.calls[0][0]
  expect(saved.questionIds).toEqual(['1'])
  expect(roomPayload(saved)).toMatchObject({
    questionIds: [1],
    questionRevisions: { '1': questions[0].revision },
  })
  expect(screen.queryByRole('checkbox', { name: /Chọn câu 2/ })).not.toBeInTheDocument()
})
it('does not replace a frozen room definition with the current bank on refresh', async () => {
  const old = { ...questions[0], content: 'Đề cũ của phòng' }
  const room = {
    ...initial(),
    id: '10',
    examDefinitionFrozen: true,
    attemptCount: 1,
    questions: [old],
  }
  render(
    <AntApp>
      <RoomEditor
        initial={room}
        initialStep={1}
        initialDesign={{ ...blankDesign(), mode: 'exam' }}
        onClose={vi.fn()}
        onSave={vi.fn()}
      />
    </AntApp>,
  )
  expect(await screen.findByRole('checkbox', { name: /Đề cũ của phòng/ })).toBeDisabled()
  fireEvent.focus(window)
  await waitFor(() => expect(workspaceApi.databases).toHaveBeenCalledTimes(2))
  expect(screen.getByRole('checkbox', { name: /Đề cũ của phòng/ })).toBeChecked()
  expect(screen.queryByText('Nội dung 3')).not.toBeInTheDocument()
  expect(screen.getByRole('combobox', { name: 'Database' })).toBeDisabled()
})
it('requires reselection when a checked question changes while the editor is open', async () => {
  const onSave = vi.fn().mockResolvedValue(true)
  render(
    <AntApp>
      <RoomEditor
        initial={initial()}
        initialStep={1}
        initialDesign={{ ...blankDesign(), mode: 'exam' }}
        onClose={vi.fn()}
        onSave={onSave}
      />
    </AntApp>,
  )
  fireEvent.click(await screen.findByRole('checkbox', { name: /Chọn câu 1/ }))
  vi.mocked(workspaceApi.questions).mockResolvedValue([
    { ...questions[0], revision: 'a'.repeat(64), content: 'Nội dung được sửa' },
    questions[2],
  ])
  fireEvent.focus(window)
  await screen.findByRole('checkbox', { name: /Nội dung được sửa/ })
  fireEvent.click(screen.getByRole('button', { name: 'Lưu phòng' }))
  expect(await screen.findByText(/Có câu đã được cập nhật/)).toBeInTheDocument()
  expect(onSave).not.toHaveBeenCalled()
})

it('vẫn chọn được câu đang mở từ database không thuộc sở hữu để tạo đề riêng', async () => {
  vi.mocked(workspaceApi.databases).mockResolvedValue([{ ...database, canEdit: false }])
  vi.mocked(workspaceApi.questions).mockResolvedValue(
    questions.map((q) => ({ ...q, canEdit: false })),
  )
  const onSave = vi.fn().mockResolvedValue(true)
  render(
    <AntApp>
      <RoomEditor
        initial={initial()}
        initialStep={1}
        initialDesign={{ ...blankDesign(), mode: 'exam' }}
        onClose={vi.fn()}
        onSave={onSave}
      />
    </AntApp>,
  )
  const choice = await screen.findByRole('checkbox', { name: /Chọn câu 1/ })
  expect(choice).toBeEnabled()
  fireEvent.click(choice)
  fireEvent.click(screen.getByRole('button', { name: 'Lưu phòng' }))
  await waitFor(() => expect(onSave).toHaveBeenCalled())
  expect(onSave.mock.calls[0][0].questionIds).toEqual(['1'])
})

function showEditor(room = initial(), onSave = vi.fn().mockResolvedValue(true)) {
  render(
    // jsdom does not complete the CSS transitions that remove closed Ant Design modals.
    <ConfigProvider theme={{ token: { motion: false } }}>
      <AntApp>
        <RoomEditor
          initial={room}
          initialStep={1}
          initialDesign={{ ...blankDesign(), mode: 'exam' }}
          onClose={vi.fn()}
          onSave={onSave}
        />
      </AntApp>
    </ConfigProvider>,
  )
  return onSave
}

it('chọn câu phụ thuộc mở popup, hủy giữ nguyên, xác nhận bổ sung và bỏ nhóm đúng', async () => {
  vi.mocked(workspaceApi.questions).mockResolvedValue([
    questions[0],
    { ...questions[2], prerequisiteIds: ['1'] },
  ])
  showEditor()
  const first = await screen.findByRole('checkbox', { name: /Chọn câu 1/ })
  const third = screen.getByRole('checkbox', { name: /Chọn câu 3/ })
  fireEvent.click(third)
  const cancelAdd = await screen.findByRole('button', { name: 'Bỏ câu phụ thuộc' })
  fireEvent.click(cancelAdd)
  await waitFor(() => expect(cancelAdd).not.toBeInTheDocument())
  expect(first).not.toBeChecked()
  expect(third).not.toBeChecked()
  fireEvent.click(third)
  const confirmAdd = await screen.findByRole('button', { name: 'Bổ sung và chọn' })
  fireEvent.click(confirmAdd)
  await waitFor(() => expect(confirmAdd).not.toBeInTheDocument())
  expect(first).toBeChecked()
  expect(third).toBeChecked()
  fireEvent.click(first)
  const cancelRemoval = await screen.findByRole('button', { name: 'Giữ nguyên' })
  expect(first).toBeChecked()
  fireEvent.click(cancelRemoval)
  await waitFor(() => expect(cancelRemoval).not.toBeInTheDocument())
  expect(first).toBeChecked()
  expect(third).toBeChecked()
  fireEvent.click(first)
  fireEvent.click(await screen.findByRole('button', { name: 'Bỏ cả nhóm phụ thuộc' }))
  await waitFor(() => {
    expect(first).not.toBeChecked()
    expect(third).not.toBeChecked()
  })
})

it('bỏ câu độc lập cũng yêu cầu popup xác nhận và cập nhật số câu', async () => {
  showEditor()
  const first = await screen.findByRole('checkbox', { name: /Chọn câu 1/ })
  fireEvent.click(first)
  fireEvent.click(first)
  expect((await screen.findAllByText('Bỏ chọn câu hỏi?')).length).toBeGreaterThan(0)
  expect(first).toBeChecked()
  fireEvent.click(screen.getByRole('button', { name: 'Bỏ chọn' }))
  await waitFor(() => expect(first).not.toBeChecked())
})

it('phòng đã lưu đề nhưng chưa có lượt làm vẫn chọn lại câu hỏi được', async () => {
  const room = {
    ...initial(),
    id: '10',
    attemptCount: 0,
    examDefinitionFrozen: true,
    canChangeDatabase: false,
    questions: [questions[0]],
  }
  const onSave = showEditor(room)
  expect(await screen.findByRole('checkbox', { name: /Chọn câu 3/ })).toBeEnabled()
  expect(screen.getByRole('combobox', { name: 'Database' })).toBeEnabled()
  fireEvent.click(screen.getByRole('checkbox', { name: /Chọn câu 3/ }))
  fireEvent.click(screen.getByRole('button', { name: 'Lưu phòng' }))
  await waitFor(() => expect(onSave).toHaveBeenCalled())
  expect(onSave.mock.calls[0][0].questionIds).toEqual(['1', '3'])
})

it('chi tiết database chỉ tải câu của DB đó và ẩn câu khóa', async () => {
  showEditor()
  fireEvent.click(await screen.findByRole('button', { name: 'Xem chi tiết database' }))
  await screen.findByText('Chi tiết database: exam_db')
  const dialog = screen
    .getAllByRole('dialog')
    .find((node) => within(node).queryByText('Chi tiết database: exam_db'))!
  fireEvent.click(await within(dialog).findByRole('tab', { name: 'Câu hỏi (2)' }))
  expect(within(dialog).getByText('Nội dung 1')).toBeInTheDocument()
  expect(within(dialog).getByText('Nội dung 3')).toBeInTheDocument()
  expect(within(dialog).queryByText('Nội dung 2')).not.toBeInTheDocument()
  expect(workspaceApi.questions).toHaveBeenCalledWith('1', false, expect.anything())
})
