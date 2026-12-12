import type { RoomDesign } from './design'
import axios from 'axios'
import { apiClient } from '@/api/client'

export interface PracticeDatabase {
  canEdit?: boolean
  createdBy?: string | null
  creatorName?: string | null
  creatorUsername?: string | null
  id: string
  databaseName: string
  note: string
  usedBy?: { id: string; name: string }[]
}
export interface DatabaseTable {
  schema: string
  name: string
  bytes: number
  dataBytes: number
  indexBytes: number
  estimatedRows: number | null
  columns: { name: string; type: string; nullable: boolean; default: string | null }[]
  constraints: { name: string; type: string; definition: string }[]
  indexes: { name: string; definition: string; bytes: number }[]
}
export interface DatabaseInspection {
  databaseName: string
  available: boolean
  databaseBytes: number | null
  tableCount: number
  dataBytes: number
  indexBytes: number
  tablesTruncated: boolean
  tables: DatabaseTable[]
}
export interface DatabasePage extends SqlResultData {
  offset: number
  limit: number
  hasNext: boolean
}
export type DatabaseTableName = Pick<DatabaseTable, 'schema' | 'name'>
export interface AttemptSampleData {
  tables: DatabaseTableName[]
  tablesTruncated: boolean
  table: DatabaseTableName | null
  structure: Pick<DatabaseTable, 'columns' | 'constraints'> | null
  page: DatabasePage | null
}
export interface Question {
  canEdit?: boolean
  revision?: string
  databaseId?: string | null
  databaseName?: string | null
  id: string
  content: string
  referenceSql: string
  expectedResult: unknown
  points: number
  order: number
  unlock: boolean
  isRequired?: boolean // Legacy snapshot metadata.
  prerequisiteIds?: string[]
  dependencyStatus?: 'needs_review' | 'reviewed' | 'stale' | 'legacy'
  dependenciesConfirmed?: boolean
  previewToken?: string
}
export interface BankQuestion extends Question {
  roomId: string | null
  roomName: string | null
}
export interface Submission {
  id: string
  attemptId: string
  userId: string
  studentName: string
  questionId: string
  query: string
  correct: boolean | null
  score: number | null
  createdAt: string
  /** Server-captured result for this exact submitted SQL; never supplied by the browser. */
  executionResult?: SqlResultData | null
  executionError?: string | null
}
export interface SubmissionReceipt {
  id: string
  score: number | null
  maxScore: number
  correct: boolean | null
  message: string
}
export interface RoomAttempt {
  questions?: Question[]
  definitionSaved?: boolean
  id: string
  roomId: string
  userId: string
  studentName: string
  databaseId: string | null
  startedAt: string
  submissionCount: number
  lastSubmittedAt: string | null
  status?: string
  endedAt?: string | null
  endsAt?: string | null
}
export interface SqlRowChanges {
  primaryKey: string[]
  count: number
  rows: {
    columns: string[]
    before: (string | null)[] | null
    after: (string | null)[] | null
    columnsTruncated: boolean
  }[]
}
export type SqlTableCheck = { schema: string; name: string } & (
  | {
      kind: 'rows'
      beforeRowCount: number
      afterRowCount: number
      rowChanges?: SqlRowChanges | null
    }
  | { kind: 'columns'; columns: string[] }
  | { kind: 'drop'; missing: boolean }
)

export interface DatabaseState {
  version: number
  digest: string
  tableChecks?: SqlTableCheck[]
  tables: {
    schema: string
    name: string
    kind: string
    rowCount: number
    columns: { name: string; type: string; nullable: boolean }[]
  }[]
}
export interface SqlResultData {
  totalRows?: number
  previewToken?: string
  rowCount?: number
  comparison?: 'table' | 'state' | 'table_and_state'
  tableDigest?: string
  templateDigest?: string
  databaseState?: DatabaseState
  databaseChanged?: boolean
  executionCode?: -1 | 0
  executionToken?: string
  executionError?: string | null
  columns: string[]
  rows: unknown[][]
  truncated: boolean
  message: string
}
export interface Room {
  questionIds?: string[]
  questionRevisions?: Record<string, string>
  design?: RoomDesign | null
  id: string
  code: string
  name: string
  description: string
  visibility: 'public' | 'private'
  status: string
  canChangeDatabase?: boolean
  examDefinitionNeedsReview?: boolean
  examDefinitionFrozen?: boolean
  configuredStatus?: string
  duration: number | null
  startsAt: string | null
  endsAt: string | null
  createdAt: string
  memberCount: number
  joined?: boolean
  questionCount?: number
  submissionCount?: number
  attemptCount?: number
  databases: PracticeDatabase[]
  questions: Question[]
  submissions: Submission[]
  attempts?: RoomAttempt[]
}
export interface Student {
  id: number
  name: string
  username: string
}
export interface Attempt {
  questions?: Question[]
  definitionSaved?: boolean
  status?: 'active' | 'finished'
  state?: 'in_progress' | 'submitted' | 'expired'
  startedAt?: string
  endsAt?: string | null
  endedAt?: string | null
  resumed?: boolean
  databaseId?: string
  databaseName?: string | null
  id: string
  userId: string
  roomId: string
}
function randomUuid(): string {
  if (typeof globalThis.crypto.randomUUID === 'function') return globalThis.crypto.randomUUID()
  // HTTP LAN does not expose randomUUID; getRandomValues remains available.
  const bytes = globalThis.crypto.getRandomValues(new Uint8Array(16))
  bytes[6] = (bytes[6] & 0x0f) | 0x40
  bytes[8] = (bytes[8] & 0x3f) | 0x80
  const hex = Array.from(bytes, (byte) => byte.toString(16).padStart(2, '0')).join('')
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`
}

export const uid = () => `new-${randomUuid()}`
export const statusLabels: Record<string, string> = {
  open: 'Đang mở',
  paused: 'Tạm dừng',
  closed: 'Đã đóng',
}
export const roomClosedMessage = 'Phòng đã đóng.'

export const roomHasEnded = (room: Pick<Room, 'endsAt'>, now: number) =>
  room.endsAt !== null && Date.parse(room.endsAt) <= now

export const dateLabel = (date: string) =>
  new Date(date).toLocaleString('vi-VN', {
    hour: '2-digit',
    minute: '2-digit',
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
  })
export const questionTitle = (q: Question) => q.content.split('\n')[0]
export function blankQuestion(order: number): Question {
  return {
    id: uid(),
    content: '',
    referenceSql: '',
    expectedResult: null,
    points: 0,
    order,
    unlock: order === 1,
  }
}
export function blankRoom(): Room {
  return {
    id: uid(),
    code: `QX-${randomUuid().slice(0, 8).toUpperCase()}`,
    name: '',
    description: '',
    visibility: 'private',
    status: 'open',
    duration: null,
    startsAt: null,
    endsAt: null,
    createdAt: '',
    memberCount: 0,
    databases: [],
    questions: [],
    submissions: [],
  }
}
export function roomPayload(room: Room) {
  return {
    ...(room.questionIds !== undefined && room.databases.length > 0
      ? {
          questionIds: room.questionIds.map(Number),
          ...(room.questionRevisions &&
          Object.keys(room.questionRevisions).length === room.questionIds.length
            ? { questionRevisions: room.questionRevisions }
            : {}),
        }
      : {}),
    code: room.code,
    name: room.name,
    description: room.description,
    visibility: room.visibility,
    status: room.status,
    duration: room.duration,
    startsAt: room.startsAt ? new Date(room.startsAt).toISOString() : null,
    endsAt: room.endsAt ? new Date(room.endsAt).toISOString() : null,
    databases: room.databases.map((d) => ({
      databaseName: d.databaseName,
      note: d.note,
      id: d.id.startsWith('new-') ? null : Number(d.id),
    })),
  }
}
export const workspaceApi = {
  createDatabase: async (data: { databaseName: string; note: string; ddl: string; seed: string }) =>
    (await apiClient.post<PracticeDatabase>('/workspace/databases', data)).data,
  updateDatabase: async (database: PracticeDatabase) =>
    (
      await apiClient.put<PracticeDatabase>(`/workspace/databases/${database.id}`, {
        databaseName: database.databaseName,
        note: database.note,
      })
    ).data,
  questions: async (databaseId?: string, summary = false, signal?: AbortSignal) =>
    (
      await apiClient.get<BankQuestion[]>('/workspace/questions', {
        params: { databaseId: databaseId ? Number(databaseId) : undefined, summary },
        signal,
      })
    ).data,
  saveQuestion: async (question: Question) => {
    const { id } = question
    const data = {
      revision: question.revision,
      content: question.content,
      referenceSql: question.referenceSql,
      expectedResult: question.expectedResult,
      points: question.points,
      order: question.order,
      unlock: question.unlock,
      isRequired: question.isRequired ?? false,
      prerequisiteIds: (question.prerequisiteIds ?? []).map(Number),
      dependenciesConfirmed: Boolean(
        question.dependenciesConfirmed || question.prerequisiteIds?.length,
      ),
      previewToken: question.previewToken,
    }
    return id.startsWith('new-')
      ? (
          await apiClient.post<BankQuestion>('/workspace/questions', {
            ...data,
            databaseId: Number(question.databaseId),
          })
        ).data
      : (await apiClient.put<BankQuestion>(`/workspace/questions/${id}`, data)).data
  },
  questionPreview: async (question: Question) =>
    (
      await apiClient.post<SqlResultData>('/workspace/questions/preview', {
        databaseId: Number(question.databaseId),
        questionId: question.id.startsWith('new-') ? null : Number(question.id),
        query: question.referenceSql,
        order: question.order,
        isRequired: question.isRequired ?? false,
        prerequisiteIds: (question.prerequisiteIds ?? []).map(Number),
        dependenciesConfirmed: Boolean(
          question.dependenciesConfirmed || question.prerequisiteIds?.length,
        ),
      })
    ).data,
  copyQuestion: async (id: string, roomId: string) =>
    (await apiClient.post(`/workspace/questions/${id}/use`, { roomId: Number(roomId) })).data,
  setQuestionAvailability: async (id: string, unlock: boolean, revision?: string) =>
    (
      await apiClient.put<BankQuestion>(`/workspace/questions/${id}/availability`, {
        unlock,
        revision,
      })
    ).data,
  deleteQuestion: async (id: string) => {
    await apiClient.delete(`/workspace/questions/${id}`)
  },
  databases: async () => (await apiClient.get<PracticeDatabase[]>('/workspace/databases')).data,
  databaseInspect: async (id: string) =>
    (await apiClient.get<DatabaseInspection>(`/workspace/databases/${id}/inspect`)).data,
  databaseData: async (id: string, schema: string, table: string, offset = 0) =>
    (
      await apiClient.get<DatabasePage>(`/workspace/databases/${id}/data`, {
        params: { schema, table, offset, limit: 10 },
      })
    ).data,
  databaseRun: async (id: string, query: string) =>
    (await apiClient.post<SqlResultData>(`/workspace/databases/${id}/run`, { query })).data,
  databaseInitialize: async (id: string, query: string) =>
    (await apiClient.post(`/workspace/databases/${id}/initialize`, { query })).data,
  attempt: async (attempt: Attempt) =>
    (
      await apiClient.get<Attempt>(`/workspace/attempts/${attempt.id}`, {
        params: { user_id: Number(attempt.userId) },
      })
    ).data,
  attemptSampleData: async (
    attempt: Pick<Attempt, 'id' | 'userId'>,
    {
      table,
      offset = 0,
      includeData = true,
      signal,
    }: {
      table?: DatabaseTableName | null
      offset?: number
      includeData?: boolean
      signal: AbortSignal
    },
  ) =>
    (
      await apiClient.get<AttemptSampleData>(`/workspace/attempts/${attempt.id}/sample-data`, {
        params: {
          user_id: Number(attempt.userId),
          schema: table?.schema,
          table: table?.name,
          offset,
          include_data: includeData,
          limit: 10,
        },
        signal,
      })
    ).data,
  finish: async (attempt: Attempt) =>
    (
      await apiClient.post<Attempt>(`/workspace/attempts/${attempt.id}/finish`, {
        userId: Number(attempt.userId),
      })
    ).data,
  preview: async (
    databaseName: string,
    ddl: string,
    seed: string,
    query: string,
    databaseId?: string,
  ) =>
    (
      await apiClient.post<SqlResultData>('/workspace/sandbox/preview', {
        databaseName,
        databaseId: databaseId ? Number(databaseId) : undefined,
        ddl,
        seed,
        query,
      })
    ).data,
  run: async (attempt: Attempt, questionId: string, query: string) =>
    (
      await apiClient.post<SqlResultData>(`/workspace/attempts/${attempt.id}/run`, {
        userId: Number(attempt.userId),
        questionId: Number(questionId),
        query,
      })
    ).data,
  rooms: async () => (await apiClient.get<Room[]>('/workspace/rooms')).data,
  room: async (id: string) => (await apiClient.get<Room>(`/workspace/rooms/${id}`)).data,
  joinByCode: async (code: string) =>
    (await apiClient.post<Attempt>('/workspace/join', { code: code.trim() })).data,
  confirmExamDefinition: async (roomId: string) =>
    (await apiClient.post<Room>(`/workspace/rooms/${roomId}/exam-definition/confirm`)).data,
  save: async (room: Room, design?: RoomDesign) =>
    room.id.startsWith('new-')
      ? (
          await apiClient.post<Room>(
            '/workspace/rooms',
            {
              ...roomPayload(room),
              ...(design ? { design } : {}),
            },
            { timeout: 180_000 },
          )
        ).data
      : (
          await apiClient.put<Room>(
            `/workspace/rooms/${room.id}`,
            {
              ...roomPayload(room),
              ...(design ? { design } : {}),
            },
            { timeout: 180_000 },
          )
        ).data,
  remove: async (id: string) => {
    await apiClient.delete(`/workspace/rooms/${id}`)
  },
  students: async () => (await apiClient.get<Student[]>('/workspace/students')).data,
  join: async (roomId: string, userId: number, code: string) =>
    (
      await apiClient.post<Attempt>(`/workspace/rooms/${roomId}/attempts`, {
        userId,
        code,
      })
    ).data,
  submit: async (attempt: Attempt, questionId: string, query: string, executionToken: string) =>
    (
      await apiClient.post<SubmissionReceipt>(`/workspace/attempts/${attempt.id}/submissions`, {
        userId: Number(attempt.userId),
        questionId: Number(questionId),
        query,
        executionToken,
      })
    ).data,
}
export function apiError(error: unknown): string {
  if (!axios.isAxiosError(error)) return error instanceof Error ? error.message : 'Có lỗi xảy ra.'
  const detail: unknown = error.response?.data?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail))
    return detail.map((item) => String(item.msg ?? 'Dữ liệu không hợp lệ')).join('; ')
  if (
    detail &&
    typeof detail === 'object' &&
    'message' in detail &&
    typeof detail.message === 'string'
  )
    return 'executionCode' in detail && detail.executionCode === -1
      ? `${detail.message} (mã -1)`
      : detail.message
  if (error.code === 'ECONNABORTED' || error.code === 'ETIMEDOUT')
    return 'Yêu cầu quá thời gian chờ. Hãy tải lại dữ liệu; nếu vừa lưu, kiểm tra kết quả trước khi gửi lại vì máy chủ có thể vẫn đang xử lý.'
  if (error.response)
    return `Backend trả lỗi HTTP ${error.response.status}. Hãy kiểm tra log backend.`
  return 'Không kết nối được backend. Hãy kiểm tra kết nối và dịch vụ FastAPI tại cổng 8000.'
}

/** Team convention: a positive duration identifies an exam; no duration is practice. */
export const roomMode = (room: Pick<Room, 'duration'>): 'practice' | 'exam' =>
  room.duration != null && room.duration > 0 ? 'exam' : 'practice'
