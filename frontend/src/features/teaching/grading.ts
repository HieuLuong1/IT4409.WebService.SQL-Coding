import type { Question, Submission } from '@/features/workspace/types'

export type Assessment = {
  score: number | null
  correct: boolean | null
  label: string
  compared: boolean
}
export function assessAnswer(
  _question: Question,
  answer?: Submission,
  finalized = false,
): Assessment {
  const pending = (label: string): Assessment => ({
    score: null,
    correct: null,
    label,
    compared: false,
  })
  if (!answer)
    return finalized
      ? { score: 0, correct: false, label: 'Không trả lời', compared: false }
      : pending('Chưa nộp')
  if (answer.score != null)
    return {
      score: Number(answer.score),
      correct: answer.correct,
      label: answer.executionError
        ? 'Lỗi SQL'
        : answer.correct === true
          ? 'Đúng'
          : answer.correct === false
            ? 'Sai'
            : 'Đã chấm',
      compared: false,
    }
  return pending(answer.executionResult || answer.executionError ? 'Chưa chấm' : 'Chờ kết quả chạy')
}
