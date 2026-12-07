import { useQuery } from '@tanstack/react-query'
import { adminApi } from './api'

/** Tổng quan và trang Tài khoản dùng chung cache số liệu. */
export const useAdminStats = () =>
  useQuery({ queryKey: ['admin', 'stats'], queryFn: adminApi.stats, refetchInterval: 60_000 })
