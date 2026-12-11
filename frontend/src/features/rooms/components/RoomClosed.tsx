import type { ReactNode } from 'react'
import { Link } from 'react-router'
import { Icon } from '@/components/queryx/Icon'
import { roomClosedMessage } from '@/features/workspace/helpers'

export function RoomClosed({ children }: { children?: ReactNode }) {
  return (
    <div className="qx-panel qx-empty">
      <Icon name="lock" size={38} />
      <h2 aria-live="polite">{roomClosedMessage}</h2>
      {children}
      <Link className="qx-btn primary" to="/workspace">
        Về danh sách phòng
      </Link>
    </div>
  )
}
