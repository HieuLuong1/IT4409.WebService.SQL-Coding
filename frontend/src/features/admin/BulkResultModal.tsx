import { Modal, Table } from 'antd'
import type { TableColumnsType } from 'antd'
import type { AccountUser } from './api'
import type { SkippedRows } from './BulkCreateForm'
import { RoleBadge } from './components'

/** Kết quả tạo theo danh sách: tài khoản đã tạo (mật khẩu đã gửi thẳng tới email từng người,
 *  Admin không xem được) và các dòng bị bỏ qua. */
export function BulkResultModal({
  accounts,
  skipped,
  onClose,
}: {
  accounts: AccountUser[] | null
  skipped: SkippedRows
  onClose: () => void
}) {
  const columns: TableColumnsType<AccountUser> = [
    {
      title: 'Tên đăng nhập',
      dataIndex: 'username',
      width: 170,
      render: (value: string) => <code className="qx-username">{value}</code>,
    },
    {
      title: 'Họ và tên',
      dataIndex: 'full_name',
      render: (value: string | null) => value || '—',
    },
    {
      title: 'Vai trò',
      dataIndex: 'role',
      width: 120,
      render: (value: AccountUser['role']) => <RoleBadge role={value} />,
    },
    {
      title: 'Đã gửi mật khẩu tới',
      dataIndex: 'email',
      render: (value: string | null) => <span className="qx-break">{value || '—'}</span>,
    },
  ]

  return (
    <Modal
      open={Boolean(accounts?.length)}
      title={`Đã tạo ${accounts?.length ?? 0} tài khoản${skipped.length ? ` · bỏ qua ${skipped.length} dòng` : ''}`}
      onCancel={onClose}
      onOk={onClose}
      okText="Đóng"
      cancelButtonProps={{ style: { display: 'none' } }}
      centered
      width={820}
      destroyOnHidden
    >
      {accounts && (
        <div className="qx-bulk-result">
          <Table<AccountUser>
            rowKey="id"
            size="small"
            columns={columns}
            dataSource={accounts}
            pagination={{
              pageSize: 10,
              showSizeChanger: false,
              hideOnSinglePage: true,
              showTotal: (total) => `${total} tài khoản`,
            }}
            scroll={{ x: 600, y: 360 }}
          />
          {skipped.length > 0 && (
            <div className="qx-alert error" role="alert">
              <div>
                <b>{skipped.length} dòng bị bỏ qua</b> (các dòng khác vẫn được tạo):
                <ul className="qx-bulk-errors">
                  {skipped.map((item) => (
                    <li key={item.row}>
                      Dòng {item.row}
                      {item.username && (
                        <>
                          {' '}
                          (<code>{item.username}</code>)
                        </>
                      )}
                      : {item.errors.join('; ')}
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          )}
        </div>
      )}
    </Modal>
  )
}
