import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App as AntApp } from 'antd'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { workspaceApi } from '@/features/workspace/api'
import { blankQuestion } from '@/features/workspace/helpers'
import type { Question, SqlResultData } from '@/features/workspace/types'
import { DatabaseEditor } from './DatabaseEditor'
import { QuestionEditor } from './QuestionEditor'

vi.mock('@/features/workspace/api', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/features/workspace/api')>()
  return {
    ...actual,
    workspaceApi: {
      createDatabase: vi.fn(),
      questionPreview: vi.fn(),
      saveQuestion: vi.fn(),
      preview: vi.fn(),
    },
  }
})
const database = { id: '1', databaseName: 'manual_db', note: '', canEdit: true }
const parents: Question[] = [1, 2].map((id) => ({
  ...blankQuestion(id),
  id: String(id),
  databaseId: '1',
  content: `Đề câu ${id}`,
  referenceSql: 'SELECT 1',
  unlock: true,
  prerequisiteIds: id === 2 ? ['1'] : [],
}))
const result: SqlResultData = {
  columns: ['value'],
  rows: [[1]],
  rowCount: 1,
  truncated: false,
  message: 'OK',
  tableDigest: 'a'.repeat(64),
  templateDigest: 'b'.repeat(64),
  comparison: 'table',
  previewToken: 'signed-preview',
  databaseState: { version: 1, digest: 'c'.repeat(64), tables: [] },
}
beforeEach(() => {
  vi.resetAllMocks()
  vi.mocked(workspaceApi.questionPreview).mockResolvedValue(result)
  vi.mocked(workspaceApi.saveQuestion).mockResolvedValue({
    ...parents[0],
    roomId: null,
    roomName: null,
  })
  vi.mocked(workspaceApi.createDatabase).mockResolvedValue(database)
})
afterEach(cleanup)

function showQuestion() {
  const onSaved = vi.fn()
  render(
    <AntApp>
      <QuestionEditor
        initial={{
          ...blankQuestion(3),
          databaseId: '1',
          content: 'Câu mới',
          referenceSql: 'SELECT 1 AS value',
        }}
        databases={[database]}
        questions={parents}
        onClose={vi.fn()}
        onSaved={onSaved}
        databaseLocked
      />
    </AntApp>,
  )
  return onSaved
}

it('tạo câu thủ công chạy đáp án rồi lưu kèm biên nhận, không tự chạy khi bấm lưu', async () => {
  const onSaved = showQuestion()
  fireEvent.click(screen.getByRole('button', { name: 'Chạy SQL và dùng kết quả làm đáp án' }))
  await screen.findByRole('cell', { name: '1' })
  fireEvent.click(screen.getByRole('button', { name: 'Lưu câu hỏi' }))
  await waitFor(() => expect(onSaved).toHaveBeenCalled())
  expect(workspaceApi.saveQuestion).toHaveBeenCalledWith(
    expect.objectContaining({
      previewToken: 'signed-preview',
      prerequisiteIds: [],
      referenceSql: 'SELECT 1 AS value',
    }),
  )
  expect(workspaceApi.questionPreview).toHaveBeenCalledTimes(1)
})

it('chọn tiên quyết gián tiếp và bỏ một câu trong chuỗi luôn hiện popup', async () => {
  showQuestion()
  fireEvent.click(screen.getByRole('checkbox', { name: /Chọn câu tiên quyết 2/ }))
  expect((await screen.findAllByText('Bổ sung câu tiên quyết?')).length).toBeGreaterThan(0)
  fireEvent.click(screen.getByRole('button', { name: 'Bổ sung và chọn' }))
  const first = screen.getByRole('checkbox', { name: /Chọn câu tiên quyết 1/ })
  const second = screen.getByRole('checkbox', { name: /Chọn câu tiên quyết 2/ })
  await waitFor(() => {
    expect(first).toBeChecked()
    expect(second).toBeChecked()
  })
  fireEvent.click(first)
  expect((await screen.findAllByText('Bỏ câu tiên quyết?')).length).toBeGreaterThan(0)
  fireEvent.click(screen.getByRole('button', { name: 'Bỏ cả nhóm phụ thuộc' }))
  await waitFor(() => {
    expect(first).not.toBeChecked()
    expect(second).not.toBeChecked()
  })
})

it('SQL đáp án lỗi thì popup báo lỗi và chưa cho lưu câu', async () => {
  vi.mocked(workspaceApi.questionPreview).mockRejectedValue(new Error('PostgreSQL: syntax error'))
  const onSaved = showQuestion()
  fireEvent.click(screen.getByRole('button', { name: 'Chạy SQL và dùng kết quả làm đáp án' }))
  expect(await screen.findByText('PostgreSQL: syntax error')).toBeInTheDocument()
  expect(workspaceApi.saveQuestion).not.toHaveBeenCalled()
  expect(onSaved).not.toHaveBeenCalled()
})

it('tạo database thủ công gửi cấu trúc và dữ liệu mẫu đúng API', async () => {
  const onSaved = vi.fn()
  render(
    <AntApp>
      <DatabaseEditor onClose={vi.fn()} onSaved={onSaved} />
    </AntApp>,
  )
  fireEvent.change(screen.getByLabelText(/Tên database/), { target: { value: 'manual_db' } })
  const editors = screen.getAllByRole('textbox')
  const ddl = editors.find((node) => node.getAttribute('placeholder')?.includes('CREATE'))
  const seed = editors.find((node) => node.getAttribute('placeholder')?.includes('INSERT'))
  expect(ddl).toBeDefined()
  expect(seed).toBeDefined()
  fireEvent.change(ddl!, { target: { value: 'CREATE TABLE items(id int)' } })
  fireEvent.change(seed!, { target: { value: 'INSERT INTO items VALUES(1)' } })
  fireEvent.click(screen.getByRole('button', { name: 'Tạo database' }))
  await waitFor(() => expect(onSaved).toHaveBeenCalled())
  expect(workspaceApi.createDatabase).toHaveBeenCalledWith(
    expect.objectContaining({
      databaseName: 'manual_db',
      ddl: 'CREATE TABLE items(id int)',
      seed: 'INSERT INTO items VALUES(1)',
    }),
  )
})
