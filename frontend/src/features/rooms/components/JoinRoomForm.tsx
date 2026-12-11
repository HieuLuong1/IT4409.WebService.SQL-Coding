import { useState } from 'react'
import type { ReactNode } from 'react'
import { useNavigate } from 'react-router'
import { Icon } from '@/components/queryx/Icon'
import { useWorkspace } from '@/features/workspace/useWorkspace'
import { apiError } from '@/api/errors'
import { workspaceApi } from '@/features/workspace/api'

export function JoinRoomForm({
  loadingRoom = false,
  children,
}: {
  loadingRoom?: boolean
  children?: ReactNode
}) {
  const [code, setCode] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')
  const { notify } = useWorkspace()
  const navigate = useNavigate()
  const busy = submitting || loadingRoom
  const showWaitingMessage = loadingRoom || (submitting && children != null)
  return (
    <>
      <section className="qx-panel qx-join-room">
        <div>
          <span className="qx-eyebrow">THAM GIA PHÒNG THI</span>
          <h2>
            <Icon name="login" /> Vào phòng bằng mã
          </h2>
          <p className="qx-muted">Nhập mã giảng viên cung cấp để bắt đầu hoặc tiếp tục bài làm.</p>
        </div>
        <form
          onSubmit={(event) => {
            event.preventDefault()
            if (busy || !code.trim()) return
            setSubmitting(true)
            setError('')
            void workspaceApi
              .joinByCode(code)
              .then((attempt) => {
                notify(
                  attempt.resumed ? 'Đã mở lại lượt làm bài của bạn.' : 'Đã tham gia phòng thi.',
                )
                navigate(`/workspace/student/${attempt.roomId}`)
              })
              .catch((error) => setError(apiError(error)))
              .finally(() => setSubmitting(false))
          }}
        >
          <label className="qx-field-label" htmlFor="join-room-code">
            Mã phòng
          </label>
          <div className="qx-join-controls">
            <input
              id="join-room-code"
              placeholder="Ví dụ: QX-AB12CD34"
              value={code}
              autoComplete="off"
              maxLength={50}
              required
              disabled={busy}
              onChange={(event) => setCode(event.target.value.toUpperCase())}
            />
            <button className="qx-btn primary" type="submit" disabled={busy || !code.trim()}>
              {submitting && !showWaitingMessage ? 'Đang vào phòng…' : 'Vào phòng'}
              <Icon name="arrow" size={16} />
            </button>
          </div>
          {error && (
            <p className="qx-inline-error" role="alert">
              {error}
            </p>
          )}
        </form>
      </section>
      {showWaitingMessage ? (
        <div className="qx-panel qx-empty compact" role="status">
          Đang vào phòng…
        </div>
      ) : (
        children
      )}
    </>
  )
}
