import { useState } from 'react'
import { useNavigate } from 'react-router'
import { Icon } from '@/components/queryx/Icon'
import { useWorkspace } from '@/hooks/useWorkspace'
import { apiError, workspaceApi } from '../model'

export function JoinRoomForm() {
  const [code, setCode] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const { notify } = useWorkspace()
  const navigate = useNavigate()
  return (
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
          setBusy(true)
          setError('')
          void workspaceApi
            .joinByCode(code)
            .then((attempt) => {
              notify(attempt.resumed ? 'Đã mở lại lượt làm bài của bạn.' : 'Đã tham gia phòng thi.')
              navigate(`/workspace/student/${attempt.roomId}`)
            })
            .catch((error) => setError(apiError(error)))
            .finally(() => setBusy(false))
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
            {busy ? 'Đang vào phòng…' : 'Vào phòng'}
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
  )
}
