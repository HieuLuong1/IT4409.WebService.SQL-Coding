import { StrictMode } from 'react'
import '@/styles/global.css'
import { createRoot } from 'react-dom/client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { App as AntApp, ConfigProvider } from 'antd'
import viVN from 'antd/locale/vi_VN'
import { createBrowserRouter, Navigate, RouterProvider } from 'react-router'
import { App } from '@/App'
import { RoomContentWorkspace } from '@/features/content/RoomContentWorkspace'
import { RoomDetail } from '@/features/rooms/RoomDetail'
import { RoomsWorkspace } from '@/features/rooms/RoomsWorkspace'
import { StudentWorkspace } from '@/features/practice/StudentWorkspace'
import { CourseRoadmapPage } from '@/features/review/CourseRoadmapPage'
import { ChapterLessonsPage } from '@/features/review/ChapterLessonsPage'
import { SlideViewerPage } from '@/features/review/SlideViewerPage'
import { QuizChaptersPage } from '@/features/review/QuizChaptersPage'
import { ChapterQuizPage } from '@/features/review/ChapterQuizPage'
import { QuizSessionsPage } from '@/features/review/QuizSessionsPage'
import { LoginPage } from '@/features/auth/LoginPage'
import { HomeRedirect, RequireAuth, RequireTeacher } from '@/features/auth/RequireAuth'
import { StatisticsPage } from '@/features/statistics/StatisticsPage'
import { AdminLayout } from '@/features/admin/AdminLayout'
import { AdminDashboard } from '@/features/admin/AdminDashboard'
import { AccountsPage } from '@/features/admin/AccountsPage'
import { BulkImportPage } from '@/features/admin/BulkImportPage'
import { RolesPage } from '@/features/admin/RolesPage'
import { SessionsPage } from '@/features/admin/SessionsPage'
import { ViolationsPage } from '@/features/admin/ViolationsPage'

// Khai báo route ở đây; mỗi trang nằm trong src/features/<module>/
const router = createBrowserRouter([
  { path: '/', element: <HomeRedirect /> },
  { path: '/login', element: <LoginPage /> },
  {
    path: '/admin',
    element: (
      <RequireAuth roles={['admin']}>
        <AdminLayout />
      </RequireAuth>
    ),
    children: [
      { index: true, element: <AdminDashboard /> },
      { path: 'accounts', element: <AccountsPage /> },
      { path: 'import', element: <BulkImportPage /> },
      { path: 'roles', element: <RolesPage /> },
      { path: 'sessions', element: <SessionsPage /> },
      { path: 'violations', element: <ViolationsPage /> },
    ],
  },
  {
    path: '/workspace',
    element: (
      <RequireAuth>
        <App />
      </RequireAuth>
    ),
    children: [
      { index: true, element: <RoomsWorkspace /> },
      { path: 'practice', element: <Navigate to="/workspace?type=practice" replace /> },
      { path: 'exams', element: <Navigate to="/workspace?type=exam" replace /> },
      { path: 'rooms/:id', element: <RoomDetail /> },
      {
        path: 'statistics',
        element: (
          <RequireTeacher>
            <StatisticsPage />
          </RequireTeacher>
        ),
      },
      {
        path: 'resources',
        element: (
          <RequireTeacher>
            <RoomContentWorkspace />
          </RequireTeacher>
        ),
      },
      { path: 'databases', element: <Navigate to="/workspace/resources" replace /> },
      { path: 'questions', element: <Navigate to="/workspace/resources?view=questions" replace /> },
      { path: 'student/:id', element: <StudentWorkspace /> },
      { path: 'lectures', element: <CourseRoadmapPage /> },
      { path: 'lectures/chapters/:chapterId', element: <ChapterLessonsPage /> },
      { path: 'lectures/slides/:slideId', element: <SlideViewerPage /> },
      { path: 'quiz', element: <QuizChaptersPage /> },
      { path: 'quiz/:chapterId', element: <ChapterQuizPage /> },
      { path: 'quiz-sessions', element: <QuizSessionsPage /> },
    ],
  },
  { path: '*', element: <HomeRedirect /> },
])

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ConfigProvider
      locale={viVN}
      theme={{
        token: {
          colorPrimary: '#b91c1c',
          colorError: '#b91c1c',
          colorText: '#18181b',
          colorTextSecondary: '#57534e',
          colorBorder: '#e7e5e4',
          borderRadius: 8,
          controlHeight: 40,
          fontFamily: "'Be Vietnam Pro', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif",
          fontSize: 14,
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