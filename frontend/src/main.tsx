import { StrictMode } from 'react'
import '@/styles/global.css'
import { createRoot } from 'react-dom/client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { App as AntApp, ConfigProvider } from 'antd'
import viVN from 'antd/locale/vi_VN'
import { createBrowserRouter, Navigate, RouterProvider } from 'react-router'
import { App } from '@/App'
import { DatabasesWorkspace } from '@/features/databases/DatabasesWorkspace'
import { RoomDetail } from '@/features/rooms/RoomDetail'
import { RoomsWorkspace } from '@/features/rooms/RoomsWorkspace'
import { StudentWorkspace } from '@/features/practice/StudentWorkspace'
import { QuestionsWorkspace } from '@/features/questions/QuestionsWorkspace'
import { PracticeRoomsPage } from '@/features/practice/PracticeRoomsPage'
import { ExamRoomsPage } from '@/features/exams/ExamRoomsPage'
import { CourseRoadmapPage } from '@/features/review/CourseRoadmapPage'
import { ChapterLessonsPage } from '@/features/review/ChapterLessonsPage'
import { SlideViewerPage } from '@/features/review/SlideViewerPage'
import { QuizChaptersPage } from '@/features/review/QuizChaptersPage'
import { ChapterQuizPage } from '@/features/review/ChapterQuizPage'
import { LoginPage } from '@/features/auth/LoginPage'
import { RequireAuth, RequireTeacher } from '@/features/auth/RequireAuth'
import { StatisticsPage } from '@/features/statistics/StatisticsPage'

// Khai báo route ở đây; mỗi trang nằm trong src/features/<module>/
const router = createBrowserRouter([
  { path: '/', element: <Navigate to="/workspace" replace /> },
  { path: '/login', element: <LoginPage /> },
  {
    path: '/workspace',
    element: (
      <RequireAuth>
        <App />
      </RequireAuth>
    ),
    children: [
      { index: true, element: <RoomsWorkspace /> },
      { path: 'practice', element: <PracticeRoomsPage /> },
      { path: 'exams', element: <ExamRoomsPage /> },
      {
        path: 'rooms/:id',
        element: (
          <RequireTeacher>
            <RoomDetail />
          </RequireTeacher>
        ),
      },
      {
        path: 'databases',
        element: (
          <RequireTeacher>
            <DatabasesWorkspace />
          </RequireTeacher>
        ),
      },
      {
        path: 'questions',
        element: (
          <RequireTeacher>
            <QuestionsWorkspace />
          </RequireTeacher>
        ),
      },
      {
        path: 'statistics',
        element: (
          <RequireTeacher>
            <StatisticsPage />
          </RequireTeacher>
        ),
      },
      { path: 'student/:id', element: <StudentWorkspace /> },
      { path: 'lectures', element: <CourseRoadmapPage /> },
      { path: 'lectures/chapters/:chapterId', element: <ChapterLessonsPage /> },
      { path: 'lectures/slides/:slideId', element: <SlideViewerPage /> },
      { path: 'quiz', element: <QuizChaptersPage /> },
      { path: 'quiz/:chapterId', element: <ChapterQuizPage /> },
    ],
  },
  { path: '*', element: <Navigate to="/workspace" replace /> },
])

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ConfigProvider
      locale={viVN}
      theme={{
        token: {
          colorPrimary: '#b61024',
          colorError: '#b61024',
          borderRadius: 8,
          controlHeight: 40,
          fontFamily: "-apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif",
        },
      }}
    >
      <AntApp>
        <QueryClientProvider client={new QueryClient()}>
          <RouterProvider router={router} />
        </QueryClientProvider>
      </AntApp>
    </ConfigProvider>
  </StrictMode>,
)
