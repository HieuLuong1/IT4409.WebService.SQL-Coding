import { useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { Icon } from '@/components/queryx/Icon'
import { ROLE_LABELS } from '@/features/auth/session'
import type { Role } from '@/features/auth/session'
import { Chip, PageHeader, StatCard } from './components'
import { downloadText, toCsv } from './csv'
import { PERMISSION_MODULES, ROLE_INFO, TOTAL_PERMISSIONS } from './permissions'
import type { Permission } from './permissions'
import { useAdminStats } from './queries'

const ROLES: Role[] = ['admin', 'teacher', 'student']
const ROLE_ICONS: Record<Role, string> = { admin: 'shield', teacher: 'book', student: 'cap' }

function exportMatrix() {
  downloadText(
    'queryx-ma-tran-quyen.csv',
    toCsv(
      ['Phân hệ', 'Mã quyền', 'Quyền', ...ROLES.map((role) => ROLE_LABELS[role])],
      PERMISSION_MODULES.flatMap((module) =>
        module.permissions.map((p) => [
          module.title,
          p.code,
          p.title,
          ...ROLES.map((role) => (p.roles.includes(role) ? 'Được phép' : 'Không')),
        ]),
      ),
    ),
  )
}

function StatusBadge({ permission, role }: { permission: Permission; role: Role }) {
  if (permission.roles.length === 0)
    return (
      <span className="qx-perm-status forbidden">
        <Icon name="lock" size={12} /> CẤM TUYỆT ĐỐI
      </span>
    )
  return permission.roles.includes(role) ? (
    <span className="qx-perm-status allowed">ĐƯỢC PHÉP</span>
  ) : (
    <span className="qx-perm-status denied">KHÔNG</span>
  )
}

export function RolesPage() {
  const stats = useAdminStats()
  const [params, setParams] = useSearchParams()
  const role = ROLES.find((value) => value === params.get('role')) ?? 'teacher'
  const [module, setModule] = useState<string>('all')
  const counts = stats.data?.by_role
  const allowedCount = (r: Role) =>
    PERMISSION_MODULES.flatMap((m) => m.permissions).filter((p) => p.roles.includes(r)).length
  const modules = PERMISSION_MODULES.filter((m) => module === 'all' || m.key === module)

  return (
    <div className="qx-admin-page">
      <PageHeader
        crumbs={[
          { label: 'Cổng quản trị', to: '/admin' },
          { label: 'Người dùng & Phân quyền', to: '/admin/accounts' },
          { label: 'Vai trò & Quyền hạn' },
        ]}
        chips={
          <Chip tone="red" dot mono>
            CHÍNH SÁCH THEO QUY CHẾ KHẢO THÍ · CHỈ ĐỌC
          </Chip>
        }
        title="Quản trị vai trò & chính sách phân quyền hệ thống"
        description="Hệ thống có 3 vai trò cố định. Quyền được kiểm tra ở từng API của backend, nên trang này chỉ hiển thị để tra cứu; muốn đổi vai trò của một người, hãy tạo tài khoản mới với vai trò phù hợp."
        actions={
          <button className="qx-btn" onClick={exportMatrix}>
            <Icon name="download" size={15} /> Xuất ma trận quyền (.csv)
          </button>
        }
      />

      <div className="qx-admin-stats">
        <StatCard
          label="CẤP ĐỘ PHÂN QUYỀN"
          value={ROLES.length}
          unit="vai trò hệ thống"
          icon="layers"
          footer={['Admin kế thừa', 'quyền giảng viên']}
        />
        <StatCard
          label="THẨM QUYỀN CHI TIẾT"
          value={TOTAL_PERMISSIONS}
          unit="quyền"
          icon="list"
          tone="blue"
          footer={[`Bao trùm ${PERMISSION_MODULES.length} phân hệ`, 'Tài khoản, phòng, thi']}
        />
        <StatCard
          label="ĐỐI TƯỢNG ĐƯỢC ÁP ĐẶT"
          value={stats.data?.total ?? '—'}
          unit="tài khoản"
          icon="users"
          tone="green"
          footer={
            counts
              ? [`${counts.admin} QT · ${counts.teacher} GV`, `${counts.student} SV`]
              : undefined
          }
        />
        <StatCard
          label="QUYỀN BẤT BIẾN"
          value={1}
          unit="quyền cấm tuyệt đối"
          icon="lock"
          tone="amber"
          footer={['Sửa bài đã nộp', 'Mọi vai trò']}
        />
      </div>

      <div className="qx-roles-layout">
        <section className="qx-panel qx-role-list">
          <div className="qx-panel-heading">
            <div>
              <h2>Danh mục vai trò</h2>
              <p className="qx-panel-sub">Nhóm thẩm quyền định sẵn theo quy chế ĐHBK Hà Nội</p>
            </div>
            <Chip mono>{ROLES.length} ROLES</Chip>
          </div>
          {ROLES.map((item) => (
            <button
              key={item}
              className={`qx-role-card ${item === role ? 'active' : ''}`}
              aria-pressed={item === role}
              onClick={() => {
                setParams({ role: item }, { replace: true })
                setModule('all')
              }}
            >
              <span className="qx-role-card-head">
                <strong>{ROLE_INFO[item].title}</strong>
                <Chip tone={item === role ? 'red' : 'grey'}>
                  {counts ? `${counts[item]} tài khoản` : '—'}
                </Chip>
              </span>
              <code>{ROLE_INFO[item].code}</code>
              <span>{ROLE_INFO[item].description}</span>
              <span className="qx-role-card-tags">
                <Chip>
                  <Icon name="check" size={11} /> {allowedCount(item)} quyền
                </Chip>
                {item === 'admin' && <Chip tone="red">Kế thừa: Giảng viên</Chip>}
                {item === 'student' && <Chip>Không xem đáp án</Chip>}
              </span>
            </button>
          ))}
          <Link className="qx-btn block" to={`/admin/accounts?role=${role}`}>
            <Icon name="users" size={14} /> Xem tài khoản vai trò {ROLE_LABELS[role]}
          </Link>
        </section>

        <section className="qx-panel qx-role-detail">
          <div className="qx-role-detail-head">
            <div>
              <Chip tone="red" mono>
                ĐANG XEM
              </Chip>
              <h2>
                <Icon name={ROLE_ICONS[role]} /> {ROLE_INFO[role].title}
              </h2>
              <p>{ROLE_INFO[role].description}</p>
            </div>
            <Chip mono>ID: {ROLE_INFO[role].code}</Chip>
          </div>
          <div className="qx-segmented qx-module-tabs" role="tablist" aria-label="Phân hệ">
            <button
              role="tab"
              aria-selected={module === 'all'}
              className={module === 'all' ? 'active' : ''}
              onClick={() => setModule('all')}
            >
              Tất cả phân hệ ({TOTAL_PERMISSIONS})
            </button>
            {PERMISSION_MODULES.map((item) => (
              <button
                key={item.key}
                role="tab"
                aria-selected={module === item.key}
                className={module === item.key ? 'active' : ''}
                onClick={() => setModule(item.key)}
              >
                {item.title} ({item.permissions.length})
              </button>
            ))}
          </div>
          {modules.map((item) => (
            <div key={item.key} className="qx-perm-module">
              <h3>
                <span className="qx-chip-dot red" /> {item.title}
                <small>
                  {item.permissions.filter((p) => p.roles.includes(role)).length} được phép ·{' '}
                  {item.permissions.filter((p) => !p.roles.includes(role)).length} không
                </small>
              </h3>
              {item.permissions.map((permission) => (
                <div
                  key={permission.code}
                  className={`qx-perm-row ${permission.roles.length === 0 ? 'forbidden' : ''}`}
                >
                  <div>
                    <strong>{permission.title}</strong>
                    <small>{permission.detail}</small>
                  </div>
                  <code>{permission.code}</code>
                  <StatusBadge permission={permission} role={role} />
                </div>
              ))}
            </div>
          ))}
          <div className="qx-alert info">
            <span>
              Quyền được kiểm tra tại backend (<code>require_roles</code> trong{' '}
              <code>app/modules/auth/dependencies.py</code>). Thay đổi quyền cần sửa code và qua
              review, không chỉnh trên giao diện để tránh leo thang đặc quyền.
            </span>
          </div>
        </section>
      </div>

      <section className="qx-panel">
        <div className="qx-panel-heading">
          <div>
            <h2>
              <Icon name="shield" /> Ma trận phân quyền theo vai trò
            </h2>
            <p className="qx-panel-sub">Tổng hợp toàn bộ quyền của 3 vai trò trên một bảng</p>
          </div>
          <Chip mono>CHÍNH SÁCH: QUERYX-RBAC</Chip>
        </div>
        <div className="qx-table-scroll">
          <table className="qx-admin-table qx-matrix">
            <thead>
              <tr>
                <th>Quyền</th>
                {ROLES.map((item) => (
                  <th key={item}>{ROLE_LABELS[item]}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {PERMISSION_MODULES.map((item) => (
                <MatrixGroup key={item.key} title={item.title} permissions={item.permissions} />
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  )
}

function MatrixGroup({ title, permissions }: { title: string; permissions: Permission[] }) {
  return (
    <>
      <tr className="qx-matrix-group">
        <td colSpan={ROLES.length + 1}>{title}</td>
      </tr>
      {permissions.map((permission) => (
        <tr key={permission.code}>
          <td>
            {permission.title}
            <div className="qx-cell-sub">
              <code>{permission.code}</code>
            </div>
          </td>
          {ROLES.map((role) => (
            <td key={role} className="qx-matrix-cell">
              {permission.roles.includes(role) ? (
                <span className="qx-yes" aria-label="Được phép">
                  <Icon name="check" size={15} />
                </span>
              ) : (
                <span className="qx-no" aria-label="Không">
                  <Icon name="close" size={13} />
                </span>
              )}
            </td>
          ))}
        </tr>
      ))}
    </>
  )
}
