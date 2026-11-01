import { Link } from 'react-router'
import { Icon } from '@/components/queryx/Icon'

export function RoomMissing() {
  return (
    <div className="qx-panel qx-empty">
      <Icon name="room" size={38} />
      <h2>Không tìm thấy phòng</h2>
      <p>Phòng có thể đã bị xóa hoặc chưa tải được dữ liệu từ máy chủ.</p>
      <Link className="qx-btn primary" to="/workspace">
        Về danh sách phòng
      </Link>
    </div>
  )
}
