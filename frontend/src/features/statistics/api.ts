import { apiClient } from '@/api/client'
import type { RoomPresence } from '@/features/workspace/realtime'

export interface Statistics {
  summary: {
    rooms: number
    openRooms: number
    students: number
    attempts: number
    submissions: number
    in_progress: number
    finished: number
    expired: number
    fully_graded: number
    awaiting_grading: number
    average_score: number | null
    highest_score: number | null
    passed: number
  }
  distribution: { label: string; count: number }[]
  entries: ScoreEntry[]
  page: number
  pageSize: number
  total: number
}

export interface ScoreEntry {
  attemptId: string
  roomId: string
  roomName: string
  userId: string
  studentName: string
  username: string
  startedAt: string
  finishedAt: string | null
  status: string
  score: number | null
  maxScore: number
  scoreOutOf10: number | null
  isExam?: boolean
  gradeProof?: {
    gradeHash: string
    status: 'pending' | 'confirmed' | 'failed'
    transactionHash: string | null
  } | null
  completed?: boolean
  unansweredQuestions?: number
  gradeStatus: 'graded' | 'partial' | 'pending' | 'empty' | 'unverified'
  questionCount: number
  answeredQuestions: number
  gradedQuestions: number
  submissionCount: number
  lastSubmittedAt: string | null
  violations: number
  rank: number | null
}

export interface ActivityFeed {
  items: {
    id: string
    type: string
    roomId: string
    roomName: string
    userId: string | null
    actor: string | null
    detail: string | null
    occurredAt: string
  }[]
  page: number
  pageSize: number
  total: number
}

export interface RealtimeMetrics {
  scope: string
  connections: number
  peakConnections: number
  onlineStudents: number
  connectionLimit: number
  studentsPerRoomLimit: number
  queueSize: number
  slowDisconnects: number
  benchmarkedCapacity: number | null
  sandboxConcurrentOperations: number
  rooms: RoomPresence[]
}

export const statisticsApi = {
  scores: async (roomId: string, page: number, search = '', filter = 'all') =>
    (
      await apiClient.get<Statistics>('/workspace/analytics', {
        params: {
          room_id: roomId || undefined,
          page,
          page_size: 25,
          search: search || undefined,
          filter,
        },
      })
    ).data,
  activities: async (roomId: string, page: number) =>
    (
      await apiClient.get<ActivityFeed>('/workspace/activities', {
        params: { room_id: roomId || undefined, page, page_size: 15 },
      })
    ).data,
  metrics: async () => (await apiClient.get<RealtimeMetrics>('/workspace/realtime/metrics')).data,
}
