import type { Question, Submission, SqlResultData } from '@/features/rooms/model'

export type Assessment = {
  score: number | null
  correct: boolean | null
  label: string
  compared: boolean
}
export function assessAnswer(question: Question, answer?: Submission): Assessment {
  const pending = (label: string): Assessment => ({
    score: null,
    correct: null,
    label,
    compared: false,
  })
  if (!answer) return pending('Chưa nộp')
  if (answer.executionError) return { score: 0, correct: false, label: 'Lỗi SQL', compared: true }
  const actual = answer.executionResult
  const expected = question.expectedResult
  if (
    actual &&
    expected &&
    typeof expected === 'object' &&
    !Array.isArray(expected) &&
    'columns' in expected &&
    'rows' in expected
  ) {
    const target = expected as SqlResultData
    if (!Array.isArray(target.columns) || !Array.isArray(target.rows))
      return pending('Chưa có đáp án hợp lệ')
    if (actual.truncated || target.truncated) return pending('Kết quả chưa đầy đủ')
    // Empty DDL/DML output cannot prove that database structures or data match.
    if (!target.columns.length || !actual.columns.length)
      return pending('Cần chấm trạng thái database')
    const sameColumns = JSON.stringify(actual.columns) === JSON.stringify(target.columns)
    const rows = (value: unknown[][]) => value.map((row) => JSON.stringify(row)).sort()
    const correct =
      sameColumns && JSON.stringify(rows(actual.rows)) === JSON.stringify(rows(target.rows))
    return {
      score: correct ? Number(question.points) : 0,
      correct,
      label: correct ? 'Đúng' : 'Sai',
      compared: true,
    }
  }
  if (answer.score != null)
    return {
      score: Number(answer.score),
      correct: answer.correct,
      label: 'Đã chấm',
      compared: false,
    }
  return pending(actual ? 'Chưa có kết quả đáp án' : 'Chờ kết quả chạy')
}
