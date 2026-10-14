import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { App, Badge, Button, Card, Form, Input, Table } from 'antd'
import { apiClient } from '@/api/client'
import { useRealtimeChannel } from '@/api/realtime'

interface Room {
  id: number
  code: string
  title: string
  room_type: string
  created_at: string
}

/** TRANG MẪU — mỗi feature gồm: gọi API (useQuery/useMutation) + giao diện antd.
 *  WebSocket: khi bất kỳ ai tạo phòng, mọi trình duyệt đang mở trang này tự cập nhật. */
export function RoomsPage() {
  const { message } = App.useApp()
  const queryClient = useQueryClient()
  const rooms = useQuery({
    queryKey: ['rooms'],
    queryFn: async () => (await apiClient.get<Room[]>('/rooms')).data,
  })
  const create = useMutation({
    mutationFn: async (title: string) => (await apiClient.post<Room>('/rooms', { title })).data,
    onSuccess: (room) => message.success(`Đã tạo phòng, mã ${room.code}`),
    onError: (error) => message.error(error.message),
  })
  const status = useRealtimeChannel<{ type: string }>('/rooms/ws', (event) => {
    if (event.type === 'room_created') void queryClient.invalidateQueries({ queryKey: ['rooms'] })
  })

  return (
    <Card
      title="Phòng"
      extra={
        <Badge status={status === 'open' ? 'success' : 'warning'} text={`WebSocket: ${status}`} />
      }
    >
      <Form layout="inline" onFinish={({ title }: { title: string }) => create.mutate(title)}>
        <Form.Item name="title" rules={[{ required: true, min: 3 }]}>
          <Input placeholder="Tên phòng" />
        </Form.Item>
        <Button type="primary" htmlType="submit" loading={create.isPending}>
          Tạo phòng
        </Button>
      </Form>
      <Table<Room>
        style={{ marginTop: 16 }}
        rowKey="id"
        loading={rooms.isLoading}
        dataSource={rooms.data}
        columns={[
          { title: 'Mã', dataIndex: 'code' },
          { title: 'Tên phòng', dataIndex: 'title' },
          { title: 'Loại', dataIndex: 'room_type' },
        ]}
      />
    </Card>
  )
}
