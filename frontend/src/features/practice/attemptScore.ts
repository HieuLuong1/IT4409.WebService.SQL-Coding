import type { Question, Submission } from '@/features/workspace/types'

/** Điểm của một lượt làm, tính trên bài nộp mới nhất của từng câu. */
export function attemptScore(
  submissions: Submission[],
  attemptId: string | undefined,
  questions: Question[],
) {
  const latest = new Map<string, Submission>()
  for (const submission of submissions) {
    if (submission.attemptId === attemptId) latest.set(submission.questionId, submission)
  }
  const graded = [...latest.values()].filter((s) => s.score !== null)
  return {
    latest,
    graded,
    score: graded.reduce((total, s) => total + Number(s.score), 0),
    maxScore: questions.reduce((total, q) => total + Number(q.points), 0),
  }
}

export function formatRemaining(seconds: number) {
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`
}
