import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { Icon } from '@/components/queryx/Icon'
import { adminApi, adminError, formatDate, formatTime, FLAG_THRESHOLD } from './api'
import type { AdminRoom, RoomPhase } from './api'
import { Chip, Meter, PageHeader, PhaseChip, StatCard } from './components'
import { downloadText, toCsv } from './csv'
import { useAdminRooms } from './queries'
import { PHASE_LABELS, roomSchedule } from './rooms'

type Filter = 'all' | RoomPhase

const FILTERS: { value: Filter; label: string }[] = [
  { value: 'all', label: 'Tất cả' },
  { value: 'live', label: 'Đang diễn ra' },
  { value: 'upcoming', label: 'Sắp diễn ra' },
  { value: 'ended', label: 'Đã kết thúc' },
  { value: 'practice', label: 'Luyện tập' },
]

const PHASE_ORDER: Record<RoomPhase, number> = {
  live: 0,
  upcoming: 1,
  practice: 2,
  ended: 3,
  closed: 4,
}

function percent(part: number, whole: number) {
  return whole ? Math.round((part / whole) * 100) : 0
}

function exportSchedule(rooms: AdminRoom[]) {
  downloadText(
    `queryx-lich-thi-${new Date().toISOString().slice(0, 10)}.csv`,
    toCsv(
      [
        'Mã phòng',
        'Tên phòng',
        'Loại',
        'Trạng thái',
        'Bắt đầu',
        'Kết thúc',
        'Thời lượng (phút)',
        'CSDL',
        'Số câu hỏi',
        'Ghi danh',
        'Lượt làm bài',
        'Bài nộp',
        'Lượt bị đánh dấu',
      ],
      rooms.map((room) => [
        room.code,
        room.title,
        room.kind === 'exam' ? 'Phòng thi' : 'Luyện tập',
        PHASE_LABELS[room.phase],
        room.start_time ?? '',
        room.end_time ?? '',
        room.duration?.toString() ?? '',
        room.database_name ?? '',
        String(room.question_count),
        String(room.member_count),
        String(room.attempts),
        String(room.submissions),
        String(room.flagged_attempts),
      ]),
    ),
  )
}

export function SessionsPage() {
  const rooms = useAdminRooms()
  const [filter, setFilter] = useState<Filter>('all')
  const [search, setSearch] = useState('')
  const recentViolations = useQuery({
    queryKey: ['admin', 'violations', 'recent'],
    queryFn: () => adminApi.violations({ limit: 5 }),
  })

  const items = useMemo(() => rooms.data?.items ?? [], [rooms.data])
  const count = (phase: RoomPhase) => items.filter((room) => room.phase === phase).length
  const exams = items.filter((room) => room.kind === 'exam')
  const practice = items.filter((room) => room.kind === 'practice')
  const attempts = items.reduce((sum, room) => sum + room.attempts, 0)
  const inProgress = items.reduce((sum, room) => sum + room.attempts_in_progress, 0)
  const submitted = items.reduce((sum, room) => sum + room.attempts_submitted, 0)
  const flagged = items.reduce((sum, room) => sum + room.flagged_attempts, 0)
  const flaggedRooms = items.filter((room) => room.flagged_attempts > 0)

  const visible = useMemo(() => {
    const needle = search.trim().toLowerCase()
    return items
      .filter((room) => filter === 'all' || room.phase === filter)
      .filter(
        (room) =>
          !needle ||
          room.code.toLowerCase().includes(needle) ||
          room.title.toLowerCase().includes(needle) ||
          (room.database_name ?? '').toLowerCase().includes(needle),
      )
      .sort((a, b) => PHASE_ORDER[a.phase] - PHASE_ORDER[b.phase])
  }, [items, filter, search])

  return (
    <div className="qx-admin-page">
      <PageHeader
        crumbs={[
          { label: 'Cổng quản trị', to: '/admin' },
          { label: 'Điều hành đào tạo & khảo thí' },
          { label: 'Phiên thi & Phòng lab SQL' },
        ]}
        chips={
          <>
            <Chip tone={rooms.isSuccess ? 'green' : 'amber'} dot mono>
              CSDL:{' '}
              {rooms.isSuccess
                ? `ĐỒNG BỘ ${formatTime(new Date(rooms.dataUpdatedAt).toISOString())}`
                : 'ĐANG TẢI'}
            </Chip>
            <Chip tone="red" mono>
              {count('live')} CA ĐANG THI · {items.length} PHÒNG
            </Chip>
          </>
        }
        title="Điều hành phiên thi khảo thí & phòng thực hành SQL toàn trường"
        description="Theo dõi mọi phòng thi và phòng luyện tập: trạng thái theo giờ thi, số lượt làm bài, bài nộp đã chấm và các lượt bị đánh dấu vi phạm. Tạo và chỉnh phòng trong không gian giảng dạy."
        actions={
          <>
            <button
              className="qx-btn"
              disabled={!items.length}
              onClick={() => exportSchedule(items)}
            >
              <Icon name="download" size={15} /> Xuất lịch thi & thống kê (.csv)
            </button>
            <Link className="qx-btn primary" to="/workspace">
              <Icon name="plus" size={15} /> Tạo / chỉnh phòng
            </Link>
          </>
        }
      />

      {rooms.error && (
        <div className="qx-alert error" role="alert">
          <span>{adminError(rooms.error)}</span>
        </div>
      )}
      {rooms.data && !rooms.data.available && (
        <div className="qx-alert info">
          <span>
            CSDL chưa có các bảng phòng thi (<code>practice_rooms</code>,{' '}
            <code>practice_attempts</code>). Chạy <code>backend/sql/setup.sql</code>.
          </span>
        </div>
      )}

      <div className="qx-admin-stats">
        <StatCard
          label="PHÒNG THI"
          value={exams.length}
          unit="phòng"
          icon="calendar"
          footer={[`Đang diễn ra: ${count('live')}`, `Sắp diễn ra: ${count('upcoming')}`]}
        />
        <StatCard
          label="LƯỢT LÀM BÀI"
          value={attempts}
          unit="lượt"
          icon="users"
          tone="blue"
          hint={
            <>
              Đang làm: <b>{inProgress}</b>
            </>
          }
          footer={[
            <Meter key="m" value={percent(submitted, attempts)} tone="blue" />,
            `${submitted} đã nộp (${percent(submitted, attempts)}%)`,
          ]}
        />
        <StatCard
          label="PHÒNG LUYỆN TẬP"
          value={practice.length}
          unit="phòng"
          icon="room"
          tone="green"
          footer={[
            `Đang mở: ${count('practice')}`,
            `${practice.reduce((sum, room) => sum + room.question_count, 0)} câu hỏi`,
          ]}
        />
        <StatCard
          label="VI PHẠM PHÒNG THI"
          value={flagged}
          unit="lượt"
          icon="alert"
          hint={
            flaggedRooms.length
              ? `Tại ${flaggedRooms.map((room) => room.code).join(', ')}`
              : 'Chưa có lượt bị đánh dấu'
          }
          footer={[
            `≥ ${FLAG_THRESHOLD} lần thoát màn hình`,
            <Link key="l" className="qx-link" to="/admin/violations?flagged=1">
              Xử lý ngay →
            </Link>,
          ]}
        />
      </div>

      <div className="qx-sessions-layout">
        <div>
          <section className="qx-panel qx-sessions-toolbar">
            <div className="qx-segmented" role="tablist" aria-label="Lọc theo trạng thái">
              {FILTERS.map((item) => (
                <button
                  key={item.value}
                  role="tab"
                  aria-selected={filter === item.value}
                  className={filter === item.value ? 'active' : ''}
                  onClick={() => setFilter(item.value)}
                >
                  {item.label} (
                  {item.value === 'all' ? items.length : count(item.value as RoomPhase)})
                </button>
              ))}
            </div>
            <div className="qx-search-field">
              <Icon name="search" size={16} />
              <input
                aria-label="Tìm phòng"
                placeholder="Tìm theo mã phòng, tên phòng, CSDL…"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
              />
            </div>
            <span className="qx-sync-note">
              <span className="qx-dot green" /> Tự động đồng bộ: 30s
              <button
                className="qx-icon-btn"
                aria-label="Đồng bộ ngay"
                onClick={() => void rooms.refetch()}
              >
                <Icon name="refresh" size={15} />
              </button>
            </span>
          </section>

          {rooms.isLoading ? (
            <div className="qx-panel qx-empty">Đang tải danh sách phòng…</div>
          ) : visible.length === 0 ? (
            <div className="qx-panel qx-empty">Không có phòng nào khớp bộ lọc.</div>
          ) : (
            visible.map((room) => <RoomCard key={room.id} room={room} />)
          )}
        </div>

        <aside className="qx-sessions-side">
          <section className="qx-panel">
            <h3>
              <Icon name="alert" size={16} /> Vi phạm gần đây
            </h3>
            {recentViolations.data?.items.length ? (
              <ul className="qx-mini-list">
                {recentViolations.data.items.map((item) => (
                  <li key={item.attempt_id}>
                    <div>
                      <strong>{item.full_name ?? item.username}</strong>
                      <small>
                        <code>{item.username}</code> · {item.room_code}
                      </small>
                    </div>
                    <Chip tone={item.violation_count >= FLAG_THRESHOLD ? 'red' : 'amber'}>
                      {item.violation_count} lần
                    </Chip>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="qx-detail-empty">
                {recentViolations.isLoading ? 'Đang tải…' : 'Chưa có lượt vi phạm nào.'}
              </p>
            )}
            <Link className="qx-link" to="/admin/violations">
              Mở nhật ký vi phạm <Icon name="arrow" size={13} />
            </Link>
          </section>
          <section className="qx-panel">
            <h3>
              <Icon name="help" size={16} /> Quy trình phòng thi
            </h3>
            <ul className="qx-legend-list">
              <li>
                <span className="qx-chip-dot red" /> <b>Đang diễn ra</b> — trong khung giờ bắt đầu –
                kết thúc
              </li>
              <li>
                <span className="qx-chip-dot blue" /> <b>Sắp diễn ra</b> — chưa tới giờ bắt đầu
              </li>
              <li>
                <span className="qx-chip-dot grey" /> <b>Đã kết thúc</b> — hệ thống tự đóng khi hết
                giờ
              </li>
              <li>
                <span className="qx-chip-dot green" /> <b>Luyện tập</b> — không giới hạn thời gian
              </li>
            </ul>
            <p className="qx-panel-sub">
              Thí sinh thoát màn hình / trình duyệt bị tính 1 lỗi; đủ {FLAG_THRESHOLD} lỗi bài thi
              tự kết thúc và bị đánh dấu. Bài đã nộp không ai được sửa.
            </p>
          </section>
        </aside>
      </div>
    </div>
  )
}

function RoomCard({ room }: { room: AdminRoom }) {
  const correctRate = percent(room.correct_submissions, room.submissions)
  return (
    <article className={`qx-panel qx-room-session ${room.phase}`}>
      <div className="qx-room-session-head">
        <div>
          <div className="qx-room-session-tags">
            <PhaseChip room={room} />
            <code className="qx-room-code">{room.code}</code>
            <Chip tone={room.visibility === 'private' ? 'amber' : 'grey'}>
              {room.visibility === 'private' ? 'Riêng tư' : 'Công khai'}
            </Chip>
          </div>
          <small className="qx-muted">
            {room.kind === 'exam' ? 'Phòng thi' : 'Phòng luyện tập'} · tạo ngày{' '}
            {formatDate(room.created_at)}
          </small>
          <h3>{room.title}</h3>
          <p>
            <Icon name="clock" size={14} /> {roomSchedule(room)}
          </p>
          <p>
            <Icon name="database" size={14} /> CSDL đề bài:{' '}
            <b>{room.database_name ?? 'chưa gán'}</b> · {room.question_count} câu hỏi
          </p>
        </div>
        <div className={`qx-room-counter ${room.flagged_attempts ? 'alert' : ''}`}>
          <div>
            <strong>
              {room.attempts_in_progress} / {room.attempts}
            </strong>
            <span>đang làm / lượt</span>
            <small>
              {room.member_count > 0 ? `${room.member_count} sinh viên ghi danh` : 'Phòng mở'}
            </small>
          </div>
          <span className="qx-room-counter-icon">
            <Icon name={room.flagged_attempts ? 'alert' : 'monitor'} size={20} />
          </span>
        </div>
      </div>

      {room.violation_attempts > 0 && (
        <div className="qx-room-alert">
          <Icon name="shield" size={18} />
          <div>
            <strong>
              CẢNH BÁO VI PHẠM: {room.flagged_attempts} lượt bị đánh dấu · {room.violation_attempts}{' '}
              lượt có vi phạm
            </strong>
            <span>
              Thí sinh thoát màn hình / trình duyệt trong giờ làm bài. Lượt đủ {FLAG_THRESHOLD} lỗi
              đã bị kết thúc.
            </span>
          </div>
        </div>
      )}

      <div className="qx-room-facts">
        <div>
          <span>TIẾN ĐỘ NỘP BÀI</span>
          <b>
            {room.submissions} bài · {correctRate}% đúng
          </b>
          <Meter value={correctRate} tone="green" />
        </div>
        <div>
          <span>LƯỢT ĐÃ NỘP</span>
          <b>
            {room.attempts_submitted} / {room.attempts}
          </b>
          <Meter value={percent(room.attempts_submitted, room.attempts)} tone="blue" />
        </div>
        <div>
          <span>HOẠT ĐỘNG GẦN NHẤT</span>
          <b>
            {room.last_activity_at
              ? `${formatTime(room.last_activity_at)} ${formatDate(room.last_activity_at)}`
              : 'Chưa có'}
          </b>
        </div>
      </div>

      <div className="qx-room-actions">
        {room.violation_attempts > 0 && (
          <Link className="qx-btn" to={`/admin/violations?room=${room.id}`}>
            <Icon name="list" size={14} /> Xem nhật ký vi phạm
          </Link>
        )}
        <Link className="qx-btn primary" to={`/workspace/rooms/${room.id}`}>
          <Icon name="eye" size={14} /> Vào giám sát phòng
        </Link>
      </div>
    </article>
  )
}
