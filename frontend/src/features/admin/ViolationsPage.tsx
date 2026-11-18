import { useState } from 'react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { App as AntApp, Table } from 'antd'
import type { TableColumnsType } from 'antd'
import { Link, useSearchParams } from 'react-router'
import { Icon } from '@/components/queryx/Icon'
import {
  adminApi,
  adminError,
  ATTEMPT_STATUS_LABELS,
  FLAG_THRESHOLD,
  formatDate,
  formatTime,
} from './api'
import type { ViolationItem } from './api'
import { Chip, PageHeader, StatCard } from './components'
import { downloadText, toCsv } from './csv'
import { useAdminRooms } from './queries'

const PAGE_SIZE = 20

function ViolationDots({ count }: { count: number }) {
  return (
    <span className="qx-violation-dots" aria-label={`${count} lần vi phạm`}>
      {Array.from({ length: Math.max(FLAG_THRESHOLD, Math.min(count, 6)) }, (_, index) => (
        <span
          key={index}
          className={index < count ? (count >= FLAG_THRESHOLD ? 'red' : 'amber') : ''}
        />
      ))}
      <b>{count}</b>
    </span>
  )
}

export function ViolationsPage() {
  const { message } = AntApp.useApp()
  const rooms = useAdminRooms()
  const [params, setParams] = useSearchParams()
  const roomId = Number(params.get('room')) || undefined
  const flaggedOnly = params.get('flagged') === '1'
  const [page, setPage] = useState(1)
  const [picked, setPicked] = useState<ViolationItem | null>(null)

  const list = useQuery({
    queryKey: ['admin', 'violations', roomId ?? 'all', flaggedOnly, page],
    queryFn: () =>
      adminApi.violations({
        room_id: roomId,
        min_count: flaggedOnly ? FLAG_THRESHOLD : 1,
        offset: (page - 1) * PAGE_SIZE,
        limit: PAGE_SIZE,
      }),
    placeholderData: keepPreviousData,
  })
  const flaggedTotal = useQuery({
    queryKey: ['admin', 'violations', 'flagged-total'],
    queryFn: () => adminApi.violations({ min_count: FLAG_THRESHOLD, limit: 1 }),
  })
  const anyTotal = useQuery({
    queryKey: ['admin', 'violations', 'any-total'],
    queryFn: () => adminApi.violations({ min_count: 1, limit: 1 }),
  })

  const roomItems = rooms.data?.items ?? []
  const roomsWithViolations = roomItems.filter((room) => room.violation_attempts > 0)
  const selectedRoom = roomItems.find((room) => room.id === roomId)
  const selected = list.data?.items.find((item) => item.attempt_id === picked?.attempt_id) ?? null

  function updateParams(changes: Record<string, string | null>) {
    const next = new URLSearchParams(params)
    for (const [key, value] of Object.entries(changes)) {
      if (value === null) next.delete(key)
      else next.set(key, value)
    }
    setParams(next, { replace: true })
    setPage(1)
    setPicked(null)
  }

  async function exportCsv() {
    try {
      const all = await adminApi.violations({
        room_id: roomId,
        min_count: flaggedOnly ? FLAG_THRESHOLD : 1,
        limit: 200,
      })
      downloadText(
        `queryx-vi-pham-${new Date().toISOString().slice(0, 10)}.csv`,
        toCsv(
          [
            'Mã lượt',
            'MSSV',
            'Họ tên',
            'Mã phòng',
            'Phòng',
            'Số lần vi phạm',
            'Trạng thái',
            'Bắt đầu',
            'Kết thúc',
            'Điểm',
          ],
          all.items.map((item) => [
            String(item.attempt_id),
            item.username,
            item.full_name,
            item.room_code,
            item.room_title,
            String(item.violation_count),
            ATTEMPT_STATUS_LABELS[item.status ?? ''] ?? item.status,
            item.start_at,
            item.end_at,
            String(item.total_score ?? 0),
          ]),
        ),
      )
      if (all.total > all.items.length)
        void message.info(`Đã xuất ${all.items.length}/${all.total} bản ghi mới nhất.`)
    } catch (error) {
      void message.error(adminError(error))
    }
  }

  const columns: TableColumnsType<ViolationItem> = [
    {
      title: 'Thời điểm',
      dataIndex: 'start_at',
      width: 130,
      render: (value: string | null) => (
        <span className="qx-time-cell">
          <b>{formatTime(value)}</b>
          <small>{formatDate(value)}</small>
        </span>
      ),
    },
    {
      title: 'Sinh viên / MSSV',
      key: 'student',
      render: (_: unknown, item) => (
        <div>
          <div className="qx-cell-title">{item.full_name ?? item.username}</div>
          <code className="qx-username">{item.username}</code>
        </div>
      ),
    },
    {
      title: 'Phòng thi',
      key: 'room',
      responsive: ['md'],
      render: (_: unknown, item) => (
        <div>
          <code className="qx-room-code">{item.room_code}</code>
          <div className="qx-cell-sub">{item.room_title}</div>
        </div>
      ),
    },
    {
      title: 'Số lần vi phạm',
      dataIndex: 'violation_count',
      width: 150,
      render: (value: number) => <ViolationDots count={value} />,
    },
    {
      title: 'Xử lý',
      key: 'status',
      width: 150,
      render: (_: unknown, item) =>
        item.violation_count >= FLAG_THRESHOLD ? (
          <Chip tone="red">Kết thúc & đánh dấu</Chip>
        ) : (
          <Chip tone="amber">
            {ATTEMPT_STATUS_LABELS[item.status ?? ''] ?? item.status ?? 'Cảnh cáo'}
          </Chip>
        ),
    },
  ]

  return (
    <div className="qx-admin-page">
      <PageHeader
        crumbs={[
          { label: 'Cổng quản trị', to: '/admin' },
          { label: 'Điều hành đào tạo & khảo thí', to: '/admin/sessions' },
          { label: 'Nhật ký vi phạm' },
        ]}
        chips={
          <>
            <Chip tone="red" dot mono>
              NGƯỠNG TỰ KẾT THÚC: {FLAG_THRESHOLD} LẦN THOÁT MÀN HÌNH
            </Chip>
            <Chip mono>BÀI ĐÃ NỘP KHÔNG AI ĐƯỢC SỬA</Chip>
          </>
        }
        title="Nhật ký vi phạm & truy vết lượt thi"
        description="Mỗi lần thí sinh thoát khỏi màn hình hoặc trình duyệt trong giờ thi được tính 1 lỗi vi phạm. Đủ 3 lỗi, hệ thống tự kết thúc bài làm và đánh dấu lượt thi đó."
        actions={
          <button className="qx-btn" onClick={() => void exportCsv()}>
            <Icon name="download" size={15} /> Xuất nhật ký (.csv)
          </button>
        }
      />

      <div className="qx-admin-stats">
        <StatCard
          label="LƯỢT CÓ VI PHẠM"
          value={anyTotal.data?.total ?? '—'}
          unit="lượt"
          icon="alert"
          tone="amber"
          footer={['Từ 1 lần thoát màn hình', 'Toàn hệ thống']}
        />
        <StatCard
          label="BỊ ĐÁNH DẤU"
          value={flaggedTotal.data?.total ?? '—'}
          unit="lượt"
          icon="flag"
          footer={[`≥ ${FLAG_THRESHOLD} lần vi phạm`, 'Bài bị kết thúc']}
        />
        <StatCard
          label="PHÒNG CÓ VI PHẠM"
          value={roomsWithViolations.length}
          unit="phòng"
          icon="room"
          tone="blue"
          hint={
            roomsWithViolations.length
              ? roomsWithViolations.map((room) => room.code).join(', ')
              : 'Chưa có phòng nào'
          }
        />
        <StatCard
          label="PHÒNG ĐANG THI"
          value={roomItems.filter((room) => room.phase === 'live').length}
          unit="ca"
          icon="activity"
          tone="green"
          footer={[
            'Theo dõi trực tiếp',
            <Link key="l" className="qx-link" to="/admin/sessions">
              Phiên thi →
            </Link>,
          ]}
        />
      </div>

      <div className={`qx-violations-layout ${selected ? 'with-detail' : ''}`}>
        <section className="qx-panel">
          <div className="qx-panel-heading">
            <div>
              <h2>
                <Icon name="list" /> Nhật ký lượt thi có vi phạm
              </h2>
              <p className="qx-panel-sub">Nhiều vi phạm nhất xếp trước, sau đó mới nhất</p>
            </div>
          </div>
          <div className="qx-accounts-toolbar">
            <label className="qx-filter-select">
              <Icon name="filter" size={14} />
              <select
                aria-label="Lọc theo phòng"
                value={roomId ?? ''}
                onChange={(event) => updateParams({ room: event.target.value || null })}
              >
                <option value="">Tất cả phòng</option>
                {roomItems.map((room) => (
                  <option key={room.id} value={room.id}>
                    {room.code} — {room.title}
                  </option>
                ))}
              </select>
            </label>
            <div className="qx-segmented" role="tablist" aria-label="Mức vi phạm">
              <button
                role="tab"
                aria-selected={!flaggedOnly}
                className={!flaggedOnly ? 'active' : ''}
                onClick={() => updateParams({ flagged: null })}
              >
                Mọi vi phạm
              </button>
              <button
                role="tab"
                aria-selected={flaggedOnly}
                className={flaggedOnly ? 'active' : ''}
                onClick={() => updateParams({ flagged: '1' })}
              >
                Bị đánh dấu (≥ {FLAG_THRESHOLD})
              </button>
            </div>
            {selectedRoom && (
              <Chip tone="blue">
                Phòng {selectedRoom.code}
                <button
                  className="qx-chip-close"
                  aria-label="Bỏ lọc phòng"
                  onClick={() => updateParams({ room: null })}
                >
                  ×
                </button>
              </Chip>
            )}
          </div>
          {list.error && (
            <div className="qx-alert error" role="alert">
              {adminError(list.error)}
            </div>
          )}
          {list.data && !list.data.available ? (
            <div className="qx-empty compact">
              CSDL chưa có bảng <code>practice_attempts</code>.
            </div>
          ) : (
            <Table<ViolationItem>
              rowKey="attempt_id"
              size="middle"
              columns={columns}
              dataSource={list.data?.items}
              loading={list.isFetching}
              rowClassName={(item) =>
                [
                  item.attempt_id === selected?.attempt_id ? 'qx-row-selected' : '',
                  item.violation_count >= FLAG_THRESHOLD ? 'qx-row-error' : '',
                ].join(' ')
              }
              onRow={(item) => ({
                onClick: () => setPicked(item.attempt_id === selected?.attempt_id ? null : item),
                style: { cursor: 'pointer' },
              })}
              locale={{
                emptyText: flaggedOnly
                  ? 'Chưa có lượt thi nào bị đánh dấu.'
                  : 'Chưa có lượt thi nào vi phạm. Tuyệt vời!',
              }}
              pagination={{
                current: page,
                pageSize: PAGE_SIZE,
                total: list.data?.total ?? 0,
                showSizeChanger: false,
                hideOnSinglePage: true,
                onChange: setPage,
                showTotal: (count, [from, to]) => `${from}–${to} / ${count} lượt`,
              }}
              scroll={{ x: 640 }}
            />
          )}
        </section>

        {selected ? (
          <aside className="qx-panel qx-inspector" aria-label="Chi tiết lượt thi">
            <div className="qx-panel-heading">
              <h2>
                <span className="qx-chip-dot red" /> Chi tiết lượt thi
              </h2>
              <button
                className="qx-icon-btn"
                aria-label="Đóng chi tiết"
                onClick={() => setPicked(null)}
              >
                <Icon name="close" size={15} />
              </button>
            </div>
            <Chip mono>ATTEMPT #{selected.attempt_id}</Chip>
            <dl className="qx-account-fields">
              <div>
                <dt>Sinh viên</dt>
                <dd>{selected.full_name ?? '—'}</dd>
              </div>
              <div>
                <dt>MSSV</dt>
                <dd>{selected.username}</dd>
              </div>
              <div>
                <dt>Phòng</dt>
                <dd>{selected.room_code}</dd>
              </div>
              <div>
                <dt>Điểm</dt>
                <dd>{selected.total_score ?? 0}</dd>
              </div>
              <div>
                <dt>Bắt đầu</dt>
                <dd>
                  {formatTime(selected.start_at)} {formatDate(selected.start_at)}
                </dd>
              </div>
              <div>
                <dt>Kết thúc</dt>
                <dd>
                  {selected.end_at
                    ? `${formatTime(selected.end_at)} ${formatDate(selected.end_at)}`
                    : '—'}
                </dd>
              </div>
            </dl>
            <pre className="qx-record">
              {JSON.stringify(
                {
                  attempt_id: selected.attempt_id,
                  room: { id: selected.room_id, code: selected.room_code },
                  student: { id: selected.user_id, mssv: selected.username },
                  violation_count: selected.violation_count,
                  flagged: selected.violation_count >= FLAG_THRESHOLD,
                  status: selected.status,
                  start_at: selected.start_at,
                  end_at: selected.end_at,
                  total_score: selected.total_score,
                },
                null,
                2,
              )}
            </pre>
            <div className="qx-account-actions">
              <Link
                className="qx-btn"
                to={`/admin/accounts?q=${encodeURIComponent(selected.username)}`}
              >
                <Icon name="user" size={14} /> Hồ sơ sinh viên
              </Link>
              <Link className="qx-btn primary" to={`/workspace/rooms/${selected.room_id}`}>
                <Icon name="eye" size={14} /> Xem bài làm
              </Link>
            </div>
          </aside>
        ) : (
          <aside className="qx-panel qx-rules-card">
            <h3>
              <Icon name="shield" size={16} /> Quy tắc xử lý vi phạm
            </h3>
            <ul>
              <li>
                Thoát khỏi màn hình hoặc trình duyệt trong giờ thi: <b>+1 lỗi</b>, server ghi nhận.
              </li>
              <li>
                Đủ <b>{FLAG_THRESHOLD} lỗi</b>: bài làm tự kết thúc, lượt thi bị đánh dấu (màu đỏ
                trên màn hình giám sát).
              </li>
              <li>
                Thời gian thi và số lần vi phạm do server quản lý, không chỉnh từ trình duyệt.
              </li>
              <li>Câu trả lời đã nộp không ai được sửa, kể cả quản trị viên.</li>
            </ul>
            <p className="qx-panel-sub">Chọn một dòng trong nhật ký để xem chi tiết lượt thi.</p>
          </aside>
        )}
      </div>
    </div>
  )
}
