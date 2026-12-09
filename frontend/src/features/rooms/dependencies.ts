import type { Question } from './model'

export function prerequisiteClosure(questions: Question[], roots: string[]): string[] {
  const nodes = new Map(questions.map((q) => [q.id, q]))
  const found = new Set<string>()
  const stack = [...roots]
  while (stack.length) {
    const id = stack.pop()!
    if (found.has(id)) continue
    found.add(id)
    stack.push(...(nodes.get(id)?.prerequisiteIds ?? []))
  }
  return [...found]
}

export function missingPrerequisites(questions: Question[], selected: string[]): string[] {
  const chosen = new Set(selected)
  return prerequisiteClosure(questions, selected).filter((id) => !chosen.has(id))
}

export function questionLabel(questions: Question[], id: string): string {
  const question = questions.find((q) => q.id === id)
  return question ? `Câu ${question.order}` : `Câu #${id}`
}

export function prerequisiteDescription(questions: Question[], question: Question): string {
  const direct = question.prerequisiteIds ?? []
  if (!direct.length) return ''
  const indirect = prerequisiteClosure(questions, direct).filter((id) => !direct.includes(id))
  const labels = (ids: string[]) =>
    [...ids]
      .sort(
        (a, b) =>
          (questions.find((q) => q.id === a)?.order ?? 0) -
          (questions.find((q) => q.id === b)?.order ?? 0),
      )
      .map((id) => questionLabel(questions, id))
      .join(', ')
  return `Tiên quyết: ${labels(direct)}${indirect.length ? ` · Gián tiếp: ${labels(indirect)}` : ''}`
}

// Hide only a redundant leading dependency annotation when explicit badges are available.
// The bank content and frozen room definitions are never rewritten.
export function questionPrompt(question: Question): string {
  if (!question.prerequisiteIds?.length) return question.content
  const sequence = String.raw`\d+(?:\s*(?:,|và|→|->|-)\s*(?:câu\s*)?\d+)*`
  const prefix = new RegExp(
    String.raw`^\s*(?:Phụ thuộc\s+(?:các\s+)?câu\s+${sequence}|Sau khi hoàn thành\s+(?:các\s+)?câu\s+${sequence})\s*[.:]\s*`,
    'iu',
  )
  return question.content.replace(prefix, '')
}
