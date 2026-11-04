import type { Room } from '../model'
import { statusLabels } from '../model'

export function RoomBadge({ room }: { room: Room }) {
  return (
    <span className={`qx-status ${room.status}`}>
      <span className="qx-dot" />
      {statusLabels[room.status]}
    </span>
  )
}
