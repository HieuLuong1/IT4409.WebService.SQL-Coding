import { useEffect, useRef, useState, type Dispatch, type SetStateAction } from 'react'
import { apiError } from '@/api/errors'
import { workspaceApi } from '@/features/workspace/api'
import type { PracticeDatabase, Room } from '@/features/workspace/types'

/** Gọi lại `load` mỗi khi cửa sổ được focus hoặc tab hiện lại. Trả về hàm gỡ đăng ký. */
export function reloadOnReturn(load: () => void) {
  const onVisible = () => {
    if (document.visibilityState === 'visible') load()
  }
  window.addEventListener('focus', load)
  document.addEventListener('visibilitychange', onVisible)
  return () => {
    window.removeEventListener('focus', load)
    document.removeEventListener('visibilitychange', onVisible)
  }
}

/**
 * Danh sách database mẫu, nạp lại khi người dùng quay về tab (có thể vừa sửa ở tab khác).
 * Database và câu hỏi đang chọn trong bản nháp được cập nhật theo dữ liệu mới,
 * nhưng phiên bản câu đã chọn vẫn giữ nguyên để phát hiện câu bị sửa.
 */
export function useDatabaseTemplates({
  selectedDatabaseId,
  selectionLocked,
  setDraft,
  showError,
}: {
  selectedDatabaseId: string | undefined
  selectionLocked: boolean
  setDraft: Dispatch<SetStateAction<Room>>
  showError: (message: string) => void
}) {
  const [templates, setTemplates] = useState<PracticeDatabase[]>([])
  const selectedDatabaseRef = useRef(selectedDatabaseId)
  useEffect(() => {
    selectedDatabaseRef.current = selectedDatabaseId
  }, [selectedDatabaseId])
  useEffect(() => {
    let active = true
    let latestRequest = 0
    async function refreshDatabases() {
      const request = ++latestRequest
      const databaseId = selectedDatabaseRef.current
      try {
        const [databases, questions] = await Promise.all([
          workspaceApi.databases(),
          databaseId && !selectionLocked
            ? workspaceApi.questions(databaseId, true)
            : Promise.resolve([]),
        ])
        if (!active || request !== latestRequest) return
        setTemplates(databases)
        setDraft((previous) => {
          const database = databases.find((d) => d.id === previous.databases[0]?.id)
          if (!database || database.id !== databaseId) return previous
          return {
            ...previous,
            databases: [database],
            questions: selectionLocked
              ? previous.questions
              : questions.filter((q) => q.databaseId === database.id && q.unlock),
            questionIds: previous.questionIds,
            questionRevisions: {
              ...Object.fromEntries(
                questions
                  .filter((q) => previous.questionIds?.includes(q.id) && q.revision)
                  .map((q) => [q.id, q.revision!]),
              ),
              ...previous.questionRevisions,
            },
          }
        })
      } catch (e) {
        if (active && request === latestRequest) showError(apiError(e))
      }
    }
    void refreshDatabases()
    const stopReloading = reloadOnReturn(() => void refreshDatabases())
    return () => {
      active = false
      stopReloading()
    }
  }, [selectionLocked, setDraft, showError])
  return templates
}
