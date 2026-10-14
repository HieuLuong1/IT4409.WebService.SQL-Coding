import { Layout, Menu } from 'antd'
import { Outlet, useLocation, useNavigate } from 'react-router'

// Thêm mục menu khi có trang mới (ôn tập, luyện tập, thi, quản trị...)
const MENU = [{ key: '/rooms', label: 'Phòng (module mẫu)' }]

export function App() {
  const navigate = useNavigate()
  const { pathname } = useLocation()
  return (
    <Layout style={{ minHeight: '100vh' }}>
      <Layout.Header style={{ display: 'flex', alignItems: 'center' }}>
        <strong style={{ color: '#fff', marginRight: 24 }}>SQL Arena</strong>
        <Menu
          theme="dark"
          mode="horizontal"
          items={MENU}
          selectedKeys={[pathname]}
          onClick={({ key }) => navigate(key)}
          style={{ flex: 1 }}
        />
      </Layout.Header>
      <Layout.Content style={{ padding: 24 }}>
        <Outlet />
      </Layout.Content>
    </Layout>
  )
}
