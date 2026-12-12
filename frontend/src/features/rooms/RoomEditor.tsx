import { PrerequisiteBadges } from '@/features/rooms/PrerequisiteBadges'
import { DatabaseCreator } from '@/features/databases/DatabaseCreator'
import { DatabaseInspector } from '@/features/databases/DatabaseInspector'
import { ExpectedResult } from '@/features/databases/ExpectedResult'
import { DropdownSelect } from '@/components/queryx/DropdownSelect'
import { useCallback, useEffect, useRef, useState } from 'react'
import { Modal, App as AntApp } from 'antd'
import {
  missingPrerequisites,
  prerequisiteClosure,
  questionPrompt,
  questionLabel,
} from './dependencies'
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
  const { modal } = AntApp.useApp()
  const showError = useCallback(
    (content: string) =>
      modal.error({ centered: true, title: 'Không thể thực hiện thao tác', content }),
    [modal],
  )
  const isNewRoom = initial.id.startsWith('new-')
  const selectionLocked = (initial.attemptCount ?? initial.attempts?.length ?? 0) > 0
  const scrollBody = useRef<HTMLDivElement>(null)
  const [draft, setDraft] = useState<Room>(() => ({
    ...structuredClone(initial),
    status: initial.configuredStatus ?? initial.status,
    startsAt: localDateTime(initial.startsAt),
    endsAt: localDateTime(initial.endsAt),
    questionIds: isNewRoom
      ? []
      : initial.questions.filter((q) => selectionLocked || q.unlock).map((q) => q.id),
    questionRevisions: Object.fromEntries(
      initial.questions.filter((q) => q.revision).map((q) => [q.id, q.revision!]),
    ),
  }))
  const [design, setDesign] = useState<RoomDesign>(() => structuredClone(initialDesign))
  const useGeneratedCode = isNewRoom && design.mode === 'practice' && draft.visibility === 'public'
  const designPayload = (): RoomDesign => ({
    ...design,
    topic: draft.description,
    questionCount: draft.questionIds?.length ?? 0,
    databaseSql: {},
  })
  const [step, setStep] = useState(Math.min(initialStep, 1))
  const [busy, setBusy] = useState(false)
  const [inspecting, setInspecting] = useState<PracticeDatabase | null>(null)
  useEffect(() => {
    if (scrollBody.current) scrollBody.current.scrollTop = 0
  }, [step])
  const selectedDatabaseId = draft.databases[0]?.id
  const selectedDatabaseRef = useRef(selectedDatabaseId)
  useEffect(() => {
    selectedDatabaseRef.current = selectedDatabaseId
  }, [selectedDatabaseId])
  const [inspectorQuestions, setInspectorQuestions] = useState<Room['questions']>([])
  const [inspectorLoading, setInspectorLoading] = useState(false)
  useEffect(() => {
    if (!inspecting) return
    let controller: AbortController | undefined
    const databaseId = inspecting.id
    function loadQuestions() {
      controller?.abort()
      const request = new AbortController()
      controller = request
      setInspectorLoading(true)
      workspaceApi
        .questions(databaseId, false, request.signal)
        .then((data) => {
          if (!request.signal.aborted) setInspectorQuestions(data.filter((q) => q.unlock))
        })
        .catch((e) => {
          if (!request.signal.aborted) showError(apiError(e))
        })
        .finally(() => {
          if (!request.signal.aborted) setInspectorLoading(false)
        })
    }
    const onVisible = () => {
      if (document.visibilityState === 'visible') loadQuestions()
    }
    loadQuestions()
    window.addEventListener('focus', loadQuestions)
    document.addEventListener('visibilitychange', onVisible)
    return () => {
      controller?.abort()
      window.removeEventListener('focus', loadQuestions)
      document.removeEventListener('visibilitychange', onVisible)
    }
  }, [inspecting, showError])
  const [templates, setTemplates] = useState<PracticeDatabase[]>([])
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
  }, [selectionLocked, showError])
  const update = <K extends keyof Room>(key: K, value: Room[K]) =>
    setDraft((previous) => ({ ...previous, [key]: value }))
  async function selectDatabase(database: PracticeDatabase) {
    if (selectionLocked) return
    if (database.id === draft.databases[0]?.id) return
    setBusy(true)
    try {
      const questions = (await workspaceApi.questions(database.id, true)).filter(
        (q) => q.databaseId === database.id && q.unlock,
      )
      setDraft((previous) => ({
        ...previous,
        databases: [database],
        questions,
        questionIds: [],
        questionRevisions: {},
      }))
    } catch (e) {
      showError(apiError(e))
    } finally {
      setBusy(false)
    }
  }
  function requestQuestions(ids: string[], acceptLatest = false) {
    const removed = (draft.questionIds ?? []).filter((id) => !ids.includes(id))
    const affected = ids.filter((id) =>
      prerequisiteClosure(draft.questions, [id]).some((parent) => removed.includes(parent)),
    )
    if (removed.length) {
      const prerequisiteRemoved = draft.questions.some(
        (q) =>
          !removed.includes(q.id) &&
          prerequisiteClosure(draft.questions, [q.id]).some((parent) => removed.includes(parent)),
      )
      const nextIds = ids.filter((id) => !affected.includes(id))
      modal.confirm({
        centered: true,
        width: 600,
        title: prerequisiteRemoved || affected.length ? 'Bỏ câu tiên quyết?' : 'Bỏ chọn câu hỏi?',
        content: (
          <div className="question-dependency-dialog">
            <p>
              Bạn đang bỏ chọn {removed.map((id) => questionLabel(draft.questions, id)).join(', ')}.
            </p>
            {affected.length > 0 ? (
              <>
                <p>
                  Các câu dưới đây phụ thuộc trực tiếp hoặc gián tiếp vào câu vừa bỏ và cũng sẽ bị
                  bỏ khỏi đề:
                </p>
                <ul>
                  {affected.map((id) => (
                    <li key={id}>
                      <strong>{questionLabel(draft.questions, id)}</strong>
                      <span>{draft.questions.find((q) => q.id === id)?.content}</span>
                    </li>
                  ))}
                </ul>
              </>
            ) : (
              <p>Không có câu phụ thuộc nào còn được chọn trong đề.</p>
            )}
            <p>Lựa chọn mới sẽ áp dụng cho phòng khi bấm Lưu phòng.</p>
          </div>
        ),
        okText: affected.length ? 'Bỏ cả nhóm phụ thuộc' : 'Bỏ chọn',
        cancelText: 'Giữ nguyên',
        onOk: () => chooseQuestions(nextIds, acceptLatest),
      })
      return
    }
    const absent = missingPrerequisites(draft.questions, ids)
    if (absent.length) {
      const unavailable = absent.some((id) => !draft.questions.some((q) => q.id === id && q.unlock))
      const content = (
        <div className="question-dependency-dialog">
          <p>Các câu đã chọn cần thêm:</p>
          <ul>
            {absent.map((id) => (
              <li key={id}>
                <strong>{questionLabel(draft.questions, id)}</strong>
                <span>
                  {draft.questions.find((q) => q.id === id)?.content ??
                    'Không có trong danh sách câu đang mở.'}
                </span>
              </li>
            ))}
          </ul>
          {unavailable && <p>Có câu tiên quyết đang khóa hoặc không còn trong danh sách.</p>}
        </div>
      )
      const dropDependent = () =>
        chooseQuestions(
          ids.filter(
            (id) =>
              !prerequisiteClosure(draft.questions, [id]).some((parent) => absent.includes(parent)),
          ),
          acceptLatest,
        )
      if (unavailable) {
        modal.warning({
          centered: true,
          width: 600,
          title: 'Chưa thể chọn câu hỏi',
          content,
          okText: 'Bỏ câu phụ thuộc',
          onOk: dropDependent,
        })
      } else {
        modal.confirm({
          centered: true,
          width: 600,
          title: 'Bổ sung câu tiên quyết?',
          content,
          okText: 'Bổ sung và chọn',
          cancelText: 'Bỏ câu phụ thuộc',
          onOk: () => chooseQuestions([...new Set([...ids, ...absent])], acceptLatest),
          onCancel: dropDependent,
        })
      }
      return
    }
    const added = ids.filter((id) => !draft.questionIds?.includes(id))
    const required = [
      ...new Set(
        added.flatMap((id) =>
          prerequisiteClosure(draft.questions, [id]).filter((parent) => parent !== id),
        ),
      ),
    ]
    if (required.length) {
      modal.confirm({
        centered: true,
        width: 600,
        title: 'Xác nhận câu tiên quyết',
        content: (
          <div className="question-dependency-dialog">
            <p>Câu vừa chọn có các tiên quyết sau. Giữ đầy đủ các câu này trong đề:</p>
            <ul>
              {required.map((id) => (
                <li key={id}>
                  <strong>{questionLabel(draft.questions, id)}</strong>
                  <span>{draft.questions.find((q) => q.id === id)?.content}</span>
                </li>
              ))}
            </ul>
          </div>
        ),
        okText: 'Xác nhận chọn',
        cancelText: 'Hủy chọn',
        onOk: () => chooseQuestions(ids, acceptLatest),
      })
      return
    }
    chooseQuestions(ids, acceptLatest)
  }
  const missing = missingPrerequisites(draft.questions, draft.questionIds ?? [])
  function chooseQuestions(ids: string[], acceptLatest = false) {
    setDraft((previous) => ({
      ...previous,
      questionIds: ids,
      questionRevisions: Object.fromEntries(
        previous.questions
          .filter((q) => ids.includes(q.id) && q.revision)
          .map((q) => [
            q.id,
            !acceptLatest && previous.questionIds?.includes(q.id)
              ? (previous.questionRevisions?.[q.id] ?? q.revision!)
              : q.revision!,
          ]),
      ),
    }))
  }
  function validate(target: number) {
    if (target === 0) {
      if (!draft.name.trim()) return 'Hãy nhập tên phòng.'
      if (!useGeneratedCode && !draft.code.trim()) return 'Hãy nhập mã phòng.'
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
    if (target === 1 && draft.databases.length && !selectionLocked) {
      if (!draft.questionIds?.length)
        return design.mode === 'exam'
          ? 'Chọn ít nhất một câu hỏi cho đề thi.'
          : 'Chọn ít nhất một câu hỏi cho phòng luyện tập.'
      if (missing.length) return 'Bộ đề thiếu câu tiên quyết. Hãy bổ sung hoặc bỏ câu phụ thuộc.'
      const chosen = draft.questions.filter((q) => draft.questionIds?.includes(q.id))
      if (chosen.length !== draft.questionIds.length)
        return 'Có câu đã bị khóa hoặc không còn trong danh sách. Hãy chọn lại.'
      if (
        chosen.some(
          (q) =>
            q.revision &&
            draft.questionRevisions?.[q.id] &&
            q.revision !== draft.questionRevisions[q.id],
        )
      )
        return 'Có câu đã được cập nhật. Hãy bỏ chọn rồi chọn lại câu đó.'
    }
    return ''
  }
  async function save() {
    for (let target = 0; target < 2; target++) {
      const problem = validate(target)
      if (problem) {
        setStep(target)
        if (target === 1 && missing.length) requestQuestions(draft.questionIds ?? [])
        else showError(problem)
        return
      }
    }
    setBusy(true)
    try {
      const room = useGeneratedCode ? { ...draft, code: initial.code } : draft
      if (await onSave(room, designPayload())) onClose()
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
        className="qx-editor-modal qx-room-metadata-editor workspace-catalog-modal"
        title={
          <div className="qx-modal-title">
            <span className="qx-square soft">
              <Icon name="room" />
            </span>
            <div>
              <h2>
                {isNewRoom ? 'Tạo' : 'Chỉnh sửa'}{' '}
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
              onClick={() => setStep(i)}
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
                    <label className={useGeneratedCode ? 'qx-field-full' : undefined}>
                      Tên phòng *
                      <input
                        value={draft.name}
                        maxLength={255}
                        onChange={(e) => update('name', e.target.value)}
                      />
                    </label>
                    {!useGeneratedCode && (
                      <label>
                        {design.mode === 'exam' ? 'Mã vào phòng thi *' : 'Mã phòng *'}
                        <input
                          value={draft.code}
                          maxLength={50}
                          onChange={(e) => update('code', e.target.value)}
                        />
                      </label>
                    )}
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
                    disabled={busy || selectionLocked}
                    value={draft.databases[0]?.id || ''}
                    onChange={(value) => {
                      const database = templates.find((d) => d.id === value)
                      if (database) void selectDatabase(database)
                      else
                        setDraft((previous) => ({
                          ...previous,
                          databases: [],
                          questions: [],
                          questionIds: [],
                          questionRevisions: {},
                        }))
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
                {selectionLocked && (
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
                    <DatabaseCreator database={draft.databases[0]} />
                    <span className="room-database-count">
                      {selectionLocked
                        ? `${draft.questions.length} câu trong phòng`
                        : `${draft.questions.length} câu trong database · ${draft.questionIds?.length ?? 0} câu đã chọn`}
                    </span>
                    <button
                      type="button"
                      className="qx-btn"
                      onClick={() => {
                        setInspectorQuestions([])
                        setInspecting(draft.databases[0])
                      }}
                    >
                      <Icon name="database" size={16} /> Xem chi tiết database
                    </button>
                  </div>
                )}
                {draft.databases[0] && (
                  <section
                    className="room-question-picker"
                    aria-label={
                      design.mode === 'exam'
                        ? 'Chọn câu hỏi cho phòng thi'
                        : 'Chọn câu hỏi cho phòng luyện tập'
                    }
                  >
                    <div className="qx-section-line">
                      <h3>{selectionLocked ? 'Đề đã lưu' : 'Chọn câu hỏi'}</h3>
                      <span>
                        {draft.questionIds?.length ?? 0} câu ·{' '}
                        {draft.questions
                          .filter((q) => draft.questionIds?.includes(q.id))
                          .reduce((sum, q) => sum + Number(q.points), 0)}{' '}
                        điểm
                      </span>
                    </div>
                    {selectionLocked ? (
                      <p className="qx-muted">
                        Phòng đã có lượt làm, không thể thay đổi danh sách câu hỏi.
                      </p>
                    ) : (
                      <>
                        <p className="qx-muted">
                          Chọn câu hỏi và bổ sung đầy đủ các câu tiên quyết.
                        </p>
                        <div className="room-question-picker-actions">
                          <button
                            type="button"
                            className="qx-btn"
                            onClick={() =>
                              requestQuestions(
                                draft.questions.map((q) => q.id),
                                true,
                              )
                            }
                          >
                            Chọn tất cả
                          </button>
                          <button
                            type="button"
                            className="qx-btn"
                            onClick={() => requestQuestions([])}
                          >
                            Bỏ chọn tất cả
                          </button>
                        </div>
                      </>
                    )}
                    {!draft.questions.length && <p>Database chưa có câu hỏi đang mở.</p>}
                    <div className="room-question-picker-list">
                      {[...draft.questions]
                        .sort((a, b) => a.order - b.order)
                        .map((q) => (
                          <label key={q.id} className="room-question-picker-item">
                            <input
                              type="checkbox"
                              aria-label={`Chọn câu ${q.order}: ${q.content}`}
                              checked={draft.questionIds?.includes(q.id) ?? false}
                              disabled={selectionLocked || busy}
                              onChange={(e) =>
                                requestQuestions(
                                  e.target.checked
                                    ? [...(draft.questionIds ?? []), q.id]
                                    : (draft.questionIds ?? []).filter((id) => id !== q.id),
                                )
                              }
                            />
                            <span className="room-question-picker-text">
                              <span className="room-question-picker-heading">
                                <strong>
                                  Câu {q.order} · {q.points} điểm
                                </strong>
                                <PrerequisiteBadges questions={draft.questions} question={q} />
                              </span>
                              <span className="room-question-picker-content">
                                {questionPrompt(q)}
                              </span>
                            </span>
                          </label>
                        ))}
                    </div>
                  </section>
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
                if (step) setStep(step - 1)
                else onClose()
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
                  if (problem) showError(problem)
                  else setStep(step + 1)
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
          className="room-database-detail-modal workspace-catalog-modal"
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
            questionCount={inspectorQuestions.length}
            questionsPanel={
              <div className="room-database-questions">
                {inspectorLoading ? (
                  <p>Đang tải câu hỏi…</p>
                ) : inspectorQuestions.length ? (
                  [...inspectorQuestions]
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
      )}
    </>
  )
}
