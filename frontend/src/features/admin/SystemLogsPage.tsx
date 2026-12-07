import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useSearchParams } from 'react-router'
import { QuizSessionsPage } from '@/features/review/QuizSessionsPage'
import { Input, Select, Table, Tag } from 'antd'
import type { TableColumnsType } from 'antd'
import { Icon } from '@/components/queryx/Icon'
import { adminApi, adminError } from './api'
import type { SystemLogEntry } from './api'
import { PageHeader, RealtimeSummary } from './components'

const PAGE_SIZE = 50
const LEVEL_OPTIONS = [
  { value: '', label: 'Tất cả mức độ' },
  { value: 'DEBUG', label: 'Debug' },
  { value: 'INFO', label: 'Thông tin' },
  { value: 'WARNING', label: 'Cảnh báo' },
  { value: 'ERROR', label: 'Lỗi' },
  { value: 'CRITICAL', label: 'Nghiêm trọng' },
]
const LEVEL_COLORS: Record<SystemLogEntry['level'], string> = {
  DEBUG: 'default',
  INFO: 'blue',
  WARNING: 'orange',
  ERROR: 'red',
  CRITICAL: 'magenta',
}

function timeText(value: string): string {
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString('vi-VN')
}

function sourceLabel(item: SystemLogEntry): string {
  if (item.event) return item.event
  if (item.logger === 'uvicorn.access') return 'Yêu cầu HTTP'
  if (item.logger === 'uvicorn.error') return 'Máy chủ ASGI'
  return item.logger
}

function loggerLabel(logger: string): string {
  if (logger === 'uvicorn.access') return 'uvicorn.access'
  if (logger === 'uvicorn.error') return 'uvicorn.error'
  return logger
}

function detailText(details: Record<string, unknown>): string {
  return Object.entries(details)
    .filter(([key]) => key !== 'event')
    .map(([key, value]) => `${key}: ${Array.isArray(value) ? value.join(', ') : String(value)}`)
    .join(' · ')
}

type Tab = 'system' | 'quiz'

/** Nhật ký hệ thống: kết nối WebSocket, log backend và log ôn tập trắc nghiệm (như trang
 *  "Log ôn tập" của không gian giảng dạy). */
export function SystemLogsPage() {
  const [params, setParams] = useSearchParams()
  const tab: Tab = params.get('tab') === 'quiz' ? 'quiz' : 'system'
  const realtime = useQuery({
    queryKey: ['admin', 'realtime'],
    queryFn: adminApi.realtime,
    refetchInterval: 15_000,
  })

  return (
    <div className="qx-admin-page">
      <PageHeader
        title="Nhật ký hệ thống"
        help={
          <ul>
            <li>
              <b>WebSocket</b>: kết nối realtime, làm mới mỗi 15 giây.
            </li>
            <li>
              <b>Log hệ thống</b>: đăng nhập, thao tác quản trị, gửi email, lỗi.
            </li>
            <li>
              <b>Log ôn tập</b>: phiên ôn tập của sinh viên.
            </li>
          </ul>
        }
        description="WebSocket, log hệ thống và log ôn tập."
      />

      <section className="qx-panel">
        <div className="qx-panel-heading">
          <h2>WebSocket</h2>
          <button
            className="qx-btn"
            disabled={realtime.isFetching}
            onClick={() => void realtime.refetch()}
          >
            <Icon name="refresh" size={15} /> Làm mới
          </button>
        </div>
        {realtime.error ? (
          <div className="qx-alert error" role="alert">
            {adminError(realtime.error)}
          </div>
        ) : (
          <RealtimeSummary info={realtime.data} loading={realtime.isLoading} />
        )}
      </section>

      <div className="qx-segmented qx-log-tabs" role="tablist" aria-label="Loại nhật ký">
        {(
          [
            ['system', 'Log hệ thống'],
            ['quiz', 'Log ôn tập'],
          ] as const
        ).map(([value, label]) => (
          <button
            key={value}
            role="tab"
            aria-selected={tab === value}
            className={tab === value ? 'active' : ''}
            onClick={() => setParams(value === 'quiz' ? { tab: 'quiz' } : {}, { replace: true })}
          >
            {label}
          </button>
        ))}
      </div>

      {tab === 'quiz' ? <QuizSessionsPage /> : <SystemLogTab />}
    </div>
  )
}

function SystemLogTab() {
  const [level, setLevel] = useState('')
  const [search, setSearch] = useState('')
  const [page, setPage] = useState(1)
  const query = useQuery({
    queryKey: ['admin', 'logs', level, search, page],
    queryFn: () =>
      adminApi.logs({
        level: level || undefined,
        q: search.trim() || undefined,
        limit: PAGE_SIZE,
        offset: (page - 1) * PAGE_SIZE,
      }),
    refetchInterval: 30_000,
  })

  const columns: TableColumnsType<SystemLogEntry> = [
    {
      title: 'Thời gian',
      dataIndex: 'timestamp',
      width: 175,
      render: (value: string) => <span className="qx-log-time">{timeText(value)}</span>,
    },
    {
      title: 'Mức độ',
      dataIndex: 'level',
      width: 110,
      render: (value: SystemLogEntry['level']) => <Tag color={LEVEL_COLORS[value]}>{value}</Tag>,
    },
    {
      title: 'Sự kiện / nguồn',
      width: 210,
      render: (_: unknown, item) => (
        <div className="qx-log-source">
          <div className="qx-cell-title">{sourceLabel(item)}</div>
          {item.event && <div className="qx-cell-sub">{loggerLabel(item.logger)}</div>}
        </div>
      ),
    },
    {
      title: 'Nội dung',
      dataIndex: 'message',
      render: (value: string, item) => (
        <div className="qx-log-message">
          <div>{value}</div>
          {Object.keys(item.details).length > 0 && <small>{detailText(item.details)}</small>}
          {item.exception && <pre>{item.exception}</pre>}
        </div>
      ),
    },
  ]

  const data = query.data
  return (
    <>
      <section className="qx-panel">
        <div className="qx-admin-toolbar qx-log-toolbar">
          <Select
            value={level}
            onChange={(value) => {
              setLevel(value)
              setPage(1)
            }}
            options={LEVEL_OPTIONS}
            className="qx-log-level-select"
            style={{ width: 220, flex: '0 0 220px' }}
            aria-label="Lọc theo mức độ log"
          />
          <Input
            allowClear
            value={search}
            onChange={(event) => {
              setSearch(event.target.value)
              setPage(1)
            }}
            placeholder="Tìm sự kiện, nội dung hoặc tài khoản…"
            prefix={<Icon name="search" size={15} />}
            style={{ maxWidth: 360 }}
          />
          <span className="qx-cell-sub">{data?.total ?? 0} bản ghi phù hợp</span>
          <button
            className="qx-btn"
            disabled={query.isFetching}
            onClick={() => void query.refetch()}
          >
            <Icon name="refresh" size={15} /> {query.isFetching ? 'Đang tải…' : 'Làm mới'}
          </button>
        </div>

        {query.error && (
          <div className="qx-alert error" role="alert">
            {adminError(query.error)}
          </div>
        )}
        {data && !data.available && (
          <div className="qx-alert info" role="status">
            Chưa có file nhật ký. Log sẽ được ghi từ thời điểm backend triển khai phiên bản này.
          </div>
        )}
        <Table<SystemLogEntry>
          rowKey={(item, index) => `${item.timestamp}-${index}`}
          size="middle"
          columns={columns}
          dataSource={data?.items ?? []}
          loading={query.isLoading || query.isFetching}
          scroll={{ x: 950 }}
          pagination={{
            current: page,
            pageSize: PAGE_SIZE,
            total: data?.total ?? 0,
            showSizeChanger: false,
            hideOnSinglePage: true,
            onChange: setPage,
          }}
          locale={{
            emptyText:
              search || level ? 'Không có log phù hợp bộ lọc.' : 'Chưa có nhật ký hệ thống.',
          }}
        />
      </section>
      <p className="qx-log-retention-note">
        Lưu trong file backend, tối đa 5 file × 5 MB. Không ghi mật khẩu hay token.
      </p>
    </>
  )
}
