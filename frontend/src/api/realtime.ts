import { useEffect, useRef, useState } from 'react'
import { API_BASE_URL } from './client'
import { getSession } from '@/features/auth/session'

export type ConnectionStatus = 'connecting' | 'open' | 'reconnecting' | 'closed'

/** '/rooms/ws' -> ws://<host>/api/v1/rooms/ws (local) hoặc wss://api.../api/v1/rooms/ws */
export function buildWebSocketUrl(path: string, base: string = API_BASE_URL): string {
  const absolute = base.startsWith('http') ? base : `${window.location.origin}${base}`
  return `${absolute.replace(/^http/, 'ws')}${path}`
}

/** Một kết nối theo path; heartbeat và reconnect không tạo lại lượt làm/nộp bài. */
export function useRealtimeChannel<T>(path: string, onMessage: (message: T) => void) {
  const [status, setStatus] = useState<ConnectionStatus>('connecting')
  const onMessageRef = useRef(onMessage)

  useEffect(() => {
    onMessageRef.current = onMessage
  }, [onMessage])

  useEffect(() => {
    let socket: WebSocket | undefined
    let retry = 0
    let timer: number | undefined
    let heartbeat: number | undefined
    let pongTimer: number | undefined
    let stopped = false
    let terminal = false

    const clearHeartbeat = () => {
      window.clearInterval(heartbeat)
      window.clearTimeout(pongTimer)
      heartbeat = undefined
      pongTimer = undefined
    }
    const scheduleReconnect = () => {
      if (stopped) return
      setStatus('reconnecting')
      window.clearTimeout(timer)
      timer = window.setTimeout(connect, Math.min(15_000, 1000 * 2 ** Math.min(retry++, 4)))
    }
    const send = (current: WebSocket, type: 'ping' | 'sync') => {
      if (current.readyState !== WebSocket.OPEN) return
      try {
        current.send(JSON.stringify({ type }))
      } catch {
        current.close()
      }
    }
    const connect = () => {
      if (stopped) return
      let current: WebSocket
      try {
        current = new WebSocket(buildWebSocketUrl(path))
      } catch {
        scheduleReconnect()
        return
      }
      socket = current
      current.onopen = () => {
        if (stopped || socket !== current) return
        const token = getSession()?.token
        if (token) current.send(JSON.stringify({ type: 'auth', token }))
        setStatus('open')
        heartbeat = window.setInterval(() => {
          send(current, 'ping')
          pongTimer = window.setTimeout(() => current.close(4000, 'Heartbeat timeout'), 10_000)
        }, 20_000)
      }
      current.onmessage = (event: MessageEvent<string>) => {
        if (stopped || socket !== current) return
        let message: T & { type?: string }
        try {
          message = JSON.parse(event.data)
          if (!message || typeof message !== 'object') return
        } catch {
          current.close(4002, 'Invalid JSON')
          return
        }
        if (message.type === 'auth_ok') return
        if (message.type === 'pong') {
          window.clearTimeout(pongTimer)
          pongTimer = undefined
          retry = 0
          return
        }
        if (message.type !== 'error') retry = 0
        onMessageRef.current(message)
      }
      current.onerror = () => current.close()
      current.onclose = (event) => {
        if (stopped || socket !== current) return
        clearHeartbeat()
        if ([1008, 1009, 4401, 4403, 4404].includes(event.code)) {
          terminal = true
          setStatus('closed')
          return
        }
        scheduleReconnect()
      }
    }
    const resume = () => {
      if (stopped || terminal || document.visibilityState === 'hidden') return
      if (socket?.readyState === WebSocket.OPEN) {
        send(socket, 'sync')
      } else if (!socket || socket.readyState === WebSocket.CLOSED) {
        window.clearTimeout(timer)
        connect()
      }
    }

    connect()
    window.addEventListener('online', resume)
    document.addEventListener('visibilitychange', resume)
    return () => {
      stopped = true
      window.clearTimeout(timer)
      clearHeartbeat()
      window.removeEventListener('online', resume)
      document.removeEventListener('visibilitychange', resume)
      socket?.close()
    }
  }, [path])

  return status
}
