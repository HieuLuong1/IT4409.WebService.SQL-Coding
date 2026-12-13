/** Transient editor inputs. Persisted tables and sample data live in PostgreSQL Docker. */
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
