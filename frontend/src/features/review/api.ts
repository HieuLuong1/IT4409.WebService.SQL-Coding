import { useQuery } from '@tanstack/react-query'
import { API_BASE_URL, apiClient } from '@/api/client'
import { getSession } from '@/features/auth/session'

export interface ChapterSummary {
  id: number
  title: string
  order: number
  slideCount: number
  questionCount: number
  /** Slide đầu tiên của chương: bấm vào chương là mở thẳng trang xem slide */
  firstSlideId: number | null
}
export interface Lecture {
  id: number
  title: string
  description: string
  chapters: ChapterSummary[]
}
export interface SlideSummary {
  id: number
  title: string
  url: string
}
export interface ChapterDetail {
  id: number
  title: string
  order: number
  lectureId: number
  lectureTitle: string
  slides: SlideSummary[]
}
export interface QuizOption {
  key: string
  text: string
}
export interface TheoryQuestion {
  id: number
  content: string
  options: QuizOption[]
  correctOption: string
  source: string | null
  slideCheckpoint: number | null
}
export interface SlideDetail {
  id: number
  title: string
  url: string
  chapterId: number
  chapterTitle: string
  index: number
  total: number
  prevSlideId: number | null
  nextSlideId: number | null
  questions: TheoryQuestion[]
  fallbackQuestions: TheoryQuestion[]
}
export interface ChapterQuiz {
  chapter: { id: number; title: string; lectureTitle: string }
  questions: TheoryQuestion[]
  /** Đề AI: backend đã tạo sẵn phiên ôn tập (dùng để đếm lượt AI mỗi ngày) */
  sessionId?: number | null
}
export interface AiStatus {
  enabled: boolean
  model: string
  /** null = không giới hạn (giảng viên, admin) */
  limit: number | null
  used: number
  remaining: number | null
}

export const lectureApi = {
  list: async () => (await apiClient.get<Lecture[]>('/lectures')).data,
  chapter: async (chapterId: number) =>
    (await apiClient.get<ChapterDetail>(`/lectures/chapters/${chapterId}`)).data,
  slide: async (slideId: number) =>
    (await apiClient.get<SlideDetail>(`/lectures/slides/${slideId}`)).data,
  quiz: async (chapterId: number, limit = 5) =>
    (
      await apiClient.get<ChapterQuiz>(`/lectures/chapters/${chapterId}/questions`, {
        params: { limit },
      })
    ).data,
  /** AI đọc slide của chương rồi tạo đề mới (mất khoảng 10-40 giây nên nới timeout). */
  aiQuiz: async (chapterId: number, count = 5) =>
    (
      await apiClient.post<ChapterQuiz>(`/lectures/chapters/${chapterId}/ai-quiz`, null, {
        params: { count },
        timeout: 300_000, // có thể thử lại + chuyển model dự phòng khi Google quá tải
      })
    ).data,
  aiStatus: async () => (await apiClient.get<AiStatus>('/lectures/ai/status')).data,
}

/** AI đã bật chưa và sinh viên còn bao nhiêu lượt tạo đề hôm nay. */
export function useAiStatus() {
  return useQuery({ queryKey: ['ai-status'], queryFn: lectureApi.aiStatus, staleTime: 0 })
}

/** Log phiên ôn tập (bảng session_revisions, không lưu điểm) — admin xem ở trang "Log ôn tập". */
export interface RevisionSession {
  id: number
  userId: number
  username: string
  fullName: string | null
  chapterId: number
  chapterTitle: string
  lectureTitle: string | null
  questionCount: number
  questions: { id: number; order: number | null; content: string }[]
  startedAt: string | null
  endedAt: string | null
  durationSeconds: number | null
  status: 'finished' | 'in_progress' | 'abandoned'
}

export const revisionSessionApi = {
  start: async (chapterId: number, questionIds: number[]) =>
    (
      await apiClient.post<{ id: number }>('/lectures/revision-sessions', {
        chapterId,
        questionIds,
      })
    ).data,
  end: (id: number) => apiClient.post(`/lectures/revision-sessions/${id}/end`),
  /**
   * Đánh dấu bỏ dở khi rời trang mà chưa xem kết quả. Dùng fetch keepalive để request
   * vẫn được gửi đi cả khi đóng tab / tải lại trang (axios bị huỷ lúc trang đóng).
   */
  abandon: (id: number) => {
    const session = getSession()
    void fetch(`${API_BASE_URL}/lectures/revision-sessions/${id}/abandon`, {
      method: 'POST',
      keepalive: true,
      headers: session ? { Authorization: `Bearer ${session.token}` } : {},
    }).catch(() => {})
  },
  list: async (params: {
    chapterId?: number
    q?: string
    state?: RevisionSession['status']
    limit?: number
    offset?: number
  }) =>
    (
      await apiClient.get<{ total: number; items: RevisionSession[] }>(
        '/lectures/revision-sessions',
        { params },
      )
    ).data,
  remove: (id: number) => apiClient.delete(`/lectures/revision-sessions/${id}`),
}

export const useLectures = () => useQuery({ queryKey: ['lectures'], queryFn: lectureApi.list })

// ---------- Giáo viên: quản lý bài giảng và ngân hàng câu hỏi ----------

export interface ManagedSlide {
  id: number
  title: string
  url: string
  /** Cảnh báo khi link không phải Google Drive (AI không đọc được) */
  warning: string | null
}
export interface ManagedChapter {
  id: number
  title: string
  order: number
  activeCount: number
  hiddenCount: number
  slides: ManagedSlide[]
}
export interface ManagedLecture {
  id: number
  title: string
  description: string
  ownerName: string | null
  /** Bài giảng do chính người đang đăng nhập tạo */
  mine: boolean
  /** Được sửa/xoá (bài giảng do chính giáo viên này tạo) */
  canEdit: boolean
  chapters: ManagedChapter[]
}
export type QuestionStatus = 'active' | 'hidden'
export interface ManagedQuestion extends TheoryQuestion {
  status: QuestionStatus
}
export interface QuestionInput {
  content: string
  options: Record<'A' | 'B' | 'C' | 'D', string>
  correctOption: 'A' | 'B' | 'C' | 'D'
  source: string
  status: QuestionStatus
  slideCheckpoint: number | null
}

const M = '/lectures/manage'
export const manageApi = {
  overview: async () => (await apiClient.get<ManagedLecture[]>(M)).data,
  createLecture: async (data: { title: string; description: string }) =>
    (await apiClient.post<{ id: number }>(`${M}/lectures`, data)).data,
  updateLecture: (id: number, data: { title: string; description: string }) =>
    apiClient.put(`${M}/lectures/${id}`, data),
  deleteLecture: (id: number) => apiClient.delete(`${M}/lectures/${id}`),

  createChapter: async (lectureId: number, data: { title: string; order: number | null }) =>
    (await apiClient.post<{ id: number }>(`${M}/lectures/${lectureId}/chapters`, data)).data,
  updateChapter: (id: number, data: { title: string; order: number | null }) =>
    apiClient.put(`${M}/chapters/${id}`, data),
  deleteChapter: (id: number) => apiClient.delete(`${M}/chapters/${id}`),

  createSlide: async (chapterId: number, data: { title: string; url: string }) =>
    (
      await apiClient.post<{ id: number; warning: string | null }>(
        `${M}/chapters/${chapterId}/slides`,
        data,
      )
    ).data,
  updateSlide: async (id: number, data: { title: string; url: string }) =>
    (await apiClient.put<{ id: number; warning: string | null }>(`${M}/slides/${id}`, data)).data,
  deleteSlide: (id: number) => apiClient.delete(`${M}/slides/${id}`),

  questions: async (chapterId: number) =>
    (
      await apiClient.get<{ canEdit: boolean; questions: ManagedQuestion[] }>(
        `${M}/chapters/${chapterId}/questions`,
      )
    ).data,
  createQuestion: async (chapterId: number, data: QuestionInput) =>
    (await apiClient.post<ManagedQuestion>(`${M}/chapters/${chapterId}/questions`, data)).data,
  updateQuestion: async (id: number, data: QuestionInput) =>
    (await apiClient.put<ManagedQuestion>(`${M}/questions/${id}`, data)).data,
  deleteQuestion: (id: number) => apiClient.delete(`${M}/questions/${id}`),
}
