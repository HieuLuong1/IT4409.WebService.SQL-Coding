import { expect, it } from 'vitest'
import type { Question, Submission } from '@/features/rooms/model'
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
it('awards full points for matching rows regardless of row order', () => {
  expect(
    assessAnswer(question, {
      ...answer,
      executionResult: { columns: ['value'], rows: [[2], [1], [2]], truncated: false, message: '' },
    }),
  ).toMatchObject({ score: 5, correct: true })
})
it('preserves duplicates and nulls when comparing values', () => {
  expect(
    assessAnswer(question, {
      ...answer,
      executionResult: { columns: ['value'], rows: [[1], [2]], truncated: false, message: '' },
    }),
  ).toMatchObject({ score: 0, correct: false })
  expect(
    assessAnswer(question, {
      ...answer,
      executionResult: {
        columns: ['value'],
        rows: [[1], [2], [null]],
        truncated: false,
        message: '',
      },
    }),
  ).toMatchObject({ score: 0, correct: false })
})
it('does not grade missing results, truncated results or empty DDL output as correct', () => {
  expect(assessAnswer(question, answer).score).toBeNull()
  expect(
    assessAnswer(question, {
      ...answer,
      executionResult: { columns: ['value'], rows: [[1]], truncated: true, message: '' },
    }).score,
  ).toBeNull()
  expect(
    assessAnswer(
      { ...question, expectedResult: { columns: [], rows: [] } },
      { ...answer, executionResult: { columns: [], rows: [], truncated: false, message: '' } },
    ).score,
  ).toBeNull()
})
it('does not equate column names or cell types that differ', () => {
  expect(
    assessAnswer(question, {
      ...answer,
      executionResult: { columns: ['other'], rows: [[1], [2], [2]], truncated: false, message: '' },
    }).score,
  ).toBe(0)
  expect(
    assessAnswer(question, {
      ...answer,
      executionResult: {
        columns: ['value'],
        rows: [['1'], [2], [2]],
        truncated: false,
        message: '',
      },
    }).score,
  ).toBe(0)
})
