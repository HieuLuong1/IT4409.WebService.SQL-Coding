import type { Room } from '@/features/workspace/types'
import { statusLabels } from '@/features/workspace/helpers'

export function RoomBadge({ room }: { room: Room }) {
  return (
    <span className={`qx-status ${room.status}`}>
      <span className="qx-dot" />
      {statusLabels[room.status]}
    </span>
  )
}
