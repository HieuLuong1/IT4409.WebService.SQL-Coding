import { useEffect, useRef, useState } from 'react'
import { Modal } from 'antd'
import { ExpectedResult } from '@/features/databases/ExpectedResult'
import { SqlResult } from '@/features/databases/SqlResult'
import type { SqlResultData } from './model'
import { apiError, workspaceApi, blankQuestion, uid } from './model'
import type { Room, PracticeDatabase } from './model'
import { SqlSourceEditor } from '@/features/databases/SqlSourceEditor'
import { blankDesign, downloadDesign, emptySql } from './design'
import type { RoomDesign, SqlDraft } from './design'
import { Icon } from '@/components/queryx/Icon'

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
  const scrollBody = useRef<HTMLDivElement>(null)
  const [draft, setDraft] = useState<Room>(() => structuredClone(initial))
  const [design, setDesign] = useState<RoomDesign>(() => structuredClone(initialDesign))
  const [sqlDrafts, setSqlDrafts] = useState<Record<string, SqlDraft>>(() =>
    Object.fromEntries(
      initial.databases.map((d) => [
        d.id,
        structuredClone(initialDesign.databaseSql[d.databaseName] || emptySql()),
      ]),
    ),
  )
  const designPayload = (): RoomDesign => ({
    ...design,
    topic: draft.description,
    databaseSql: Object.fromEntries(
      draft.databases.map((d) => [d.databaseName, sqlDrafts[d.id] || emptySql()]),
    ),
  })
  const [result, setResult] = useState<SqlResultData | null>(null)
  const [step, setStep] = useState(initialStep)
  const [selected, setSelected] = useState(0)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    if (scrollBody.current) scrollBody.current.scrollTop = 0
  }, [step, error])
  const [templates, setTemplates] = useState<PracticeDatabase[]>([])
  useEffect(() => {
    workspaceApi
      .databases()
      .then(setTemplates)
      .catch(() => {})
  }, [])
  const question = draft.questions[selected]
  const previewDatabase = draft.databases[0]
  const update = <K extends keyof Room>(key: K, value: Room[K]) =>
    setDraft((previous) => ({ ...previous, [key]: value }))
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
    if (target === 1) {
      if (draft.databases.some((d) => !/^[a-z_][a-z0-9_]{0,62}$/.test(d.databaseName)))
        return 'Tên database dùng chữ thường, số, dấu gạch dưới; không bắt đầu bằng số, tối đa 63 ký tự.'
      if (new Set(draft.databases.map((d) => d.databaseName)).size !== draft.databases.length)
        return 'Mỗi phòng chỉ dùng một DB mẫu.'
    }
    if (target === 2) {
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
  async function preview(databaseName: string, source: SqlDraft, query: string, answer = false) {
    setBusy(true)
    setError('')
    setResult(null)
    try {
      const setup =
        answer && question
          ? draft.questions
              .filter((q) => q.order < question.order)
              .sort((a, b) => a.order - b.order)
              .map((q) => q.referenceSql)
              .join('\n;\n')
          : ''
      const response = await workspaceApi.preview(
        databaseName,
        source.ddl,
        source.seed,
        setup ? `${setup}\n;\n${query}` : query,
        (() => {
          const database = draft.databases.find((d) => d.databaseName === databaseName)
          return database && !database.id.startsWith('new-') ? database.id : undefined
        })(),
      )
      setResult(answer ? null : response)
      if (answer && question) {
        if (response.truncated) {
          setError('Kết quả vượt 500 dòng. Hãy thu hẹp truy vấn trước khi lưu đáp án.')
        } else {
          update(
            'questions',
            draft.questions.map((q) =>
              q.id === question.id
                ? {
                    ...q,
                    expectedResult: { columns: response.columns, rows: response.rows },
                  }
                : q,
            ),
          )
        }
      }
    } catch (error) {
      setError(apiError(error))
    } finally {
      setBusy(false)
    }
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
    setBusy(true)
    try {
      if (await onSave(draft, designPayload())) onClose()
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
          </div>
        </div>
      }
    >
      <div className="qx-editor-steps">
        {['Thông tin phòng', 'Database sử dụng', 'Câu hỏi & đáp án'].map((label, i) => (
          <button
            disabled={busy}
            key={label}
            aria-current={step === i ? 'step' : undefined}
            className={step === i ? 'active' : ''}
            onClick={() => {
              setStep(i)
              setResult(null)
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
                Loại phòng được xác định từ thời lượng lưu trong database: có thời lượng là thi,
                không có là luyện tập. Chưa tự đóng bài hoặc tính vi phạm.
              </div>
            </section>
          )}
          {step === 1 && (
            <section className="qx-form-section">
              <div className="qx-section-line">
                <h3>DB mẫu dùng trong phòng</h3>
                <button
                  className="qx-btn"
                  disabled={draft.databases.length >= 1}
                  onClick={() =>
                    update('databases', [
                      ...draft.databases,
                      { id: uid(), databaseName: '', note: '' },
                    ])
                  }
                >
                  <Icon name="plus" size={15} />
                  Tạo DB mẫu mới
                </button>
              </div>
              <div className="qx-alert info">
                Supabase chỉ lưu tên và ghi chú DB mẫu. Cấu trúc bảng và dữ liệu thực tế được lưu
                trên PostgreSQL Docker.
              </div>
              <label>
                Dùng DB mẫu có sẵn
                <select
                  value={
                    draft.databases[0]?.id.startsWith('new-') ? '' : draft.databases[0]?.id || ''
                  }
                  onChange={(e) => {
                    const found = templates.find((d) => d.id === e.target.value)
                    if (found) update('databases', [found])
                  }}
                >
                  <option value="">Chọn database dùng chung</option>
                  {templates.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.databaseName}
                    </option>
                  ))}
                </select>
              </label>
              {draft.databases.map((database, i) => (
                <div className="qx-panel qx-database-form" key={database.id}>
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
                    Tên database *
                    <input
                      disabled={!database.id.startsWith('new-')}
                      value={database.databaseName}
                      maxLength={63}
                      placeholder="ecommerce_exam"
                      onChange={(e) =>
                        update(
                          'databases',
                          draft.databases.map((d) =>
                            d.id === database.id ? { ...d, databaseName: e.target.value } : d,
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
                  <button
                    className="qx-btn"
                    disabled={busy}
                    onClick={() =>
                      void preview(
                        database.databaseName,
                        sqlDrafts[database.id] || emptySql(),
                        'SELECT table_name FROM information_schema.tables WHERE table_schema = current_schema() ORDER BY table_name',
                      )
                    }
                  >
                    Tạo thử DB & kiểm tra bảng
                  </button>
                  {database.id.startsWith('new-') ? (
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
                  ) : (
                    <p className="qx-muted">
                      Cấu trúc và dữ liệu của DB này ở PostgreSQL Docker. Quản lý tại mục CSDL & Dữ
                      liệu mẫu.
                    </p>
                  )}
                </div>
              ))}
              {!draft.databases.length && (
                <div className="qx-empty compact">
                  Chưa ghi nhận database sử dụng. Bạn có thể bổ sung sau.
                </div>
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
                            q.id === question.id
                              ? { ...q, referenceSql: e.target.value, expectedResult: null }
                              : q,
                          ),
                        )
                      }
                    />
                  </label>
                  <label>
                    Database của câu hỏi
                    <input
                      readOnly
                      value={previewDatabase?.databaseName || 'Chưa ghi nhận DB sử dụng'}
                    />
                  </label>
                  {!previewDatabase && (
                    <div className="qx-alert info">
                      Chọn database sử dụng ở bước Database sử dụng trước khi chạy đáp án.
                    </div>
                  )}
                  <div className="qx-answer-actions">
                    <button
                      className="qx-btn"
                      disabled={busy || !previewDatabase || !question.referenceSql.trim()}
                      onClick={() => {
                        const database = previewDatabase
                        if (database)
                          void preview(
                            database.databaseName,
                            sqlDrafts[database.id] || emptySql(),
                            question.referenceSql,
                            true,
                          )
                      }}
                    >
                      <Icon name="play" size={15} />
                      Chạy SQL và dùng kết quả làm đáp án
                    </button>
                  </div>
                  <div className="qx-answer-preview">
                    <h4>Kết quả mong đợi</h4>
                    <p className="qx-muted">
                      Chạy SQL đáp án để xem và dùng bảng kết quả này làm đáp án.
                    </p>
                    <ExpectedResult value={question.expectedResult} />
                  </div>
                  <div className="qx-alert info">
                    Chạy đáp án để lấy kết quả thật từ Docker; kết quả mong đợi sẽ được điền tự
                    động. Câu đã có bài nộp không được xóa hoặc đổi nội dung/đáp án/điểm.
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
          {result && (
            <section className="qx-run-preview" aria-label="Kết quả chạy thử SQL">
              <h3>Kết quả chạy thử</h3>
              <SqlResult result={result} />
            </section>
          )}
        </fieldset>
      </div>
      <div className="qx-modal-footer" aria-label="Thao tác với phòng">
        <button
          className="qx-btn"
          disabled={busy}
          onClick={() =>
            downloadDesign(draft.code, {
              room: draft,
              design: designPayload(),
              notice:
                'Supabase lưu thông tin phòng và tên DB; cấu trúc/dữ liệu của DB mẫu nằm trên PostgreSQL Docker.',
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
            onClick={() => {
              if (step) {
                setStep(step - 1)
                setError('')
                setResult(null)
              } else onClose()
            }}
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
                  setResult(null)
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
