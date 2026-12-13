import { createBrowserRouter, Navigate } from 'react-router'
import { App } from '@/app/App'
import { RoomContentWorkspace } from '@/features/content/RoomContentWorkspace'
import { RoomDetail } from '@/features/rooms/RoomDetail'
import { RoomsWorkspace } from '@/features/rooms/RoomsWorkspace'
import { StudentWorkspace } from '@/features/practice/StudentWorkspace'
import { LecturesEntry, QuizEntry } from '@/features/review/RoleEntries'
import { SlideViewerPage } from '@/features/review/SlideViewerPage'
import { ChapterQuizPage } from '@/features/review/ChapterQuizPage'
import { QuizSessionsPage } from '@/features/review/QuizSessionsPage'
import { LoginPage } from '@/features/auth/LoginPage'
import { HomeRedirect, RequireAuth, RequireTeacher } from '@/features/auth/RequireAuth'
import { StatisticsPage } from '@/features/statistics/StatisticsPage'
import { AdminLayout } from '@/features/admin/AdminLayout'
import { AdminDashboard } from '@/features/admin/AdminDashboard'
import { AccountsPage } from '@/features/admin/AccountsPage'
import { SystemLogsPage } from '@/features/admin/SystemLogsPage'

// Khai báo route ở đây; mỗi trang nằm trong src/features/<module>/
export const router = createBrowserRouter([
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
      { path: 'logs', element: <SystemLogsPage /> },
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
        path: 'rooms/:id/statistics',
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
      { path: 'lectures', element: <LecturesEntry /> },
      {
        path: 'lectures/chapters/:chapterId',
        element: <Navigate to="/workspace/lectures" replace />,
      },
      { path: 'lectures/slides/:slideId', element: <SlideViewerPage /> },
      { path: 'quiz', element: <QuizEntry /> },
      { path: 'quiz/:chapterId', element: <ChapterQuizPage /> },
      { path: 'quiz-sessions', element: <QuizSessionsPage /> },
    ],
  },
  { path: '*', element: <HomeRedirect /> },
])
