import { useEffect, useMemo, useState } from 'react'
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { App as AntApp, Table } from 'antd'
import type { TableColumnsType } from 'antd'
import { Icon } from '@/components/queryx/Icon'
import { initials } from '@/features/auth/session'
import type { Role } from '@/features/auth/session'
import { AccountFormModal } from './AccountFormModal'
import type { SkippedRows } from './BulkCreateForm'
import { BulkResultModal } from './BulkResultModal'
import {
  adminApi,
  adminError,
  ATTEMPT_STATUS_LABELS,
  FLAG_THRESHOLD,
  formatDate,
  GENDER_LABELS,
} from './api'
import type { AccountUpdateInput, AccountUser, Gender } from './api'
import { Chip, PageHeader, RoleBadge } from './components'
import { useAdminStats } from './queries'

const PAGE_SIZE = 20
const ROLE_FILTERS: { value: Role | 'all'; label: string }[] = [
  { value: 'all', label: 'Tất cả' },
  { value: 'student', label: 'Sinh viên' },
  { value: 'teacher', label: 'Giảng viên' },
  { value: 'admin', label: 'Quản trị' },
]

function useDebounced<T>(value: T, delay = 350): T {
  const [debounced, setDebounced] = useState(value)
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), delay)
    return () => clearTimeout(timer)
  }, [value, delay])
  return debounced
}

export function AccountsPage() {
  const { message, modal } = AntApp.useApp()
  const queryClient = useQueryClient()
  const stats = useAdminStats()
  const [role, setRole] = useState<Role | 'all'>('all')
  const [search, setSearch] = useState('')
  const query = useDebounced(search.trim())
  const [page, setPage] = useState(1)
  const [picked, setPicked] = useState<AccountUser | null>(null)
  const [formOpen, setFormOpen] = useState<'create' | 'edit' | null>(null)
  const [bulkResult, setBulkResult] = useState<{
    accounts: AccountUser[]
    skipped: SkippedRows
  } | null>(null)

  const list = useQuery({
    queryKey: ['admin', 'users', role, query, page],
    queryFn: () =>
      adminApi.list({
        role: role === 'all' ? undefined : role,
        q: query || undefined,
        offset: (page - 1) * PAGE_SIZE,
        limit: PAGE_SIZE,
      }),
    placeholderData: keepPreviousData,
  })
  // Ưu tiên bản mới nhất trong danh sách; tài khoản vừa tạo có thể nằm ở trang khác.
  const selected = list.data?.items.find((user) => user.id === picked?.id) ?? picked

  const invalidate = () => queryClient.invalidateQueries({ queryKey: ['admin'] })
  const create = useMutation({
    mutationFn: adminApi.create,
    onSuccess: (account) => {
      void invalidate()
      setPicked(account)
      void message.success(`Đã tạo ${account.username}, mật khẩu đã gửi tới ${account.email}.`, 6)
    },
  })
  const update = useMutation({
    mutationFn: ({ id, input }: { id: number; input: AccountUpdateInput }) =>
      adminApi.update(id, input),
    onSuccess: (account) => {
      void invalidate()
      setPicked(account)
      void message.success('Đã cập nhật hồ sơ.')
    },
  })

  function confirmReset(account: AccountUser) {
    if (!account.email) {
      modal.warning({
        centered: true,
        title: `${account.username} chưa có email`,
        content: 'Thêm email trong "Sửa hồ sơ" trước.',
        okText: 'Đã hiểu',
      })
      return
    }
    modal.confirm({
      centered: true,
      title: `Cấp lại mật khẩu cho ${account.username}?`,
      content: `Mật khẩu mới sẽ được gửi tới ${account.email}.`,
      okText: 'Cấp lại',
      cancelText: 'Huỷ',
      okButtonProps: { danger: true },
      onOk: async () => {
        try {
          await adminApi.resetPassword(account.id)
          void message.success(`Đã gửi mật khẩu mới tới ${account.email}.`, 6)
        } catch (error) {
          void message.error(adminError(error))
          throw error
        }
      },
    })
  }

  const columns = useMemo<TableColumnsType<AccountUser>>(
    () => [
      {
        title: 'Tên đăng nhập',
        dataIndex: 'username',
        width: 160,
        render: (username: string) => <code className="qx-username">{username}</code>,
      },
      {
        title: 'Họ và tên',
        dataIndex: 'full_name',
        render: (_: unknown, user) => (
          <div className="qx-user-cell">
            <span className={`qx-avatar small ${user.role ?? ''}`}>{initials(user)}</span>
            <span>{user.full_name ?? <i className="qx-muted">Không có hồ sơ</i>}</span>
          </div>
        ),
      },
      {
        title: 'Vai trò',
        dataIndex: 'role',
        width: 120,
        render: (value: Role | null) => <RoleBadge role={value} />,
      },
      {
        title: 'Email',
        dataIndex: 'email',
        responsive: ['md'],
        render: (value: string | null | undefined) =>
          value ? <span className="qx-break">{value}</span> : <span className="qx-muted">—</span>,
      },
      {
        title: 'Ngành / Mã giảng viên',
        key: 'profile',
        responsive: ['lg'],
        render: (_: unknown, user) => user.major ?? user.identity_id ?? '—',
      },
      {
        title: 'Ngày cấp',
        dataIndex: 'created_at',
        width: 110,
        responsive: ['md'],
        render: (value: string | null) => formatDate(value),
      },
    ],
    [],
  )

  const counts = stats.data?.by_role

  return (
    <div className="qx-admin-page">
      <PageHeader
        title="Tài khoản"
        help={
          <ul>
            <li>Sinh viên: tên đăng nhập và email sinh từ MSSV + họ tên.</li>
            <li>Mật khẩu gửi thẳng tới email người dùng, Admin không xem được.</li>
            <li>Không xoá tài khoản để giữ lịch sử thi.</li>
          </ul>
        }
        description="Cấp và quản lý tài khoản."
        actions={
          <button className="qx-btn primary" onClick={() => setFormOpen('create')}>
            <Icon name="plus" size={15} /> Tạo tài khoản
          </button>
        }
      />

      <div className={`qx-accounts-grid ${selected ? 'with-detail' : ''}`}>
        <section className="qx-panel">
          <div className="qx-admin-toolbar">
            <div className="qx-segmented" role="tablist" aria-label="Lọc theo vai trò">
              {ROLE_FILTERS.map((filter) => (
                <button
                  key={filter.value}
                  role="tab"
                  aria-selected={role === filter.value}
                  className={role === filter.value ? 'active' : ''}
                  onClick={() => {
                    setRole(filter.value)
                    setPage(1)
                  }}
                >
                  {filter.label}
                  {counts &&
                    ` (${filter.value === 'all' ? stats.data?.total : counts[filter.value]})`}
                </button>
              ))}
            </div>
            <div className="qx-search-field">
              <Icon name="search" size={16} />
              <input
                aria-label="Tìm tài khoản"
                placeholder="Tìm theo tên đăng nhập, họ tên hoặc email…"
                value={search}
                onChange={(event) => {
                  setSearch(event.target.value)
                  setPage(1)
                }}
              />
            </div>
          </div>
          {list.error && (
            <div className="qx-alert error" role="alert">
              {adminError(list.error)}
            </div>
          )}
          <Table<AccountUser>
            rowKey="id"
            size="middle"
            columns={columns}
            dataSource={list.data?.items}
            loading={list.isFetching}
            rowClassName={(user) => (user.id === selected?.id ? 'qx-row-selected' : '')}
            onRow={(user) => ({
              onClick: () => setPicked(user.id === selected?.id ? null : user),
              style: { cursor: 'pointer' },
            })}
            locale={{
              emptyText: query ? `Không có tài khoản khớp “${query}”` : 'Chưa có tài khoản',
            }}
            pagination={{
              current: page,
              pageSize: PAGE_SIZE,
              total: list.data?.total ?? 0,
              showSizeChanger: false,
              hideOnSinglePage: true,
              onChange: setPage,
            }}
            scroll={{ x: 620 }}
          />
        </section>

        {selected && (
          <AccountDetail
            account={selected}
            onClose={() => setPicked(null)}
            onEdit={() => setFormOpen('edit')}
            onReset={() => confirmReset(selected)}
          />
        )}
      </div>

      <AccountFormModal
        open={formOpen !== null}
        account={formOpen === 'edit' ? selected : null}
        defaultRole={role === 'all' ? 'student' : role}
        onCreate={(input) => create.mutateAsync(input)}
        onUpdate={(id, input) => update.mutateAsync({ id, input })}
        onBulkCreated={(accounts, skipped) => {
          void invalidate()
          setFormOpen(null)
          setPicked(null)
          setBulkResult({ accounts, skipped })
        }}
        onClose={() => setFormOpen(null)}
      />
      <BulkResultModal
        accounts={bulkResult?.accounts ?? null}
        skipped={bulkResult?.skipped ?? []}
        onClose={() => setBulkResult(null)}
      />
    </div>
  )
}

function AccountDetail({
  account,
  onClose,
  onEdit,
  onReset,
}: {
  account: AccountUser
  onClose: () => void
  onEdit: () => void
  onReset: () => void
}) {
  // Lượt làm bài chỉ có ý nghĩa với sinh viên
  const activity = useQuery({
    queryKey: ['admin', 'activity', account.id],
    queryFn: () => adminApi.activity(account.id),
    enabled: account.role === 'student',
  })
  // Email dài: chiếm cả hàng để không bị ngắt giữa tên miền
  const fields: [string, string, boolean?][] = [
    ['Tên đăng nhập', account.username],
    ['Ngày cấp', formatDate(account.created_at, true)],
    ['Email', account.email ?? '—', true],
  ]
  if (account.role === 'student') fields.push(['Ngành học', account.major ?? '—'])
  if (account.role === 'teacher') {
    fields.push(['Mã giảng viên / CCCD', account.identity_id ?? '—'])
    fields.push([
      'Giới tính',
      account.gender ? (GENDER_LABELS[account.gender as Gender] ?? account.gender) : '—',
    ])
  }
  const attempts = activity.data?.attempts ?? []
  return (
    <aside className="qx-panel qx-account-detail" aria-label="Chi tiết tài khoản">
      <div className="qx-account-identity">
        <span className={`qx-avatar large ${account.role ?? ''}`}>{initials(account)}</span>
        <div>
          <strong>{account.full_name ?? account.username}</strong>
          <RoleBadge role={account.role} />
        </div>
        <button className="qx-icon-btn" aria-label="Đóng chi tiết" onClick={onClose}>
          <Icon name="close" size={15} />
        </button>
      </div>
      <dl className="qx-account-fields">
        {fields.map(([label, value, wide]) => (
          <div key={label} className={wide ? 'wide' : undefined}>
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      {account.role === 'student' && (
        <>
          <h3 className="qx-detail-title">Lượt làm bài gần đây</h3>
          {activity.isLoading ? (
            <p className="qx-detail-empty">Đang tải…</p>
          ) : attempts.length === 0 ? (
            <p className="qx-detail-empty">Chưa có lượt làm bài.</p>
          ) : (
            <ul className="qx-admin-list compact">
              {attempts.map((attempt) => (
                <li key={attempt.attempt_id}>
                  <div>
                    <strong>{attempt.room_title}</strong>
                    <small>
                      {formatDate(attempt.start_at, true)} ·{' '}
                      {ATTEMPT_STATUS_LABELS[attempt.status ?? ''] ?? attempt.status ?? '—'} ·{' '}
                      {attempt.total_score ?? 0} điểm
                    </small>
                  </div>
                  {attempt.violation_count > 0 && (
                    <Chip tone={attempt.violation_count >= FLAG_THRESHOLD ? 'red' : 'amber'}>
                      {attempt.violation_count} vi phạm
                    </Chip>
                  )}
                </li>
              ))}
            </ul>
          )}
        </>
      )}
      <div className="qx-account-actions">
        <button className="qx-btn" onClick={onEdit}>
          <Icon name="edit" size={14} /> Sửa hồ sơ
        </button>
        <button className="qx-btn danger" onClick={onReset}>
          <Icon name="key" size={14} /> Cấp lại mật khẩu
        </button>
      </div>
    </aside>
  )
}
