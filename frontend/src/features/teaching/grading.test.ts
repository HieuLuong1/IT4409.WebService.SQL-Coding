import { expect, it } from 'vitest'
import type { Question, Submission } from '@/features/workspace/types'
import { assessAnswer } from './grading'
const question: Question = {
  id: '1',
  content: 'Danh sách',
  referenceSql: 'SELECT value FROM test',
  expectedResult: { columns: ['value'], rows: [[1], [2], [2]], truncated: false },
  points: 5,
  order: 1,
  unlock: true,
}
const answer: Submission = {
  id: '1',
  attemptId: '1',
  userId: '1',
  studentName: 'A',
  questionId: '1',
  query: 'SELECT value FROM test',
  score: null,
  correct: null,
  createdAt: '2026-12-04T00:00:00Z',
}
it('does not infer points from a preview result before final submission', () => {
  expect(
    assessAnswer(question, {
      ...answer,
      executionResult: { columns: ['value'], rows: [[1], [2], [2]], truncated: false, message: '' },
    }),
  ).toMatchObject({ score: null, correct: null })
})
it('does not grade SQL errors before final submission', () => {
  expect(assessAnswer(question, { ...answer, executionError: 'SQL error' })).toMatchObject({
    score: null,
    correct: null,
  })
})
it('shows only the final score stored by the server, including zero', () => {
  expect(assessAnswer(question, { ...answer, score: 5, correct: true })).toMatchObject({
    score: 5,
    correct: true,
  })
  expect(assessAnswer(question, { ...answer, score: 0, correct: false })).toMatchObject({
    score: 0,
    correct: false,
  })
})
it('distinguishes missing answers and missing run results', () => {
  expect(assessAnswer(question)).toMatchObject({ score: null, label: 'Chưa nộp' })
  expect(assessAnswer(question, answer)).toMatchObject({ score: null, label: 'Chờ kết quả chạy' })
})

it('câu không trả lời chỉ nhận 0 sau khi đã nộp toàn bộ', () => {
  const question = { id: 'q', points: 5 } as Parameters<typeof assessAnswer>[0]
  expect(assessAnswer(question).score).toBeNull()
  expect(assessAnswer(question, undefined, true)).toMatchObject({
    score: 0,
    label: 'Không trả lời',
  })
})
