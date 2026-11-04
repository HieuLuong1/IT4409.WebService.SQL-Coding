import type { Room } from '@/features/rooms/model'

export type WorkspaceEvent = {
  roomId: string | null
  occurredAt: string
} & (
  | { type: 'room_snapshot'; data: Room }
  | { type: 'workspace_ready'; data: null }
  | {
      type: 'room_created' | 'room_updated' | 'room_deleted'
      data: null
    }
  | {
      type: 'attempt_started'
      data: { id: string; userId: string; roomId: string }
    }
  | {
      type: 'submission_created'
      data: { submissionId: string; attemptId: string; questionId: string; userId: string }
    }
  | { type: 'error'; data: { message: string } }
)

export function workspaceSocketPath(roomId?: string): string {
  return roomId ? `/workspace/rooms/${encodeURIComponent(roomId)}/ws` : '/workspace/ws'
}
