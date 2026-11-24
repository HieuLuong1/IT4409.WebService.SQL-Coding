import { useQuery } from '@tanstack/react-query'
import { apiClient } from '@/api/client'

export interface ChapterSummary {
    id: number
    title: string
    order: number
    slideCount: number
    questionCount: number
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
        (await apiClient.post<{ id: number }>('/lectures/revision-sessions', { chapterId, questionIds })).data,
    end: (id: number) => apiClient.post(`/lectures/revision-sessions/${id}/end`),
    list: async (params: {
        chapterId?: number
        q?: string
        state?: RevisionSession['status']
        limit?: number
        offset?: number
    }) =>
        (await apiClient.get<{ total: number; items: RevisionSession[] }>('/lectures/revision-sessions', { params }))
            .data,
    remove: (id: number) => apiClient.delete(`/lectures/revision-sessions/${id}`),
}

export const useLectures = () => useQuery({ queryKey: ['lectures'], queryFn: lectureApi.list })