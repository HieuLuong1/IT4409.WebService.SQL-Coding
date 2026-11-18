import axios from 'axios'
import { apiClient } from '@/api/client'

export interface PracticeDatabase {
  id: string
  schemaName: string
  note: string
}
export interface Question {
  id: string
  content: string
  referenceSql: string
  expectedResult: unknown
  points: number
  order: number
  unlock: boolean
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
}
export interface RoomAttempt {
  id: string
  roomId: string
  userId: string
  studentName: string
  databaseId: string | null
  startedAt: string
  submissionCount: number
  lastSubmittedAt: string | null
  status?: string
  endsAt?: string | null
  finishedAt?: string | null
}
export interface Room {
  id: string
  code: string
  name: string
  description: string
  visibility: 'public' | 'private'
  status: string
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
  id: string
  userId: string
  roomId: string
  status?: string
  startedAt?: string
  endsAt?: string | null
  finishedAt?: string | null
  resumed?: boolean
}
export const uid = () => `new-${crypto.randomUUID()}`
export const statusLabels: Record<string, string> = {
  open: 'Đang mở',
  paused: 'Tạm dừng',
  closed: 'Đã đóng',
}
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
    code: `QX-${crypto.randomUUID().slice(0, 8).toUpperCase()}`,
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
    code: room.code,
    name: room.name,
    description: room.description,
    visibility: room.visibility,
    status: room.status,
    duration: room.duration,
    startsAt: room.startsAt ? new Date(room.startsAt).toISOString() : null,
    endsAt: room.endsAt ? new Date(room.endsAt).toISOString() : null,
    databases: room.databases.map((d) => ({
      schemaName: d.schemaName,
      note: d.note,
      id: d.id.startsWith('new-') ? null : Number(d.id),
    })),
    questions: room.questions.map((q) => ({
      content: q.content,
      referenceSql: q.referenceSql,
      expectedResult: q.expectedResult,
      points: q.points,
      order: q.order,
      unlock: q.unlock,
      id: q.id.startsWith('new-') ? null : Number(q.id),
    })),
  }
}
export const workspaceApi = {
  rooms: async () => (await apiClient.get<Room[]>('/workspace/rooms')).data,
  room: async (id: string) => (await apiClient.get<Room>(`/workspace/rooms/${id}`)).data,
  save: async (room: Room) =>
    room.id.startsWith('new-')
      ? (await apiClient.post<Room>('/workspace/rooms', roomPayload(room))).data
      : (await apiClient.put<Room>(`/workspace/rooms/${room.id}`, roomPayload(room))).data,
  remove: async (id: string) => {
    await apiClient.delete(`/workspace/rooms/${id}`)
  },
  students: async () => (await apiClient.get<Student[]>('/workspace/students')).data,
  joinByCode: async (code: string) =>
    (await apiClient.post<Attempt>('/workspace/join', { code: code.trim() })).data,
  join: async (roomId: string, userId: number, databaseId: string, code: string) =>
    (
      await apiClient.post<Attempt>(`/workspace/rooms/${roomId}/attempts`, {
        userId,
        databaseId: databaseId ? Number(databaseId) : null,
        code,
      })
    ).data,
  submit: async (attempt: Attempt, questionId: string, query: string) =>
    (
      await apiClient.post(`/workspace/attempts/${attempt.id}/submissions`, {
        userId: Number(attempt.userId),
        questionId: Number(questionId),
        query,
      })
    ).data,
  finish: async (attemptId: string) =>
    (await apiClient.post<Attempt>(`/workspace/attempts/${attemptId}/finish`)).data,
  grade: async (submissionId: string, score: number) =>
    (await apiClient.put(`/workspace/submissions/${submissionId}/grade`, { score })).data,
}
export function apiError(error: unknown): string {
  if (!axios.isAxiosError(error)) return error instanceof Error ? error.message : 'Có lỗi xảy ra.'
  const detail: unknown = error.response?.data?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail))
    return detail.map((item) => String(item.msg ?? 'Dữ liệu không hợp lệ')).join('; ')
  return 'Không kết nối được backend. Hãy bật FastAPI tại cổng 8000.'
}
