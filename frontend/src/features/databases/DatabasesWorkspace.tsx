import { useState } from 'react'
import { Link } from 'react-router'
import { DatabaseDesignPreview } from './DatabaseDesignPreview'
import { Icon } from '@/components/queryx/Icon'
import { useWorkspace } from '@/hooks/useWorkspace'
export function DatabasesWorkspace() {
  const { rooms, designs, editRoom } = useWorkspace()
  const [selected, setSelected] = useState('')
  const room = rooms.find((r) => r.id === selected) || rooms[0]
  return (
    <>
      <div className="qx-page-heading">
        <div>
          <div className="qx-breadcrumb">
            <b>IT3290</b>
            <span>/</span>Dữ liệu thực hành
          </div>
          <h1>CSDL & Schema của phòng</h1>
          <p>Quản lý tên schema và ghi chú từ bảng practice_databases.</p>
        </div>
        {room && (
          <button className="qx-btn primary" onClick={() => editRoom(room, 1)}>
            Chỉnh sửa database
          </button>
        )}
      </div>
      {!room ? (
        <div className="qx-panel qx-empty">
          <h3>Chưa có phòng</h3>
          <button className="qx-btn primary" onClick={() => editRoom()}>
            Tạo phòng đầu tiên
          </button>
        </div>
      ) : (
        <div className="qx-db-workspace">
          <aside className="qx-panel">
            <h3>Chọn phòng</h3>
            <div className="qx-database-list">
              {rooms.map((r) => (
                <button
                  key={r.id}
                  className={r.id === room.id ? 'selected' : ''}
                  onClick={() => setSelected(r.id)}
                >
                  <Icon name="database" size={20} />
                  <span>
                    <strong>{r.code}</strong>
                    <small>{r.name}</small>
                  </span>
                </button>
              ))}
            </div>
          </aside>
          <section className="qx-panel">
            <div className="qx-section-line">
              <h2>{room.name}</h2>
              <span className="qx-tag">{room.databases.length} schema</span>
            </div>
            {room.databases.map((d) => (
              <article className="qx-form-section" style={{ marginTop: 16 }} key={d.id}>
                <div className="qx-section-line">
                  <h3>{d.schemaName}</h3>
                  <span className="qx-code-pill">ID {d.id}</span>
                </div>
                <p style={{ whiteSpace: 'pre-wrap' }}>{d.note || 'Chưa có ghi chú.'}</p>
                <DatabaseDesignPreview source={designs[room.id]?.databaseSql[d.schemaName]} />
              </article>
            ))}
            {!room.databases.length && (
              <div className="qx-empty compact">Chưa có database được khai báo.</div>
            )}
            <div className="qx-alert info">
              SQL trong bản thiết kế chỉ được xem trước. Chưa tạo bảng, nạp dữ liệu hoặc kiểm tra cú
              pháp trên PostgreSQL.
            </div>
            <Link className="qx-link" to={`/workspace/rooms/${room.id}`}>
              Xem phòng và câu hỏi →
            </Link>
          </section>
        </div>
      )}
    </>
  )
}
