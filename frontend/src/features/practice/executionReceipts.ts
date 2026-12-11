import type { Attempt, SqlResultData } from '@/features/workspace/types'

/** Kết quả chạy SQL có xác thực (executionToken) của một câu, dùng lại khi nộp bài. */
export interface ExecutionReceipt {
  query: string
  result: SqlResultData
}

/** Khóa sessionStorage lưu lượt làm đang mở của người dùng trong phòng. */
export const attemptCacheKey = (userId: string | number | undefined, roomId: string) =>
  `queryx.attempt.${userId || 'demo'}.${roomId}`

export const receiptKey = (attempt: Attempt, questionId: string) =>
  `queryx.execution.${attempt.userId}.${attempt.id}.${questionId}`

/**
 * Biên nhận chạy SQL theo từng câu: giữ trong bộ nhớ của tab và sao lưu vào sessionStorage
 * để tải lại trang vẫn nộp được mà không phải chạy lại câu lệnh.
 */
export class ExecutionReceipts {
  private readonly cache = new Map<string, ExecutionReceipt>()

  get(attempt: Attempt, questionId: string): ExecutionReceipt | undefined {
    const key = receiptKey(attempt, questionId)
    let receipt = this.cache.get(key)
    if (!receipt) {
      try {
        const saved = sessionStorage.getItem(key)
        if (saved) receipt = JSON.parse(saved)
      } catch {
        /* No cached result. */
      }
    }
    return receipt
  }

  save(attempt: Attempt, questionId: string, receipt: ExecutionReceipt) {
    const key = receiptKey(attempt, questionId)
    this.cache.set(key, receipt)
    try {
      sessionStorage.setItem(key, JSON.stringify(receipt))
    } catch {
      /* Cache in this tab remains available. */
    }
  }

  /** Xóa biên nhận của lượt đã kết thúc (storage có thể ném lỗi: để nơi gọi quyết định). */
  forget(attempt: Attempt, questionIds: string[]) {
    for (const questionId of questionIds) sessionStorage.removeItem(receiptKey(attempt, questionId))
    this.cache.clear()
  }
}
