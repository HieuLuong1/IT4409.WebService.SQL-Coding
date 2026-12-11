import { useEffect, useState } from 'react'
import { Modal } from 'antd'
import { apiError } from '@/api/errors'
import { DatabaseInspector } from '@/features/databases/DatabaseInspector'
import { ExpectedResult } from '@/features/databases/ExpectedResult'
import { workspaceApi } from '@/features/workspace/api'
import type { PracticeDatabase, Question } from '@/features/workspace/types'
import { reloadOnReturn } from './useDatabaseTemplates'

/** Xem cấu trúc, dữ liệu và các câu đang mở của một database mẫu (chỉ đọc). */
export function DatabaseDetailModal({
  database,
  onClose,
  showError,
}: {
  database: PracticeDatabase
  onClose: () => void
  showError: (message: string) => void
}) {
  const [questions, setQuestions] = useState<Question[]>([])
  const [loading, setLoading] = useState(false)
  const databaseId = database.id
  useEffect(() => {
    let controller: AbortController | undefined
    function loadQuestions() {
      controller?.abort()
      const request = new AbortController()
      controller = request
      setLoading(true)
      workspaceApi
        .questions(databaseId, false, request.signal)
        .then((data) => {
          if (!request.signal.aborted) setQuestions(data.filter((q) => q.unlock))
        })
        .catch((e) => {
          if (!request.signal.aborted) showError(apiError(e))
        })
        .finally(() => {
          if (!request.signal.aborted) setLoading(false)
        })
    }
    loadQuestions()
    const stopReloading = reloadOnReturn(loadQuestions)
    return () => {
      controller?.abort()
      stopReloading()
    }
  }, [databaseId, showError])
  return (
    <Modal
      open
      centered
      width="min(1180px, calc(100vw - 32px))"
      className="room-database-detail-modal workspace-catalog-modal"
      styles={{ body: { maxHeight: '72vh', overflowY: 'auto', paddingRight: 8 } }}
      title={`Chi tiết database: ${database.databaseName}`}
      onCancel={onClose}
      footer={
        <button className="qx-btn" onClick={onClose}>
          Quay lại chọn database
        </button>
      }
    >
      <DatabaseInspector
        key={database.id}
        database={database}
        editable
        readOnly
        questionCount={questions.length}
        questionsPanel={
          <div className="room-database-questions">
            {loading ? (
              <p>Đang tải câu hỏi…</p>
            ) : questions.length ? (
              [...questions]
                .sort((a, b) => a.order - b.order)
                .map((q) => (
                  <section key={q.id} className="room-database-question">
                    <header className="room-question-heading">
                      <h3>Câu {q.order}</h3>
                      <span>{q.points} điểm</span>
                    </header>
                    <div className="room-question-content">
                      <span>Yêu cầu</span>
                      <p>{q.content}</p>
                    </div>
                    <details className="room-question-answer">
                      <summary>Đáp án và kết quả mong đợi</summary>
                      <pre className="qx-sql-block dark">
                        {q.referenceSql || '-- Chưa có SQL đáp án'}
                      </pre>
                      <ExpectedResult value={q.expectedResult} />
                    </details>
                  </section>
                ))
            ) : (
              <p>Database này chưa có câu hỏi đang mở.</p>
            )}
          </div>
        }
      />
    </Modal>
  )
}
