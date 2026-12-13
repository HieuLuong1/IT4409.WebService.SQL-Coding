import { useSession } from '@/features/auth/session'
import { CourseRoadmapPage } from '@/features/review/CourseRoadmapPage'
import { LectureManagerPage } from '@/features/review/LectureManagerPage'
import { QuestionBankPage } from '@/features/review/QuestionBankPage'
import { QuizChaptersPage } from '@/features/review/QuizChaptersPage'

/** Giáo viên quản lý nội dung; sinh viên (và admin) học, làm trắc nghiệm như trước. Cùng một đường dẫn. */
function useManager() {
  return useSession()?.user.role === 'teacher'
}

/** /workspace/lectures */
export function LecturesEntry() {
  return useManager() ? <LectureManagerPage /> : <CourseRoadmapPage />
}

/** /workspace/quiz */
export function QuizEntry() {
  return useManager() ? <QuestionBankPage /> : <QuizChaptersPage />
}
