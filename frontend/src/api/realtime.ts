import { useEffect, useRef, useState } from 'react'
import { API_BASE_URL } from './client'

export type ConnectionStatus = 'connecting' | 'open' | 'reconnecting'

/** '/rooms/ws' -> ws://<host>/api/v1/rooms/ws (local) hoặc wss://api.../api/v1/rooms/ws */
export function buildWebSocketUrl(path: string, base: string = API_BASE_URL): string {
  const absolute = base.startsWith('http') ? base : `${window.location.origin}${base}`
  return `${absolute.replace(/^http/, 'ws')}${path}`
}

/** Mở WebSocket tới backend, chuyển tin nhắn JSON cho onMessage,
 *  tự kết nối lại khi mất mạng (chờ 1s, 2s, 4s... tối đa 15s). */
export function useRealtimeChannel<T>(path: string, onMessage: (message: T) => void) {
  const [status, setStatus] = useState<ConnectionStatus>('connecting')
  const onMessageRef = useRef(onMessage)

  useEffect(() => {
    onMessageRef.current = onMessage
  }, [onMessage])

  useEffect(() => {
    let socket: WebSocket
    let retry = 0
    let timer: number | undefined
    let stopped = false

    const connect = () => {
      socket = new WebSocket(buildWebSocketUrl(path))
      socket.onopen = () => {
        retry = 0
        setStatus('open')
      }
      socket.onmessage = (event: MessageEvent<string>) =>
        onMessageRef.current(JSON.parse(event.data))
      socket.onclose = () => {
        if (stopped) return
        setStatus('reconnecting')
        timer = window.setTimeout(connect, Math.min(15_000, 1000 * 2 ** retry++))
      }
    }

    connect()
    return () => {
      stopped = true
      window.clearTimeout(timer)
      socket.close()
    }
  }, [path])

  return status
}
