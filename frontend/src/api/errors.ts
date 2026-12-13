import axios from 'axios'

export function apiError(error: unknown): string {
  if (!axios.isAxiosError(error)) return error instanceof Error ? error.message : 'Có lỗi xảy ra.'
  const detail: unknown = error.response?.data?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail))
    return detail.map((item) => String(item.msg ?? 'Dữ liệu không hợp lệ')).join('; ')
  if (
    detail &&
    typeof detail === 'object' &&
    'message' in detail &&
    typeof detail.message === 'string'
  )
    return 'executionCode' in detail && detail.executionCode === -1
      ? `${detail.message} (mã -1)`
      : detail.message
  if (error.code === 'ECONNABORTED' || error.code === 'ETIMEDOUT')
    return 'Yêu cầu quá thời gian chờ. Hãy tải lại dữ liệu; nếu vừa lưu, kiểm tra kết quả trước khi gửi lại vì máy chủ có thể vẫn đang xử lý.'
  if (error.response)
    return `Backend trả lỗi HTTP ${error.response.status}. Hãy kiểm tra log backend.`
  return 'Không kết nối được backend. Hãy kiểm tra kết nối và dịch vụ FastAPI tại cổng 8000.'
}
