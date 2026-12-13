import { Outlet } from 'react-router'
import { AppShell } from '@/layouts/AppShell'
import './admin.css'

/** Admin: cấp & quản lý tài khoản, theo dõi toàn bộ thông tin (README, đề bài mục 4c). */
const NAVIGATION = [
  { to: '/admin', label: 'Tổng quan', icon: 'grid', end: true },
  { to: '/admin/accounts', label: 'Tài khoản', icon: 'users' },
  { to: '/admin/logs', label: 'Nhật ký hệ thống', icon: 'list' },
]

/** Khung trang quản trị: dùng chung AppShell với không gian giảng dạy (QueryXLayout). */
export function AdminLayout() {
  return (
    <AppShell
      className="qx-admin"
      home="/admin"
      badge="ADMIN"
      sections={[{ label: 'QUẢN TRỊ HỆ THỐNG', items: NAVIGATION }]}
      account={{ fallbackName: 'Quản trị viên', fallbackInitials: 'AD' }}
    >
      <Outlet />
    </AppShell>
  )
}
