import { AxiosError, type AxiosResponse } from 'axios'
import { describe, expect, it } from 'vitest'
import { apiError } from './errors'

describe('apiError', () => {
  it('distinguishes a timeout from an unavailable backend', () => {
    expect(apiError(new AxiosError('timeout', 'ECONNABORTED'))).toContain('quá thời gian chờ')
    expect(apiError(new AxiosError('network', 'ERR_NETWORK'))).toContain('Không kết nối')
  })

  it('preserves backend details and reports HTTP errors without details', () => {
    const response = { status: 409, data: { detail: 'Câu hỏi đã thay đổi.' } } as AxiosResponse
    expect(apiError(new AxiosError('conflict', undefined, undefined, undefined, response))).toBe(
      'Câu hỏi đã thay đổi.',
    )
    response.status = 500
    response.data = {}
    expect(apiError(new AxiosError('server', undefined, undefined, undefined, response))).toContain(
      'HTTP 500',
    )
  })
})
