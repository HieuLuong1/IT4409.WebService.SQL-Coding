import { prerequisiteClosure, questionLabel } from '@/features/workspace/prerequisites'
import type { Question } from '@/features/workspace/types'

export function PrerequisiteBadges({
  questions,
  question,
}: {
  questions: Question[]
  question: Question
}) {
  const required = prerequisiteClosure(questions, question.prerequisiteIds ?? []).sort(
    (a, b) =>
      (questions.find((q) => q.id === a)?.order ?? 0) -
      (questions.find((q) => q.id === b)?.order ?? 0),
  )
  if (!required.length) return null
  return (
    <span className="question-dependency-badge">
      Cần làm: {required.map((id) => questionLabel(questions, id)).join(' → ')}
    </span>
  )
}
