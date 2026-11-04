/** Fields awaiting backend support. Never sent as if they belonged to the SQL schema. */
export type RoomMode = 'practice' | 'exam' | 'unclassified'
export interface SqlDraft {
  ddl: string
  seed: string
  ddlFile?: string
  seedFile?: string
}
export interface RoomDesign {
  mode: RoomMode
  topic: string
  creatorName: string
  questionCount: number | null
  databaseSql: Record<string, SqlDraft>
}
export const DESIGN_KEY = 'queryx.room-designs.v1'
export const modeLabels: Record<RoomMode, string> = {
  practice: 'Luyện tập',
  exam: 'Phòng thi',
  unclassified: 'Chưa phân loại',
}
export const emptySql = (): SqlDraft => ({ ddl: '', seed: '' })
export const blankDesign = (mode: RoomMode = 'unclassified'): RoomDesign => ({
  mode,
  topic: '',
  creatorName: '',
  questionCount: null,
  databaseSql: {},
})
export function readDesigns(): Record<string, RoomDesign> {
  try {
    const raw: unknown = JSON.parse(localStorage.getItem(DESIGN_KEY) || '{}')
    if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return {}
    const result: Record<string, RoomDesign> = {}
    for (const [id, value] of Object.entries(raw)) {
      if (!value || typeof value !== 'object') continue
      const d = value as RoomDesign
      if (
        !['practice', 'exam', 'unclassified'].includes(d.mode) ||
        typeof d.topic !== 'string' ||
        typeof d.creatorName !== 'string' ||
        !(
          d.questionCount === null ||
          (Number.isInteger(d.questionCount) && d.questionCount >= 0)
        ) ||
        !d.databaseSql ||
        typeof d.databaseSql !== 'object' ||
        Array.isArray(d.databaseSql)
      )
        continue
      if (
        Object.values(d.databaseSql).some(
          (s) =>
            !s ||
            typeof s.ddl !== 'string' ||
            typeof s.seed !== 'string' ||
            (s.ddlFile !== undefined && typeof s.ddlFile !== 'string') ||
            (s.seedFile !== undefined && typeof s.seedFile !== 'string'),
        )
      )
        continue
      result[id] = d
    }
    return result
  } catch {
    return {}
  }
}
export function downloadDesign(name: string, value: unknown) {
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(value, null, 2)], { type: 'application/json' }),
  )
  const link = document.createElement('a')
  link.href = url
  link.download = `${name.replace(/[^a-zA-Z0-9_-]/g, '_')}-ban-thiet-ke.json`
  document.body.appendChild(link)
  link.click()
  link.remove()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}
