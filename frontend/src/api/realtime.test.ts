import { describe, expect, it } from 'vitest'
import { buildWebSocketUrl } from './realtime'

describe('buildWebSocketUrl', () => {
  it('đổi https thành wss khi backend ở domain riêng', () => {
    expect(buildWebSocketUrl('/rooms/ws', 'https://api.example.com/api/v1')).toBe(
      'wss://api.example.com/api/v1/rooms/ws',
    )
  })

  it('dùng host hiện tại khi chạy qua Vite proxy', () => {
    expect(buildWebSocketUrl('/rooms/ws', '/api/v1')).toBe(
      `ws://${window.location.host}/api/v1/rooms/ws`,
    )
  })
})
