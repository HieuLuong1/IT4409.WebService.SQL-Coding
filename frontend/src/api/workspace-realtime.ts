import type { Room } from '@/features/rooms/model'

export interface RoomPresence {
  roomId: string
  onlineUserIds: string[]
  connections: number
  studentLimit: number
}

export type WorkspaceEvent = {
  roomId: string | null
  occurredAt: string
} & (
  | { type: 'room_snapshot'; data: Room }
  | { type: 'presence_changed'; data: RoomPresence }
  | { type: 'workspace_ready' | 'catalog_changed'; data: null }
  | {
      type:
        | 'room_created'
        | 'room_updated'
        | 'room_deleted'
        | 'attempt_started'
        | 'submission_created'
        | 'submission_graded'
        | 'attempt_finished'
      data: unknown
    }
  | { type: 'error'; data: { message: string } }
)

export function workspaceSocketPath(roomId?: string): string {
  return roomId ? `/workspace/rooms/${encodeURIComponent(roomId)}/ws` : '/workspace/ws'
}
