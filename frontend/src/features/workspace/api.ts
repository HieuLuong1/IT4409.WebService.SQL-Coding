import { apiClient } from '@/api/client'
import { getSession } from '@/features/auth/session'
import { roomPayload } from './helpers'
import type { RoomDesign } from './design'
import type {
  Attempt,
  AttemptSampleData,
  BankQuestion,
  DatabaseInspection,
  DatabasePage,
  DatabaseTableName,
  PracticeDatabase,
  Question,
  Room,
  RoomPage,
  SqlResultData,
  Student,
  SubmissionReceipt,
  Submission,
} from './types'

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
  finishWithDrafts: async (attempt: Attempt, answers: {
    questionId: number; query: string; executionToken?: string
  }[]) =>
    (await apiClient.post<Attempt>(`/workspace/attempts/${attempt.id}/finish-with-drafts`, {
      userId: Number(attempt.userId), answers,
    }, { timeout: 180_000 })).data,
  submitAnswer: async (attempt: Attempt, questionId: string, query: string, executionToken?: string) =>
    (await apiClient.post<SubmissionReceipt>(`/workspace/attempts/${attempt.id}/submit-answer`, {
      userId: Number(attempt.userId), questionId: Number(questionId), query, executionToken,
    }, { timeout: 120_000 })).data,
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
  roomPage: async (params: {
    page: number; search: string; mode?: string; status?: string; visibility?: string
  }, signal?: AbortSignal) =>
    (await apiClient.get<RoomPage>('/workspace/rooms-page', {
      params: { ...params, page_size: 6 }, signal,
    })).data,
  rooms: async () => (await apiClient.get<Room[]>('/workspace/rooms', { params: { summary: getSession()?.user.role === 'student' } })).data,
  room: async (id: string, study = false, includeSubmissions = true) =>
    (
      await apiClient.get<Room>(`/workspace/rooms/${id}`, {
        params: { study, include_submissions: includeSubmissions },
      })
    ).data,
  attemptSubmissions: async (attempt: Attempt, signal?: AbortSignal) =>
    (await apiClient.get<Submission[]>(`/workspace/attempts/${attempt.id}/submissions`, {
      params: { user_id: Number(attempt.userId) }, signal,
    })).data,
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
