import { useOutletContext } from 'react-router'
import type { RoomDesign, RoomMode } from '@/features/rooms/design'
import type { Room } from '@/features/rooms/model'
export interface Workspace {
  rooms: Room[]
  designs: Record<string, RoomDesign>
  saveRoom: (room: Room, design?: RoomDesign) => Promise<boolean>
  removeRoom: (id: string) => void
  editRoom: (room?: Room, step?: number, mode?: RoomMode) => void
  notify: (text: string) => void
  refresh: () => Promise<void>
  loading: boolean
  search: string
  student: boolean
}
export const useWorkspace = () => useOutletContext<Workspace>()
