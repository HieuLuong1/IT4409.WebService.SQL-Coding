import { Link, useParams } from 'react-router'
import { Icon } from '@/components/queryx/Icon'
import { useWorkspace } from '@/hooks/useWorkspace'
import { DatabaseDesignPreview } from '@/features/databases/DatabaseDesignPreview'
import { downloadDesign, modeLabels } from './design'
import { dateLabel } from './model'
import { RoomBadge } from './components/RoomBadge'
import { RoomMissing } from './components/RoomMissing'
import { SubmissionList } from './components/SubmissionList'
import { RoomAttempts } from './components/RoomAttempts'
export function RoomDetail() {
  const { id } = useParams()
  const { rooms, designs, editRoom, saveRoom, removeRoom, refresh } = useWorkspace()
  const room = rooms.find((r) => r.id === id)
  if (!room) return <RoomMissing />
  const design = designs[room.id]
  return (
    <>
      <Link className="qx-back" to="/workspace">
        <Icon name="back" size={15} />
        Danh sách phòng
      </Link>
      <div className="qx-page-heading">
        <div>
          <div className="qx-breadcrumb">
            <b>{room.code}</b>
            <span>/</span>
            {room.visibility === 'private' ? 'Phòng riêng tư' : 'Phòng công khai'}
          </div>
          <h1>{room.name}</h1>
          <p>{room.description || 'Chưa có mô tả.'}</p>
        </div>
        <button className="qx-btn" onClick={() => editRoom(room)}>
          <Icon name="edit" size={16} />
          Chỉnh sửa phòng
        </button>
      </div>
      <section className="qx-panel qx-room-design-summary">
        <div className="qx-panel-heading">
          <h2>Bản thiết kế phòng</h2>
          <button
            className="qx-btn"
            onClick={() => downloadDesign(room.code, { room, design: design || null })}
          >
            Xuất bản thiết kế
          </button>
        </div>
        <dl className="qx-design-summary">
          <div>
            <dt>Loại phòng</dt>
            <dd>{modeLabels[design?.mode || 'unclassified']}</dd>
          </div>
          <div>
            <dt>Chủ đề</dt>
            <dd>{design?.topic || 'Chưa khai báo'}</dd>
          </div>
          <div>
            <dt>Người tạo (khai báo)</dt>
            <dd>{design?.creatorName || 'Chưa khai báo'}</dd>
          </div>
          <div>
            <dt>Thời gian tạo trên máy chủ</dt>
            <dd>{dateLabel(room.createdAt)}</dd>
          </div>
        </dl>
        <p className="qx-muted">
          Loại phòng, chủ đề, người tạo và SQL khởi tạo là bản thiết kế trên máy này, chưa lưu vào
          database chung.
        </p>
      </section>
      <div className="qx-detail-toolbar">
        <RoomBadge room={room} />
        <span>
          <Icon name="clock" size={15} />
          {room.duration ? `${room.duration} phút` : 'Chưa đặt thời lượng'}
        </span>
        <button
          className="qx-btn"
          onClick={() =>
            void saveRoom({ ...room, status: room.status === 'open' ? 'paused' : 'open' })
          }
        >
          {room.status === 'open' ? 'Tạm dừng phòng' : 'Mở phòng'}
        </button>
        <Link className="qx-btn" to={`/workspace/statistics?room=${room.id}`}>
          <Icon name="chart" size={15} />
          Điểm & Hoạt động
        </Link>
        <Link className="qx-btn primary" to={`/workspace/student/${room.id}`}>
          <Icon name="play" size={15} />
          Xem giao diện làm bài
        </Link>
      </div>
      <div className="qx-alert info">
        Lịch cấu hình: {room.startsAt ? dateLabel(room.startsAt) : 'Chưa đặt bắt đầu'} →{' '}
        {room.endsAt ? dateLabel(room.endsAt) : 'Chưa đặt kết thúc'}. Máy chủ kiểm tra lịch và thời
        lượng khi sinh viên tham gia hoặc nộp câu trả lời.
      </div>
      <div className="qx-detail-grid">
        <section className="qx-panel">
          <div className="qx-section-line">
            <h2>
              <Icon name="database" />
              Database của phòng
            </h2>
            <button className="qx-btn" onClick={() => editRoom(room, 1)}>
              Chỉnh sửa
            </button>
          </div>
          {room.databases.map((d) => (
            <div key={d.id}>
              <div className="qx-database-name">{d.schemaName}</div>
              <p className="qx-muted" style={{ whiteSpace: 'pre-wrap' }}>
                {d.note || 'Chưa có ghi chú.'}
              </p>
              <DatabaseDesignPreview source={design?.databaseSql[d.schemaName]} />
            </div>
          ))}
          {!room.databases.length && <div className="qx-empty compact">Chưa khai báo schema.</div>}
          <div className="qx-alert info">
            Đây là thông tin schema đã lưu. Bảng dữ liệu thực hành cần được người phụ trách chuẩn bị
            riêng trong sandbox.
          </div>
        </section>
        <section className="qx-panel">
          <div className="qx-section-line">
            <h2>
              <Icon name="book" />
              Câu hỏi <small>{room.questions.length}</small>
            </h2>
            <button className="qx-btn primary" onClick={() => editRoom(room, 2)}>
              Quản lý câu hỏi
            </button>
          </div>
          <div className="qx-detail-questions">
            {room.questions.map((q) => (
              <div key={q.id}>
                <div className="qx-section-line">
                  <span className="qx-code-pill">CÂU {q.order}</span>
                  <span className="qx-difficulty">
                    {q.points} điểm · {q.unlock ? 'Đã mở' : 'Đang khóa'}
                  </span>
                </div>
                <p>{q.content}</p>
                <details>
                  <summary>Đáp án và kết quả mong đợi</summary>
                  <pre className="qx-sql-block dark">
                    {q.referenceSql || '-- Chưa có SQL đáp án'}
                  </pre>
                  <pre className="qx-sql-block">
                    {q.expectedResult === null
                      ? 'Chưa có kết quả mong đợi'
                      : JSON.stringify(q.expectedResult, null, 2)}
                  </pre>
                </details>
              </div>
            ))}
          </div>
        </section>
      </div>
      <RoomAttempts room={room} />
      <section className="qx-panel qx-submissions">
        <div className="qx-panel-heading">
          <h2>
            <Icon name="exam" />
            Bài nộp đã lưu <small>{room.submissions.length}</small>
          </h2>
          <span className="qx-muted">Lịch sử bài làm trong phòng</span>
        </div>
        <SubmissionList room={room} onGraded={refresh} />
      </section>
      <div className="qx-room-management">
        <span>Phòng đã có lượt làm bài cần được đóng để giữ lại lịch sử.</span>
        <button className="qx-btn danger" onClick={() => removeRoom(room.id)}>
          <Icon name="trash" size={15} />
          Xóa phòng
        </button>
      </div>
    </>
  )
}
