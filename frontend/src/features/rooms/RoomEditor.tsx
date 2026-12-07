import { DatabaseInspector } from '@/features/databases/DatabaseInspector'
import { ExpectedResult } from '@/features/databases/ExpectedResult'
import { DropdownSelect } from '@/components/queryx/DropdownSelect'
import { useEffect, useRef, useState } from 'react'
import { Modal } from 'antd'
import { apiError, workspaceApi } from './model'
import type { Room, PracticeDatabase } from './model'
import { blankDesign } from './design'
import type { RoomDesign } from './design'
import { Icon } from '@/components/queryx/Icon'

function localDateTime(value: string | null) {
  if (!value) return null
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}T${String(date.getHours()).padStart(2, '0')}:${String(date.getMinutes()).padStart(2, '0')}`
}

export function RoomEditor({
  initial,
  initialStep = 0,
  initialDesign = blankDesign(),
  onClose,
  onSave,
}: {
  initial: Room
  initialStep?: number
  initialDesign?: RoomDesign
  onClose: () => void
  onSave: (room: Room, design: RoomDesign) => Promise<boolean>
}) {
  const databaseLocked =
    initial.canChangeDatabase === false ||
    (initial.attemptCount ?? initial.attempts?.length ?? 0) > 0
  const scrollBody = useRef<HTMLDivElement>(null)
  const [draft, setDraft] = useState<Room>(() => ({
    ...structuredClone(initial),
    status: initial.configuredStatus ?? initial.status,
    startsAt: localDateTime(initial.startsAt),
    endsAt: localDateTime(initial.endsAt),
  }))
  const [design, setDesign] = useState<RoomDesign>(() => structuredClone(initialDesign))
  const designPayload = (): RoomDesign => ({
    ...design,
    topic: draft.description,
    questionCount: draft.questions.length,
    databaseSql: {},
  })
  const [step, setStep] = useState(Math.min(initialStep, 1))
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [inspecting, setInspecting] = useState<PracticeDatabase | null>(null)
  useEffect(() => {
    if (scrollBody.current) scrollBody.current.scrollTop = 0
  }, [step, error])
  const [templates, setTemplates] = useState<PracticeDatabase[]>([])
  useEffect(() => {
    let active = true
    let latestRequest = 0
    async function refreshDatabases() {
      const request = ++latestRequest
      try {
        const [databases, questions] = await Promise.all([
          workspaceApi.databases(),
          workspaceApi.questions(),
        ])
        if (!active || request !== latestRequest) return
        setTemplates(databases)
        setDraft((previous) => {
          const database = databases.find((d) => d.id === previous.databases[0]?.id)
          if (!database) return previous
          return {
            ...previous,
            databases: [database],
            questions: questions.filter((q) => q.databaseId === database.id),
          }
        })
      } catch (e) {
        if (active && request === latestRequest) setError(apiError(e))
      }
    }
    const onFocus = () => void refreshDatabases()
    const onVisibilityChange = () => {
      if (document.visibilityState === 'visible') void refreshDatabases()
    }
    void refreshDatabases()
    window.addEventListener('focus', onFocus)
    document.addEventListener('visibilitychange', onVisibilityChange)
    return () => {
      active = false
      window.removeEventListener('focus', onFocus)
      document.removeEventListener('visibilitychange', onVisibilityChange)
    }
  }, [])
  const update = <K extends keyof Room>(key: K, value: Room[K]) =>
    setDraft((previous) => ({ ...previous, [key]: value }))
  async function selectDatabase(database: PracticeDatabase) {
    if (databaseLocked) return
    if (database.id === draft.databases[0]?.id) return
    setBusy(true)
    setError('')
    try {
      const questions = (await workspaceApi.questions()).filter((q) => q.databaseId === database.id)
      setDraft((previous) => ({ ...previous, databases: [database], questions }))
    } catch (e) {
      setError(apiError(e))
    } finally {
      setBusy(false)
    }
  }
  function validate(target: number) {
    if (target === 0) {
      if (!draft.name.trim() || !draft.code.trim()) return 'Hãy nhập tên và mã phòng.'
      if (design.mode === 'exam' && (!draft.startsAt || !draft.endsAt || !draft.duration))
        return 'Phòng thi cần giờ bắt đầu, giờ kết thúc và thời lượng làm bài.'
      if (!draft.description.trim()) return 'Hãy nhập chủ đề / kịch bản cho phòng.'
      if (
        draft.duration !== null &&
        (!Number.isInteger(draft.duration) || draft.duration < 1 || draft.duration > 10080)
      )
        return 'Thời lượng phải từ 1 đến 10080 phút hoặc để trống.'
      if (draft.startsAt && draft.endsAt && draft.endsAt <= draft.startsAt)
        return 'Giờ kết thúc phải sau giờ bắt đầu.'
    }
    return ''
  }
  async function save() {
    for (let target = 0; target < 2; target++) {
      const problem = validate(target)
      if (problem) {
        setStep(target)
        setError(problem)
        return
      }
    }
    setBusy(true)
    try {
      if (await onSave(draft, designPayload())) onClose()
      else setError('Chưa lưu được. Xem thông báo lỗi từ backend để sửa dữ liệu rồi thử lại.')
    } finally {
      setBusy(false)
    }
  }
  return (
    <>
      <Modal
        open
        centered
        onCancel={() => {
          if (!busy) onClose()
        }}
        closable={!busy}
        mask={{ closable: !busy }}
        footer={null}
        width="min(1040px, calc(100vw - 32px))"
        className="qx-editor-modal qx-room-metadata-editor"
        title={
          <div className="qx-modal-title">
            <span className="qx-square soft">
              <Icon name="room" />
            </span>
            <div>
              <h2>
                {initial.id.startsWith('new-') ? 'Tạo' : 'Chỉnh sửa'}{' '}
                {design.mode === 'exam'
                  ? 'phòng thi'
                  : design.mode === 'practice'
                    ? 'phòng luyện tập'
                    : 'phòng thực hành'}
              </h2>
            </div>
          </div>
        }
      >
        <div className="qx-editor-steps">
          {['Thông tin phòng', 'Database'].map((label, i) => (
            <button
              disabled={busy}
              key={label}
              aria-current={step === i ? 'step' : undefined}
              className={step === i ? 'active' : ''}
              onClick={() => {
                setStep(i)
                setError('')
              }}
            >
              <span>{i + 1}</span>
              {label}
            </button>
          ))}
        </div>
        <div
          className="qx-modal-body"
          ref={scrollBody}
          role="region"
          aria-label="Nội dung chỉnh sửa phòng"
        >
          <fieldset disabled={busy} style={{ border: 0, padding: 0, margin: 0, minWidth: 0 }}>
            {error && (
              <div className="qx-alert error" role="alert">
                {error}
              </div>
            )}
            {step === 0 && (
              <section className="qx-form-section">
                <h3>Thông tin & quyền truy cập</h3>
                <div className="qx-design-fields">
                  <div className="qx-mode-picker" aria-label="Loại phòng">
                    {(
                      [
                        ['practice', 'Luyện tập', 'Theo kịch bản và từng câu hỏi'],
                        ['exam', 'Phòng thi', 'Có lịch và thời lượng làm bài'],
                      ] as const
                    ).map(([mode, label, detail]) => (
                      <button
                        key={mode}
                        type="button"
                        aria-label={label}
                        aria-pressed={design.mode === mode}
                        className={design.mode === mode ? 'selected' : ''}
                        onClick={() => {
                          setDesign({ ...design, mode })
                          if (mode === 'practice')
                            setDraft((previous) => ({
                              ...previous,
                              duration: null,
                              startsAt: null,
                              endsAt: null,
                            }))
                        }}
                      >
                        <Icon name={mode === 'exam' ? 'exam' : 'room'} size={22} />
                        <span>
                          <strong>{label}</strong>
                          <small>{detail}</small>
                        </span>
                        {design.mode === mode && <Icon name="check" size={16} />}
                      </button>
                    ))}
                  </div>
                  {design.mode === 'unclassified' && (
                    <p className="qx-muted">
                      Phòng này chưa được phân loại. Hãy chọn một loại để hoàn thiện bản thiết kế.
                    </p>
                  )}
                  <div className="qx-form-grid">
                    <label>
                      Tên phòng *
                      <input
                        value={draft.name}
                        maxLength={255}
                        onChange={(e) => update('name', e.target.value)}
                      />
                    </label>
                    <label>
                      {design.mode === 'exam' ? 'Mã vào phòng thi *' : 'Mã phòng *'}
                      <input
                        value={draft.code}
                        maxLength={50}
                        onChange={(e) => update('code', e.target.value)}
                      />
                    </label>
                  </div>
                  <div className="qx-form-grid">
                    <label className="qx-field-full">
                      Chủ đề / kịch bản *
                      <textarea
                        rows={4}
                        value={draft.description}
                        maxLength={10000}
                        onChange={(e) => update('description', e.target.value)}
                        placeholder="Mô tả chủ đề và tình huống của phòng…"
                      />
                    </label>
                  </div>
                  <p className="qx-muted">
                    Thời gian tạo:{' '}
                    {initial.createdAt
                      ? new Date(initial.createdAt).toLocaleString('vi-VN')
                      : 'Được máy chủ ghi nhận khi lưu phòng.'}
                  </p>
                </div>
                <div className="qx-form-grid">
                  <label>
                    Quyền truy cập
                    <DropdownSelect
                      disabled={busy}
                      aria-label="Quyền truy cập"
                      value={draft.visibility}
                      onChange={(value) => update('visibility', value as Room['visibility'])}
                    >
                      <option value="public">Công khai</option>
                      <option value="private">Riêng tư · Yêu cầu mã phòng</option>
                    </DropdownSelect>
                  </label>
                  <label>
                    Trạng thái
                    <DropdownSelect
                      disabled={busy}
                      aria-label="Trạng thái"
                      value={draft.status}
                      onChange={(value) => update('status', value)}
                    >
                      <option value="open">Đang mở</option>
                      <option value="paused">Tạm dừng</option>
                      <option value="closed">Đã đóng</option>
                      {!['open', 'paused', 'closed'].includes(draft.status) && (
                        <option>{draft.status}</option>
                      )}
                    </DropdownSelect>
                  </label>
                </div>
                {design.mode === 'exam' && (
                  <section className="qx-exam-fields" aria-labelledby="room-exam-schedule-heading">
                    <h4 id="room-exam-schedule-heading">Lịch thi</h4>
                    <div className="qx-exam-grid">
                      <label>
                        Thời lượng bài thi (phút) *
                        <input
                          type="number"
                          min={1}
                          max={10080}
                          value={draft.duration ?? ''}
                          onChange={(e) =>
                            update('duration', e.target.value ? Number(e.target.value) : null)
                          }
                        />
                      </label>
                      <label>
                        Bắt đầu thi *
                        <input
                          type="datetime-local"
                          value={draft.startsAt?.slice(0, 16) || ''}
                          onChange={(e) => update('startsAt', e.target.value || null)}
                        />
                      </label>
                      <label>
                        Kết thúc thi *
                        <input
                          type="datetime-local"
                          value={draft.endsAt?.slice(0, 16) || ''}
                          onChange={(e) => update('endsAt', e.target.value || null)}
                        />
                      </label>
                    </div>
                  </section>
                )}
                <div className="qx-alert info">
                  Phòng thi có lịch và giới hạn thời gian. Phòng luyện tập dùng cùng luồng làm bài
                  SQL.
                </div>
              </section>
            )}
            {step === 1 && (
              <section className="qx-form-section">
                <label>
                  Database
                  <DropdownSelect
                    aria-label="Database"
                    disabled={busy || databaseLocked}
                    value={draft.databases[0]?.id || ''}
                    onChange={(value) => {
                      const database = templates.find((d) => d.id === value)
                      if (database) void selectDatabase(database)
                      else setDraft((previous) => ({ ...previous, databases: [], questions: [] }))
                    }}
                  >
                    <option value="">Chưa chọn database</option>
                    {templates.map((database) => (
                      <option key={database.id} value={database.id}>
                        {database.databaseName}
                      </option>
                    ))}
                  </DropdownSelect>
                </label>
                {databaseLocked && (
                  <p className="qx-muted">
                    Phòng đã có lượt làm, không thể đổi database. Bạn vẫn có thể xem chi tiết.
                  </p>
                )}
                {draft.databases[0] && (
                  <div className="qx-room-database-summary">
                    <strong className="room-database-name">
                      <Icon name="database" size={18} />
                      {draft.databases[0].databaseName}
                    </strong>
                    {draft.databases[0].note && <p>{draft.databases[0].note}</p>}
                    <span className="room-database-count">{draft.questions.length} câu hỏi</span>
                    <button
                      type="button"
                      className="qx-btn"
                      onClick={() => setInspecting(draft.databases[0])}
                    >
                      <Icon name="database" size={16} /> Xem chi tiết database
                    </button>
                  </div>
                )}
              </section>
            )}
          </fieldset>
        </div>
        <div className="qx-modal-footer" aria-label="Thao tác với phòng">
          <div>
            <button
              disabled={busy}
              className="qx-btn"
              onClick={() => {
                if (step) {
                  setStep(step - 1)
                  setError('')
                } else onClose()
              }}
            >
              {step ? 'Quay lại' : 'Hủy bỏ'}
            </button>
            {step < 1 ? (
              <button
                className="qx-btn primary"
                disabled={busy}
                onClick={() => {
                  const problem = validate(step)
                  if (problem) setError(problem)
                  else {
                    setStep(step + 1)
                    setError('')
                  }
                }}
              >
                Tiếp tục
              </button>
            ) : (
              <button className="qx-btn primary" disabled={busy} onClick={() => void save()}>
                {busy ? 'Đang lưu…' : 'Lưu phòng'}
              </button>
            )}
          </div>
        </div>
      </Modal>
      {inspecting && (
        <Modal
          open
          centered
          width="min(1180px, calc(100vw - 32px))"
          className="room-database-detail-modal"
          styles={{ body: { maxHeight: '72vh', overflowY: 'auto', paddingRight: 8 } }}
          title={`Chi tiết database: ${inspecting.databaseName}`}
          onCancel={() => setInspecting(null)}
          footer={
            <button className="qx-btn" onClick={() => setInspecting(null)}>
              Quay lại chọn database
            </button>
          }
        >
          <DatabaseInspector
            key={inspecting.id}
            database={inspecting}
            editable
            readOnly
            questionCount={draft.questions.length}
            questionsPanel={
              <div className="room-database-questions">
                {draft.questions.length ? (
                  [...draft.questions]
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
                  <p>Database này chưa có câu hỏi.</p>
                )}
              </div>
            }
          />
        </Modal>
      )}
    </>
  )
}
