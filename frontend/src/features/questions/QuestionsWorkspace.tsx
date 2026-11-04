import { useState } from 'react'
import { Link } from 'react-router'
import { Icon } from '@/components/queryx/Icon'
import { useWorkspace } from '@/hooks/useWorkspace'
export function QuestionsWorkspace() {
  const { rooms, editRoom } = useWorkspace()
  const [search, setSearch] = useState('')
  const [roomFilter, setRoomFilter] = useState('all')
  const [selected, setSelected] = useState('')
  const all = rooms.flatMap((room) => room.questions.map((question) => ({ room, question })))
  const filtered = all.filter(
    ({ room, question }) =>
      (roomFilter === 'all' || room.id === roomFilter) &&
      question.content.toLowerCase().includes(search.toLowerCase()),
  )
  const current = filtered.find((i) => i.question.id === selected) || filtered[0]
  return (
    <>
      <div className="qx-page-heading">
        <div>
          <div className="qx-breadcrumb">
            <b>IT3290</b>
            <span>/</span>Nội dung giảng dạy
          </div>
          <h1>Ngân hàng câu hỏi SQL</h1>
          <p>Nội dung, thứ tự, SQL đáp án và kết quả mong đợi đã lưu trong PostgreSQL.</p>
        </div>
        <button
          className="qx-btn primary"
          onClick={() => {
            const room = rooms.find((r) => r.id === roomFilter) || rooms[0]
            editRoom(room, room ? 2 : 0)
          }}
        >
          <Icon name="plus" size={16} />
          Soạn câu hỏi
        </button>
      </div>
      <div className="qx-filters">
        <div className="qx-search-field">
          <Icon name="search" size={16} />
          <input
            aria-label="Tìm câu hỏi"
            placeholder="Tìm nội dung câu hỏi…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <select
          aria-label="Lọc câu hỏi theo phòng"
          value={roomFilter}
          onChange={(e) => setRoomFilter(e.target.value)}
        >
          <option value="all">Tất cả phòng ({all.length} câu)</option>
          {rooms.map((r) => (
            <option key={r.id} value={r.id}>
              {r.name}
            </option>
          ))}
        </select>
      </div>
      {!current ? (
        <div className="qx-panel qx-empty">Chưa có câu hỏi phù hợp.</div>
      ) : (
        <div className="qx-bank-grid">
          <aside className="qx-panel qx-question-list">
            <div className="qx-list-heading">
              Danh sách câu hỏi <small>{filtered.length} câu</small>
            </div>
            {filtered.map(({ room, question }) => (
              <button
                key={question.id}
                className={current.question.id === question.id ? 'active' : ''}
                onClick={() => setSelected(question.id)}
              >
                <div>
                  <code>CÂU {question.order}</code>
                  <span className="qx-difficulty">{question.points} điểm</span>
                </div>
                <strong>{question.content}</strong>
                <small>
                  {room.code} · {question.unlock ? 'Đã mở khóa' : 'Đang khóa'}
                </small>
              </button>
            ))}
          </aside>
          <section className="qx-panel">
            <div className="qx-section-line">
              <span className="qx-code-pill">{current.room.code}</span>
              <button className="qx-btn" onClick={() => editRoom(current.room, 2)}>
                Chỉnh sửa bộ câu hỏi
              </button>
            </div>
            <div className="qx-problem-description">{current.question.content}</div>
            <h4>SQL tham chiếu của giảng viên</h4>
            <pre className="qx-sql-block dark large">
              {current.question.referenceSql || '-- Chưa có đáp án'}
            </pre>
            <h4>Kết quả mong đợi đã lưu</h4>
            <pre className="qx-sql-block">
              {current.question.expectedResult === null
                ? 'Chưa có kết quả mong đợi'
                : JSON.stringify(current.question.expectedResult, null, 2)}
            </pre>
            <Link className="qx-btn" to={`/workspace/rooms/${current.room.id}`}>
              Mở phòng chứa câu hỏi →
            </Link>
          </section>
        </div>
      )}
    </>
  )
}
