import { useQuery } from '@tanstack/react-query'
import { adminApi } from './api'

/** Các trang admin dùng chung cache: tải lại 1 lần, mọi trang cùng cập nhật. */
export const useAdminStats = () =>
  useQuery({ queryKey: ['admin', 'stats'], queryFn: adminApi.stats, refetchInterval: 60_000 })

export const useAdminRooms = () =>
  useQuery({ queryKey: ['admin', 'rooms'], queryFn: adminApi.rooms, refetchInterval: 30_000 })
