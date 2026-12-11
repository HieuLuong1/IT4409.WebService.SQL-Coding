import { questionLabel } from '@/features/workspace/prerequisites'
import type { Question } from '@/features/workspace/types'

/** Danh sách câu (nhãn + nội dung) trong các hộp thoại câu tiên quyết. */
export function DependencyList({
  questions,
  ids,
  fallback,
}: {
  questions: Question[]
  ids: string[]
  fallback?: string
}) {
  return (
    <ul>
      {ids.map((id) => (
        <li key={id}>
          <strong>{questionLabel(questions, id)}</strong>
          <span>{questions.find((q) => q.id === id)?.content ?? fallback}</span>
        </li>
      ))}
    </ul>
  )
}
