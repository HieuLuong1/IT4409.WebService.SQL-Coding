import { AxiosError } from 'axios'
import type { AxiosAdapter, InternalAxiosRequestConfig } from 'axios'
import { apiClient } from './client'
import { clearSession, getSession, saveSession } from '@/features/auth/session'

const user = {
  id: 1,
  username: 'admin',
  role: 'admin' as const,
  full_name: null,
  major: null,
  identity_id: null,
  gender: null,
  created_at: null,
}

/** Adapter giả: trả về header Authorization mà request mang theo. */
const echoAuth: AxiosAdapter = async (config: InternalAxiosRequestConfig) => ({
  data: config.headers.Authorization ?? null,
  status: 200,
  statusText: 'OK',
  headers: {},
  config,
})

function failWith(status: number): AxiosAdapter {
  return async (config) => {
    const response = { data: {}, status, statusText: '', headers: {}, config }
    throw new AxiosError('fail', 'ERR_BAD_REQUEST', config, null, response)
  }
}

beforeEach(() => clearSession())

test('gắn Bearer token khi đã đăng nhập', async () => {
  expect((await apiClient.get('/workspace/rooms', { adapter: echoAuth })).data).toBeNull()
  saveSession({ token: 'abc', expiresAt: Date.now() + 60_000, user }, false)
  expect((await apiClient.get('/workspace/rooms', { adapter: echoAuth })).data).toBe('Bearer abc')
})

test('401 từ API khác thì xoá phiên, 401 từ /auth/login thì giữ', async () => {
  saveSession({ token: 'abc', expiresAt: Date.now() + 60_000, user }, true)
  await expect(apiClient.post('/auth/login', {}, { adapter: failWith(401) })).rejects.toThrow()
  expect(getSession()).not.toBeNull()

  await expect(apiClient.get('/users', { adapter: failWith(401) })).rejects.toThrow()
  expect(getSession()).toBeNull()
  expect(localStorage.getItem('queryx.session')).toBeNull()
})
