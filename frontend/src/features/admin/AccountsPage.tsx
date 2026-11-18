import { useEffect, useMemo, useState } from 'react'
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { App as AntApp, Modal, Table } from 'antd'
import type { TableColumnsType } from 'antd'
import { Link, useSearchParams } from 'react-router'
import { Icon } from '@/components/queryx/Icon'
import { initials, ROLE_LABELS } from '@/features/auth/session'
import type { Role } from '@/features/auth/session'
import { AccountFormModal } from './AccountFormModal'
import {
  adminApi,
  adminError,
  ATTEMPT_STATUS_LABELS,
  formatDate,
  GENDER_LABELS,
  FLAG_THRESHOLD,
} from './api'
import type { AccountCreated, AccountUpdateInput, AccountUser, Gender } from './api'
import { Chip, PageHeader, PasswordModal, RoleBadge, StatCard } from './components'
import { downloadText, toCsv } from './csv'
import { permissionsOf } from './permissions'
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

function downloadCredentials(accounts: AccountCreated[]) {
  downloadText(
    `queryx-mat-khau-${new Date().toISOString().slice(0, 10)}.csv`,
    toCsv(
      ['username', 'role', 'full_name', 'initial_password'],
      accounts.map((a) => [a.username, a.role, a.full_name, a.initial_password]),
    ),
  )
}

export function AccountsPage() {
  const { message, modal } = AntApp.useApp()
  const queryClient = useQueryClient()
  const [params, setParams] = useSearchParams()
  const roleParam = params.get('role')
  const role = (['admin', 'teacher', 'student'] as const).find((r) => r === roleParam)
  const urlQuery = params.get('q') ?? ''
  const [search, setSearch] = useState(urlQuery)
  const [lastUrlQuery, setLastUrlQuery] = useState(urlQuery)
  const [page, setPage] = useState(1)
  // Ô tìm kiếm Ctrl+K ở topbar đổi ?q= khi trang đang mở -> đồng bộ lại ô tìm kiếm
  if (urlQuery !== lastUrlQuery) {
    setLastUrlQuery(urlQuery)
    setSearch(urlQuery)
    setPage(1)
  }
  const query = useDebounced(search.trim())
  const [picked, setPicked] = useState<AccountUser | null>(null)
  const [selectedKeys, setSelectedKeys] = useState<number[]>([])
  const [formOpen, setFormOpen] = useState<'create' | 'edit' | null>(null)
  const [revealed, setRevealed] = useState<{ account: AccountCreated; title: string } | null>(null)
  const [batchResult, setBatchResult] = useState<{ ok: AccountCreated[]; failed: string[] } | null>(
    null,
  )

  const stats = useAdminStats()
  const list = useQuery({
    queryKey: ['admin', 'users', role ?? 'all', query, page],
    queryFn: () =>
      adminApi.list({
        role,
        q: query || undefined,
        offset: (page - 1) * PAGE_SIZE,
        limit: PAGE_SIZE,
      }),
    placeholderData: keepPreviousData,
  })
  // Ưu tiên bản mới nhất trong danh sách; tài khoản vừa tạo có thể nằm ở trang khác.
  const selected = list.data?.items.find((user) => user.id === picked?.id) ?? picked
  const selectedId = selected?.id ?? null

  const invalidate = () => queryClient.invalidateQueries({ queryKey: ['admin'] })
  const create = useMutation({
    mutationFn: adminApi.create,
    onSuccess: (account) => {
      void invalidate()
      setPicked(account)
      setRevealed({ account, title: 'Đã tạo tài khoản' })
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

  function setRole(value: Role | 'all') {
    const next = new URLSearchParams(params)
    if (value === 'all') next.delete('role')
    else next.set('role', value)
    setParams(next, { replace: true })
    setPage(1)
    setSelectedKeys([])
  }

  function confirmReset(account: AccountUser) {
    modal.confirm({
      centered: true,
      title: `Cấp lại mật khẩu cho ${account.username}?`,
      content:
        'Mật khẩu hiện tại sẽ hết hiệu lực ngay. Hệ thống sinh mật khẩu tạm mới và chỉ hiển thị một lần.',
      okText: 'Cấp lại mật khẩu',
      cancelText: 'Huỷ',
      okButtonProps: { danger: true },
      onOk: async () => {
        try {
          const result = await adminApi.resetPassword(account.id)
          setRevealed({ account: result, title: 'Đã cấp lại mật khẩu' })
        } catch (error) {
          void message.error(adminError(error))
          throw error
        }
      },
    })
  }

  function confirmBatchReset() {
    const targets = (list.data?.items ?? []).filter((user) => selectedKeys.includes(user.id))
    modal.confirm({
      centered: true,
      title: `Cấp lại mật khẩu cho ${targets.length} tài khoản?`,
      content:
        'Mật khẩu hiện tại của các tài khoản đã chọn hết hiệu lực ngay. Mật khẩu tạm mới chỉ hiển thị một lần, hãy tải file bàn giao.',
      okText: 'Cấp lại mật khẩu',
      cancelText: 'Huỷ',
      okButtonProps: { danger: true },
      onOk: async () => {
        const ok: AccountCreated[] = []
        const failed: string[] = []
        for (const user of targets) {
          try {
            ok.push(await adminApi.resetPassword(user.id))
          } catch (error) {
            failed.push(`${user.username}: ${adminError(error)}`)
          }
        }
        setSelectedKeys([])
        setBatchResult({ ok, failed })
      },
    })
  }

  const columns = useMemo<TableColumnsType<AccountUser>>(
    () => [
      {
        title: 'Mã định danh',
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
        width: 130,
        render: (value: Role | null) => <RoleBadge role={value} />,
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
        width: 120,
        responsive: ['md'],
        render: (value: string | null) => formatDate(value),
      },
    ],
    [],
  )

  const counts = stats.data?.by_role
  const total = list.data?.total ?? 0

  return (
    <div className="qx-admin-page">
      <PageHeader
        crumbs={[
          { label: 'Cổng quản trị', to: '/admin' },
          { label: 'Người dùng & Phân quyền' },
          { label: 'Danh sách tài khoản' },
        ]}
        chips={
          <Chip tone="red" dot mono>
            {stats.data ? `${stats.data.total} TÀI KHOẢN TRONG HỆ THỐNG` : 'ĐANG TẢI…'}
          </Chip>
        }
        title="Khai báo & quản trị danh mục tài khoản người dùng"
        description="Không có đăng ký công khai: mọi tài khoản sinh viên, giảng viên và quản trị viên đều do Admin cấp. Tạo từng tài khoản tại đây hoặc nhập hàng loạt từ file Excel / CSV."
        actions={
          <>
            <Link className="qx-btn" to="/admin/import">
              <Icon name="upload" size={15} /> Nhập từ file Excel / CSV
            </Link>
            <button className="qx-btn primary" onClick={() => setFormOpen('create')}>
              <Icon name="plus" size={15} /> Khai báo tài khoản mới
            </button>
          </>
        }
      />

      <div className="qx-admin-stats">
        <StatCard label="SINH VIÊN" value={counts?.student ?? '—'} unit="tài khoản" icon="cap" />
        <StatCard
          label="GIẢNG VIÊN"
          value={counts?.teacher ?? '—'}
          unit="tài khoản"
          icon="book"
          tone="blue"
        />
        <StatCard
          label="QUẢN TRỊ VIÊN"
          value={counts?.admin ?? '—'}
          unit="tài khoản"
          icon="shield"
          tone="amber"
        />
        <StatCard
          label="CẤP MỚI 7 NGÀY"
          value={stats.data?.created_last_7_days ?? '—'}
          unit="tài khoản"
          icon="user-plus"
          tone="green"
        />
      </div>

      <div className={`qx-accounts-grid ${selected ? 'with-detail' : ''}`}>
        <section className="qx-panel qx-accounts-list">
          <div className="qx-accounts-toolbar">
            <div className="qx-segmented" role="tablist" aria-label="Lọc theo vai trò">
              {ROLE_FILTERS.map((filter) => (
                <button
                  key={filter.value}
                  role="tab"
                  aria-selected={(role ?? 'all') === filter.value}
                  className={(role ?? 'all') === filter.value ? 'active' : ''}
                  onClick={() => setRole(filter.value)}
                >
                  {filter.label}
                </button>
              ))}
            </div>
            <div className="qx-search-field">
              <Icon name="search" size={16} />
              <input
                aria-label="Tìm tài khoản"
                placeholder="Tìm theo mã định danh hoặc họ tên…"
                value={search}
                onChange={(event) => {
                  setSearch(event.target.value)
                  setPage(1)
                }}
              />
            </div>
            <button
              className="qx-btn"
              aria-label="Tải lại"
              title="Tải lại"
              onClick={() => void invalidate()}
            >
              <Icon name="refresh" size={15} />
            </button>
          </div>

          {selectedKeys.length > 0 && (
            <div className="qx-selection-bar" role="status">
              <span>
                <Icon name="check" size={15} /> Đã chọn <b>{selectedKeys.length}</b> tài khoản
              </span>
              <button className="qx-btn" onClick={confirmBatchReset}>
                <Icon name="key" size={14} /> Cấp lại mật khẩu hàng loạt
              </button>
              <button className="qx-btn" onClick={() => setSelectedKeys([])}>
                Bỏ chọn
              </button>
            </div>
          )}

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
            rowSelection={{
              selectedRowKeys: selectedKeys,
              onChange: (keys) => setSelectedKeys(keys as number[]),
            }}
            rowClassName={(user) => (user.id === selectedId ? 'qx-row-selected' : '')}
            onRow={(user) => ({
              onClick: (event) => {
                // Bấm vào ô checkbox không mở panel chi tiết
                if ((event.target as HTMLElement).closest('.ant-table-selection-column')) return
                setPicked(user.id === selectedId ? null : user)
              },
              style: { cursor: 'pointer' },
            })}
            locale={{
              emptyText: query ? `Không có tài khoản khớp “${query}”` : 'Chưa có tài khoản',
            }}
            pagination={{
              current: page,
              pageSize: PAGE_SIZE,
              total,
              showSizeChanger: false,
              onChange: (next) => {
                setPage(next)
                setSelectedKeys([])
              },
              showTotal: (count, [from, to]) => `Hiển thị ${from}–${to} / ${count} tài khoản`,
            }}
            scroll={{ x: 680 }}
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
        defaultRole={role ?? 'student'}
        onCreate={(input) => create.mutateAsync(input)}
        onUpdate={(id, input) => update.mutateAsync({ id, input })}
        onClose={() => setFormOpen(null)}
      />
      <PasswordModal
        account={revealed?.account ?? null}
        title={revealed?.title ?? ''}
        onClose={() => setRevealed(null)}
      />
      <Modal
        open={batchResult !== null}
        title={`Đã cấp lại mật khẩu cho ${batchResult?.ok.length ?? 0} tài khoản`}
        onCancel={() => setBatchResult(null)}
        maskClosable={false}
        centered
        footer={[
          <button key="close" className="qx-btn" onClick={() => setBatchResult(null)}>
            Đóng
          </button>,
          <button
            key="download"
            className="qx-btn primary"
            disabled={!batchResult?.ok.length}
            onClick={() => batchResult && downloadCredentials(batchResult.ok)}
          >
            <Icon name="download" size={14} /> Tải file bàn giao mật khẩu
          </button>,
        ]}
      >
        <div className="qx-password-box">
          <p className="qx-alert info">
            Mật khẩu tạm chỉ hiển thị <b>một lần</b>. Tải file bàn giao trước khi đóng.
          </p>
          <ul className="qx-batch-list">
            {batchResult?.ok.map((user) => (
              <li key={user.id}>
                <code className="qx-username">{user.username}</code>
                <code className="qx-password-inline">{user.initial_password}</code>
              </li>
            ))}
          </ul>
          {batchResult && batchResult.failed.length > 0 && (
            <p className="qx-alert error">Không cấp được: {batchResult.failed.join('; ')}</p>
          )}
        </div>
      </Modal>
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
  const activity = useQuery({
    queryKey: ['admin', 'activity', account.id],
    queryFn: () => adminApi.activity(account.id),
    enabled: account.role !== 'admin',
  })
  const fields: [string, string][] = [
    ['Mã định danh', account.username],
    ['Mã tài khoản', `#${account.id}`],
    ['Ngày cấp', formatDate(account.created_at, true)],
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
      <div className="qx-account-detail-head">
        <span>
          <Icon name="user" size={15} /> CHI TIẾT HỒ SƠ & CẤP QUYỀN
        </span>
        <button className="qx-icon-btn" aria-label="Đóng chi tiết" onClick={onClose}>
          <Icon name="close" size={15} />
        </button>
      </div>
      <div className="qx-account-identity">
        <span className={`qx-avatar large ${account.role ?? ''}`}>{initials(account)}</span>
        <div>
          <strong>{account.full_name ?? account.username}</strong>
          <RoleBadge role={account.role} />
        </div>
      </div>
      <h4>Thông tin định danh</h4>
      <dl className="qx-account-fields">
        {fields.map(([label, value]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      {account.role && (
        <>
          <h4>
            Quyền của vai trò {ROLE_LABELS[account.role]}
            <Link className="qx-link" to={`/admin/roles?role=${account.role}`}>
              Xem ma trận
            </Link>
          </h4>
          <ul className="qx-permission-list">
            {permissionsOf(account.role)
              .slice(0, 4)
              .map((permission) => (
                <li key={permission.code}>
                  <Icon name="check" size={14} />
                  <div>
                    <strong>{permission.title}</strong>
                    <small>{permission.detail}</small>
                  </div>
                </li>
              ))}
          </ul>
        </>
      )}
      {account.role !== 'admin' && (
        <>
          <h4>{account.role === 'student' ? 'Phòng đã ghi danh & lượt làm bài' : 'Hoạt động'}</h4>
          {activity.isLoading ? (
            <p className="qx-detail-empty">Đang tải…</p>
          ) : activity.data && !activity.data.available ? (
            <p className="qx-detail-empty">CSDL chưa có bảng phòng / lượt làm bài.</p>
          ) : (
            <ul className="qx-activity-list">
              {activity.data?.rooms.map((room) => (
                <li key={`room-${room.room_id}`}>
                  <Icon name="room" size={14} />
                  <div>
                    <strong>{room.title}</strong>
                    <small>
                      <code>{room.code}</code> · ghi danh {formatDate(room.joined_at)}
                    </small>
                  </div>
                </li>
              ))}
              {attempts.map((attempt) => (
                <li key={`attempt-${attempt.attempt_id}`}>
                  <Icon name="exam" size={14} />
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
              {activity.data && activity.data.rooms.length === 0 && attempts.length === 0 && (
                <li className="qx-detail-empty">Chưa ghi danh phòng hay làm bài nào.</li>
              )}
            </ul>
          )}
        </>
      )}
      <div className="qx-account-actions">
        <button
          className="qx-btn"
          onClick={onEdit}
          disabled={account.role === 'admin'}
          title={account.role === 'admin' ? 'Tài khoản Admin không có hồ sơ để sửa' : undefined}
        >
          <Icon name="edit" size={14} /> Sửa hồ sơ
        </button>
        <button className="qx-btn danger" onClick={onReset}>
          <Icon name="key" size={14} /> Cấp lại mật khẩu
        </button>
      </div>
    </aside>
  )
}
