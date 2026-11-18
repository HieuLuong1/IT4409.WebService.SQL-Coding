import { useState } from 'react'
import { Modal } from 'antd'
import { blankQuestion, uid } from './model'
import type { Room } from './model'
import { SqlSourceEditor } from '@/features/databases/SqlSourceEditor'
import { blankDesign, downloadDesign, emptySql } from './design'
import type { RoomDesign, SqlDraft } from './design'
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
  const [draft, setDraft] = useState<Room>(() => ({
    ...structuredClone(initial),
    startsAt: localDateTime(initial.startsAt),
    endsAt: localDateTime(initial.endsAt),
  }))
  const [design, setDesign] = useState<RoomDesign>(() => structuredClone(initialDesign))
  const [sqlDrafts, setSqlDrafts] = useState<Record<string, SqlDraft>>(() =>
    Object.fromEntries(
      initial.databases.map((d) => [
        d.id,
        structuredClone(initialDesign.databaseSql[d.schemaName] || emptySql()),
      ]),
    ),
  )
  const designPayload = (): RoomDesign => ({
    ...design,
    databaseSql: Object.fromEntries(
      draft.databases.map((d) => [d.schemaName, sqlDrafts[d.id] || emptySql()]),
    ),
  })
  const [step, setStep] = useState(initialStep)
  const [selected, setSelected] = useState(0)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [jsonDrafts, setJsonDrafts] = useState<Record<string, string>>({})
  const question = draft.questions[selected]
  const update = <K extends keyof Room>(key: K, value: Room[K]) =>
    setDraft((previous) => ({ ...previous, [key]: value }))
  function validate(target: number) {
    if (target === 0) {
      if (!draft.name.trim() || !draft.code.trim()) return 'Hãy nhập tên và mã phòng.'
      if (design.mode === 'exam' && (!draft.startsAt || !draft.endsAt || !draft.duration))
        return 'Phòng thi cần giờ bắt đầu, giờ kết thúc và thời lượng làm bài.'
      if (design.mode !== 'unclassified' && (!design.topic.trim() || !design.creatorName.trim()))
        return 'Hãy khai báo chủ đề và người tạo trong bản thiết kế.'
      if (
        draft.duration !== null &&
        (!Number.isInteger(draft.duration) || draft.duration < 1 || draft.duration > 10080)
      )
        return 'Thời lượng phải từ 1 đến 10080 phút hoặc để trống.'
      if (draft.startsAt && draft.endsAt && draft.endsAt <= draft.startsAt)
        return 'Giờ kết thúc phải sau giờ bắt đầu.'
    }
    if (target === 1) {
      if (!draft.databases.length) return 'Hãy khai báo database đầu vào cho phòng.'
      if (draft.databases.length > 1) return 'Mỗi phòng sử dụng một database.'
      if (draft.databases.some((d) => !/^[a-z_][a-z0-9_]{0,99}$/.test(d.schemaName)))
        return 'Tên schema dùng chữ thường, số, dấu gạch dưới; không bắt đầu bằng số, tối đa 100 ký tự.'
      if (new Set(draft.databases.map((d) => d.schemaName)).size !== draft.databases.length)
        return 'Tên schema trong phòng bị trùng.'
    }
    if (target === 2) {
      if (!draft.questions.length) return 'Hãy thêm ít nhất một câu hỏi cho phòng.'
      if (draft.questions.reduce((sum, q) => sum + q.points, 0) > 999.99)
        return 'Tổng điểm của phòng không được vượt 999.99.'
      if (design.questionCount !== null && design.questionCount !== draft.questions.length)
        return `Bạn dự kiến ${design.questionCount} câu nhưng hiện có ${draft.questions.length} câu. Hãy điều chỉnh trước khi lưu.`
      if (
        draft.questions.some(
          (q) =>
            !q.content.trim() ||
            !q.referenceSql.trim() ||
            !Number.isFinite(q.points) ||
            q.points < 0 ||
            q.points > 999.99 ||
            !Number.isInteger(q.order) ||
            q.order < 1,
        )
      )
        return 'Mỗi câu cần nội dung, SQL đáp án, điểm từ 0 đến 999.99 và thứ tự nguyên dương.'
      if (new Set(draft.questions.map((q) => q.order)).size !== draft.questions.length)
        return 'Thứ tự câu hỏi không được trùng.'
    }
    return ''
  }
  async function save() {
    for (let target = 0; target < 3; target++) {
      const problem = validate(target)
      if (problem) {
        setStep(target)
        setError(problem)
        return
      }
    }
    let next: Room
    try {
      next = {
        ...draft,
        questions: draft.questions.map((q) => ({
          ...q,
          expectedResult:
            q.id in jsonDrafts
              ? jsonDrafts[q.id].trim()
                ? JSON.parse(jsonDrafts[q.id])
                : null
              : q.expectedResult,
        })),
      }
    } catch {
      setError('Kết quả mong đợi phải là JSON hợp lệ hoặc để trống.')
      setStep(2)
      return
    }
    setBusy(true)
    try {
      if (await onSave(next, designPayload())) onClose()
      else setError('Chưa lưu được. Xem thông báo lỗi từ backend để sửa dữ liệu rồi thử lại.')
    } finally {
      setBusy(false)
    }
  }
  return (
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
      className="qx-editor-modal"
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
            <p>Thông tin phòng, schema dữ liệu và câu hỏi SQL</p>
          </div>
        </div>
      }
    >
      <div className="qx-editor-steps">
        {['Thông tin phòng', 'Database của phòng', 'Câu hỏi & đáp án'].map((label, i) => (
          <button
            disabled={busy}
            key={label}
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
      <div className="qx-modal-body">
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
                <div className="qx-draft-notice">
                  <Icon name="edit" size={15} />
                  <span>
                    Loại phòng, chủ đề và người tạo bên dưới là bản thiết kế trên máy này; chưa đồng
                    bộ database.
                  </span>
                </div>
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
                      onClick={() => setDesign({ ...design, mode })}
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
                    Chủ đề / kịch bản {design.mode !== 'unclassified' && '*'}
                    <input
                      list="room-topic-options"
                      value={design.topic}
                      maxLength={200}
                      onChange={(e) => setDesign({ ...design, topic: e.target.value })}
                      placeholder="Đào vàng, Ai là triệu phú, Săn thỏ…"
                    />
                    <datalist id="room-topic-options">
                      <option value="Đào vàng" />
                      <option value="Ai là triệu phú" />
                      <option value="Săn thỏ" />
                    </datalist>
                  </label>
                  <label>
                    Người tạo (khai báo trong bản thiết kế) {design.mode !== 'unclassified' && '*'}
                    <input
                      value={design.creatorName}
                      maxLength={150}
                      onChange={(e) => setDesign({ ...design, creatorName: e.target.value })}
                      placeholder="Nhập họ tên giảng viên"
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
              <label>
                Mô tả tình huống
                <textarea
                  rows={4}
                  value={draft.description}
                  onChange={(e) => update('description', e.target.value)}
                />
              </label>
              <div className="qx-form-grid">
                <label>
                  Quyền truy cập
                  <select
                    value={draft.visibility}
                    onChange={(e) => update('visibility', e.target.value as Room['visibility'])}
                  >
                    <option value="public">Công khai</option>
                    <option value="private">Riêng tư · Yêu cầu mã phòng</option>
                  </select>
                </label>
                <label>
                  Trạng thái
                  <select value={draft.status} onChange={(e) => update('status', e.target.value)}>
                    <option value="open">Đang mở</option>
                    <option value="paused">Tạm dừng</option>
                    <option value="closed">Đã đóng</option>
                    {!['open', 'paused', 'closed'].includes(draft.status) && (
                      <option>{draft.status}</option>
                    )}
                  </select>
                </label>
              </div>
              <label>
                {design.mode === 'exam'
                  ? 'Thời lượng bài thi (phút) *'
                  : 'Thời lượng (phút, không bắt buộc)'}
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
              <div className="qx-form-grid">
                <label>
                  {design.mode === 'exam' ? 'Bắt đầu thi *' : 'Bắt đầu (không bắt buộc)'}
                  <input
                    type="datetime-local"
                    value={draft.startsAt?.slice(0, 16) || ''}
                    onChange={(e) => update('startsAt', e.target.value || null)}
                  />
                </label>
                <label>
                  {design.mode === 'exam' ? 'Kết thúc thi *' : 'Kết thúc (không bắt buộc)'}
                  <input
                    type="datetime-local"
                    value={draft.endsAt?.slice(0, 16) || ''}
                    onChange={(e) => update('endsAt', e.target.value || null)}
                  />
                </label>
              </div>
              <div className="qx-alert info">
                Lịch và thời lượng được kiểm tra khi vào phòng và nộp câu trả lời. Loại phòng lưu
                trong bản thiết kế trên máy này.
              </div>
            </section>
          )}
          {step === 1 && (
            <section className="qx-form-section">
              <div className="qx-section-line">
                <h3>Schema dùng trong phòng</h3>
                <button
                  className="qx-btn"
                  disabled={draft.databases.length >= 1}
                  onClick={() =>
                    update('databases', [
                      ...draft.databases,
                      { id: uid(), schemaName: '', note: '' },
                    ])
                  }
                >
                  <Icon name="plus" size={15} />
                  Thêm database
                </button>
              </div>
              <div className="qx-alert info">
                Tên schema và ghi chú lưu vào PostgreSQL. SQL cấu trúc/dữ liệu mẫu là bản thiết kế
                trên máy này, chưa tạo database hoặc nạp dữ liệu thật.
              </div>
              {draft.databases.map((database, i) => (
                <div className="qx-panel" key={database.id} style={{ marginTop: 12 }}>
                  <div className="qx-section-line">
                    <strong>Database {i + 1}</strong>
                    <button
                      className="qx-btn danger"
                      onClick={() =>
                        update(
                          'databases',
                          draft.databases.filter((d) => d.id !== database.id),
                        )
                      }
                    >
                      Bỏ database
                    </button>
                  </div>
                  <label>
                    Tên schema *
                    <input
                      value={database.schemaName}
                      maxLength={100}
                      placeholder="ecommerce_exam"
                      onChange={(e) =>
                        update(
                          'databases',
                          draft.databases.map((d) =>
                            d.id === database.id ? { ...d, schemaName: e.target.value } : d,
                          ),
                        )
                      }
                    />
                  </label>
                  <label>
                    Ghi chú
                    <textarea
                      rows={3}
                      value={database.note}
                      onChange={(e) =>
                        update(
                          'databases',
                          draft.databases.map((d) =>
                            d.id === database.id ? { ...d, note: e.target.value } : d,
                          ),
                        )
                      }
                    />
                  </label>
                  <SqlSourceEditor
                    value={sqlDrafts[database.id] || emptySql()}
                    disabled={busy}
                    onChange={(patch) =>
                      setSqlDrafts((previous) => ({
                        ...previous,
                        [database.id]: { ...(previous[database.id] || emptySql()), ...patch },
                      }))
                    }
                  />
                </div>
              ))}
              {!draft.databases.length && (
                <div className="qx-empty compact">Chưa khai báo schema cho phòng.</div>
              )}
            </section>
          )}
          {step === 2 && (
            <section className="qx-form-section">
              <div className="qx-section-line">
                <h3>Câu hỏi & SQL tham chiếu</h3>
                <button
                  className="qx-btn"
                  onClick={() => {
                    update('questions', [
                      ...draft.questions,
                      blankQuestion(Math.max(0, ...draft.questions.map((q) => q.order)) + 1),
                    ])
                    setSelected(draft.questions.length)
                  }}
                >
                  <Icon name="plus" size={15} />
                  Thêm câu hỏi
                </button>
              </div>
              <div className="qx-form-grid">
                <label>
                  Số câu hỏi dự kiến (bản thiết kế)
                  <input
                    type="number"
                    min={0}
                    max={200}
                    value={design.questionCount ?? ''}
                    placeholder="Có thể để trống"
                    onChange={(e) =>
                      setDesign({
                        ...design,
                        questionCount: e.target.value === '' ? null : Number(e.target.value),
                      })
                    }
                  />
                </label>
                <div className="qx-question-total">
                  <strong>{draft.questions.length}</strong>
                  <span>câu hỏi đã soạn · Số lượng thực tế được lưu theo danh sách</span>
                </div>
              </div>
              <div className="qx-question-tabs">
                {draft.questions.map((q, i) => (
                  <button
                    key={q.id}
                    className={selected === i ? 'selected' : ''}
                    onClick={() => setSelected(i)}
                  >
                    Câu {q.order}
                  </button>
                ))}
              </div>
              {question ? (
                <>
                  <div className="qx-question-order-actions">
                    <button
                      className="qx-btn"
                      disabled={selected === 0}
                      onClick={() => {
                        const qs = [...draft.questions]
                        ;[qs[selected], qs[selected - 1]] = [qs[selected - 1], qs[selected]]
                        update(
                          'questions',
                          qs.map((q, i) => ({ ...q, order: i + 1 })),
                        )
                        setSelected(selected - 1)
                      }}
                    >
                      ↑ Chuyển lên
                    </button>
                    <button
                      className="qx-btn"
                      disabled={selected === draft.questions.length - 1}
                      onClick={() => {
                        const qs = [...draft.questions]
                        ;[qs[selected], qs[selected + 1]] = [qs[selected + 1], qs[selected]]
                        update(
                          'questions',
                          qs.map((q, i) => ({ ...q, order: i + 1 })),
                        )
                        setSelected(selected + 1)
                      }}
                    >
                      ↓ Chuyển xuống
                    </button>
                  </div>
                  <label>
                    Nội dung câu hỏi *
                    <textarea
                      rows={4}
                      value={question.content}
                      onChange={(e) =>
                        update(
                          'questions',
                          draft.questions.map((q) =>
                            q.id === question.id ? { ...q, content: e.target.value } : q,
                          ),
                        )
                      }
                    />
                  </label>
                  <div className="qx-form-grid">
                    <label>
                      Thứ tự xuất hiện
                      <input
                        type="number"
                        min={1}
                        value={question.order}
                        onChange={(e) =>
                          update(
                            'questions',
                            draft.questions.map((q) =>
                              q.id === question.id ? { ...q, order: Number(e.target.value) } : q,
                            ),
                          )
                        }
                      />
                    </label>
                    <label>
                      Điểm
                      <input
                        type="number"
                        min={0}
                        max={999.99}
                        step="0.01"
                        value={question.points}
                        onChange={(e) =>
                          update(
                            'questions',
                            draft.questions.map((q) =>
                              q.id === question.id ? { ...q, points: Number(e.target.value) } : q,
                            ),
                          )
                        }
                      />
                    </label>
                  </div>
                  <label>
                    Trạng thái câu hỏi
                    <select
                      value={String(question.unlock)}
                      onChange={(e) =>
                        update(
                          'questions',
                          draft.questions.map((q) =>
                            q.id === question.id ? { ...q, unlock: e.target.value === 'true' } : q,
                          ),
                        )
                      }
                    >
                      <option value="true">Đã mở khóa</option>
                      <option value="false">Đang khóa</option>
                    </select>
                  </label>
                  <label>
                    SQL đáp án *
                    <textarea
                      className="qx-code-input"
                      rows={6}
                      value={question.referenceSql}
                      onChange={(e) =>
                        update(
                          'questions',
                          draft.questions.map((q) =>
                            q.id === question.id ? { ...q, referenceSql: e.target.value } : q,
                          ),
                        )
                      }
                    />
                  </label>
                  <div className="qx-answer-actions">
                    <button
                      className="qx-btn"
                      disabled
                      title="Cần API thực thi đáp án trong sandbox để trả kết quả thật"
                    >
                      <Icon name="play" size={15} />
                      Chạy đáp án (chờ tích hợp)
                    </button>
                    <span className="qx-muted">Chưa chạy SQL hoặc tự sinh kết quả.</span>
                  </div>
                  <label>
                    Kết quả mong đợi (JSON, không bắt buộc)
                    <textarea
                      className="qx-code-input"
                      rows={5}
                      value={
                        jsonDrafts[question.id] ??
                        (question.expectedResult === null
                          ? ''
                          : JSON.stringify(question.expectedResult, null, 2))
                      }
                      onChange={(e) =>
                        setJsonDrafts({ ...jsonDrafts, [question.id]: e.target.value })
                      }
                    />
                  </label>
                  <div className="qx-alert info">
                    SQL và kết quả mong đợi được lưu nguyên trạng, chưa chạy để đối soát tự động.
                    Câu đã có bài nộp không được xóa hoặc đổi nội dung/đáp án/điểm.
                  </div>
                  <button
                    className="qx-btn danger"
                    onClick={() => {
                      update(
                        'questions',
                        draft.questions.filter((q) => q.id !== question.id),
                      )
                      setSelected(Math.max(0, selected - 1))
                    }}
                  >
                    Bỏ câu hỏi này
                  </button>
                </>
              ) : (
                <div className="qx-empty compact">
                  Chưa có câu hỏi. Bấm Thêm câu hỏi để bắt đầu.
                </div>
              )}
            </section>
          )}
        </fieldset>
      </div>
      <div className="qx-modal-footer">
        <button
          className="qx-btn"
          disabled={busy}
          onClick={() =>
            downloadDesign(draft.code, {
              room: draft,
              design: designPayload(),
              notice:
                'Bản thiết kế; loại phòng, chủ đề, người tạo và SQL khởi tạo chưa lưu trên máy chủ.',
            })
          }
        >
          <Icon name="copy" size={14} />
          Xuất bản thiết kế
        </button>
        <div>
          <button
            disabled={busy}
            className="qx-btn"
            onClick={() => (step ? setStep(step - 1) : onClose())}
          >
            {step ? 'Quay lại' : 'Hủy bỏ'}
          </button>
          {step < 2 ? (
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
  )
}
