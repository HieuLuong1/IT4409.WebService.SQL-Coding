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

export const useLectures = () => useQuery({ queryKey: ['lectures'], queryFn: lectureApi.list })