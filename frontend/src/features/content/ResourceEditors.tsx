import './workspace-catalog.css'
import { PrerequisiteBadges } from '@/features/rooms/PrerequisiteBadges'
import { prerequisiteClosure, questionPrompt, questionLabel } from '@/features/rooms/dependencies'
import { DropdownSelect } from '@/components/queryx/DropdownSelect'
import { useEffect, useState } from 'react'
import { Modal, App as AntApp } from 'antd'
import { Icon } from '@/components/queryx/Icon'
import { SqlSourceEditor } from '@/features/databases/SqlSourceEditor'
import { ExpectedResult } from '@/features/databases/ExpectedResult'
import { SqlResult } from '@/features/databases/SqlResult'
import { emptySql } from '@/features/rooms/design'
import { apiError, workspaceApi } from '@/features/rooms/model'
import type { PracticeDatabase, Question, SqlResultData } from '@/features/rooms/model'

export function DatabaseEditor({
  initial,
  onClose,
  onSaved,
}: {
  initial?: PracticeDatabase
  onClose: () => void
  onSaved: () => void
}) {
  const [name, setName] = useState(initial?.databaseName || '')
  const [note, setNote] = useState(initial?.note || '')
  const [source, setSource] = useState(emptySql)
  const [result, setResult] = useState<SqlResultData | null>(null)
  const { modal } = AntApp.useApp()
  const [error, setError] = useState('')
  useEffect(() => {
    if (!error) return
    modal.error({ centered: true, title: 'Không thể thực hiện thao tác', content: error })
    setError('')
  }, [error, modal])
  const [busy, setBusy] = useState(false)
  async function save() {
    setError('')
    if (!/^[a-z_][a-z0-9_]{0,62}$/.test(name))
      return setError(
        'Tên DB dùng chữ thường, số và gạch dưới; tối đa 63 ký tự, không bắt đầu bằng số.',
      )
    setBusy(true)
    try {
      if (initial) await workspaceApi.updateDatabase({ ...initial, note })
      else
        await workspaceApi.createDatabase({
          databaseName: name,
          note,
          ddl: source.ddl,
          seed: source.seed,
        })
      onSaved()
      onClose()
    } catch (e) {
      setError(apiError(e))
    } finally {
      setBusy(false)
    }
  }
  async function check() {
    setBusy(true)
    setError('')
    try {
      setResult(
        await workspaceApi.preview(
          name,
          source.ddl,
          source.seed,
          "SELECT table_schema, table_name FROM information_schema.tables WHERE table_schema NOT IN ('pg_catalog','information_schema') ORDER BY table_schema, table_name",
        ),
      )
    } catch (e) {
      setError(apiError(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <Modal
      open
      centered
      className="qx-editor-modal resource-modal workspace-catalog-modal"
      width="min(960px, calc(100vw - 32px))"
      footer={null}
      onCancel={() => {
        if (!busy) onClose()
      }}
      closable={!busy}
      mask={{ closable: !busy }}
      title={
        <div className="qx-modal-title">
          <Icon name="database" size={22} />
          <h2>{initial ? 'Chỉnh sửa database' : 'Tạo database'}</h2>
        </div>
      }
    >
      <div className="qx-modal-body" role="region" aria-label="Nội dung database">
        <fieldset disabled={busy} style={{ border: 0, margin: 0, padding: 0, minWidth: 0 }}>
          <section className="qx-form-section">
            <label>
              Tên database *
              <input
                value={name}
                disabled={!!initial}
                onChange={(e) => setName(e.target.value)}
                maxLength={63}
              />
            </label>
            <label>
              Ghi chú
              <textarea
                value={note}
                onChange={(e) => setNote(e.target.value)}
                rows={3}
                maxLength={5000}
              />
            </label>
            {!initial && (
              <>
                <SqlSourceEditor
                  value={source}
                  disabled={busy}
                  onChange={(patch) => setSource({ ...source, ...patch })}
                />
                <button className="qx-btn" onClick={() => void check()} disabled={busy}>
                  Kiểm tra SQL đầu vào
                </button>
              </>
            )}
            <SqlResult result={result} />
          </section>
        </fieldset>
      </div>
      <div className="qx-modal-footer">
        <div>
          <button className="qx-btn" disabled={busy} onClick={onClose}>
            Hủy bỏ
          </button>
          <button className="qx-btn primary" disabled={busy} onClick={() => void save()}>
            {busy ? 'Đang lưu…' : initial ? 'Lưu database' : 'Tạo database'}
          </button>
        </div>
      </div>
    </Modal>
  )
}

export function QuestionEditor({
  initial,
  databases,
  databaseLocked = false,
  questions = [],
  onClose,
  onSaved,
}: {
  initial: Question
  databases: PracticeDatabase[]
  questions?: Question[]
  databaseLocked?: boolean
  onClose: () => void
  onSaved: () => void
}) {
  const [draft, setDraft] = useState(() => ({
    ...structuredClone(initial),
    prerequisiteIds: initial.prerequisiteIds ?? [],
    dependenciesConfirmed: !initial.prerequisiteIds?.length,
  }))
  const isNew = initial.id.startsWith('new-')
  const databaseId = draft.databaseId || ''
  const { modal } = AntApp.useApp()
  const [error, setError] = useState('')
  useEffect(() => {
    if (!error) return
    modal.error({ centered: true, title: 'Không thể thực hiện thao tác', content: error })
    setError('')
  }, [error, modal])
  const [busy, setBusy] = useState(false)
  const sameDatabaseQuestions = questions.filter(
    (q) => q.databaseId === databaseId && q.id !== draft.id,
  )
  const prerequisiteOptions = sameDatabaseQuestions
    .filter((q) => q.order < draft.order)
    .sort((a, b) => a.order - b.order)
  const contextIds = prerequisiteClosure(sameDatabaseQuestions, draft.prerequisiteIds)
  function changePrerequisites(ids: string[]) {
    setDraft({
      ...draft,
      prerequisiteIds: ids,
      dependenciesConfirmed: true,
      expectedResult: null,
      previewToken: undefined,
    })
  }
  function prerequisiteDetails(ids: string[]) {
    return (
      <div className="question-dependency-dialog">
        <ul>
          {ids.map((id) => (
            <li key={id}>
              <strong>{questionLabel(sameDatabaseQuestions, id)}</strong>
              <span>
                {sameDatabaseQuestions.find((q) => q.id === id)?.content ??
                  'Câu hỏi không còn trong database.'}
              </span>
            </li>
          ))}
        </ul>
      </div>
    )
  }
  function requestPrerequisite(id: string, checked: boolean) {
    if (!checked) {
      const affected = draft.prerequisiteIds.filter((root) =>
        prerequisiteClosure(sameDatabaseQuestions, [root]).includes(id),
      )
      const remaining = draft.prerequisiteIds.filter((root) => !affected.includes(root))
      const dependents = affected.filter((root) => root !== id)
      if (dependents.length) {
        modal.confirm({
          centered: true,
          width: 600,
          title: 'Bỏ câu tiên quyết?',
          content: (
            <>
              <p>Các câu sau đang cần {questionLabel(sameDatabaseQuestions, id)}:</p>
              {prerequisiteDetails(dependents)}
            </>
          ),
          okText: 'Bỏ cả nhóm phụ thuộc',
          cancelText: 'Giữ câu tiên quyết',
          onOk: () => changePrerequisites(remaining),
        })
      } else changePrerequisites(remaining)
      return
    }
    const ids = [...new Set([...draft.prerequisiteIds, id])]
    const closure = prerequisiteClosure(sameDatabaseQuestions, ids)
    const unavailable = closure.filter(
      (parent) =>
        !sameDatabaseQuestions.some((q) => q.id === parent && q.order < draft.order && q.unlock),
    )
    if (unavailable.length) {
      modal.warning({
        centered: true,
        width: 600,
        title: 'Chưa thể chọn câu tiên quyết',
        content: (
          <>
            <p>Có câu đang khóa hoặc không đứng trước câu đang soạn.</p>
            {prerequisiteDetails(unavailable)}
          </>
        ),
        okText: 'Đã hiểu',
      })
      return
    }
    const required = prerequisiteClosure(sameDatabaseQuestions, [id]).filter(
      (parent) => parent !== id,
    )
    const additional = required.filter((parent) => !contextIds.includes(parent))
    if (required.length) {
      modal.confirm({
        centered: true,
        width: 600,
        title: additional.length ? 'Bổ sung câu tiên quyết?' : 'Xác nhận câu tiên quyết',
        content: (
          <>
            <p>
              {questionLabel(sameDatabaseQuestions, id)} phụ thuộc các câu dưới đây. Các câu này
              được giữ trong chuỗi chạy trước.
            </p>
            {prerequisiteDetails(required)}
          </>
        ),
        okText: additional.length ? 'Bổ sung và chọn' : 'Xác nhận chọn',
        cancelText: 'Hủy chọn',
        onOk: () => changePrerequisites(ids),
      })
    } else changePrerequisites(ids)
  }
  function requestIndependent(checked: boolean) {
    const apply = () =>
      setDraft({
        ...draft,
        prerequisiteIds: [],
        dependenciesConfirmed: checked,
        expectedResult: null,
        previewToken: undefined,
      })
    if (checked && draft.prerequisiteIds.length) {
      modal.confirm({
        centered: true,
        width: 600,
        title: 'Chuyển thành câu độc lập?',
        content: (
          <>
            <p>Toàn bộ câu tiên quyết đang chọn sẽ được bỏ. Cần chạy lại SQL đáp án.</p>
            {prerequisiteDetails(contextIds)}
          </>
        ),
        okText: 'Bỏ tiên quyết',
        cancelText: 'Giữ nguyên',
        onOk: apply,
      })
    } else apply()
  }
  async function run() {
    if (!databaseId || !draft.referenceSql.trim()) return
    if (!draft.prerequisiteIds.length && !draft.dependenciesConfirmed)
      return setError('Chọn câu tiên quyết hoặc xác nhận câu hỏi độc lập.')
    setBusy(true)
    setError('')
    try {
      const response = await workspaceApi.questionPreview(draft)
      if (response.truncated) return setError('Kết quả chưa đầy đủ. Hãy chạy lại SQL đáp án.')
      setDraft({
        ...draft,
        previewToken: response.previewToken,
        expectedResult: {
          columns: response.columns,
          rows: response.rows,
          rowCount: response.rowCount,
          ...(response.databaseState
            ? {
                comparison: response.comparison,
                databaseState: response.databaseState,
                tableDigest: response.tableDigest,
                templateDigest: response.templateDigest,
              }
            : {}),
        },
      })
    } catch (e) {
      setError(apiError(e))
    } finally {
      setBusy(false)
    }
  }
  async function save() {
    if (isNew && !databaseId) return setError('Hãy chọn database của câu hỏi.')
    if (
      !Number.isFinite(draft.points) ||
      draft.points < 0 ||
      draft.points > 999.99 ||
      !Number.isInteger(draft.order) ||
      draft.order < 1
    )
      return setError('Điểm từ 0 đến 999.99 và thứ tự phải là số nguyên dương.')
    if (!draft.content.trim() || !draft.referenceSql.trim())
      return setError('Hãy nhập nội dung câu hỏi và SQL đáp án.')
    if (!draft.expectedResult)
      return setError('Hãy chạy SQL đáp án để lấy kết quả tự chấm trước khi lưu.')
    setBusy(true)
    setError('')
    try {
      await workspaceApi.saveQuestion(draft)
      onSaved()
      onClose()
    } catch (e) {
      setError(apiError(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <Modal
      open
      centered
      className="qx-editor-modal resource-modal workspace-catalog-modal"
      width="min(900px, calc(100vw - 32px))"
      footer={null}
      onCancel={() => {
        if (!busy) onClose()
      }}
      closable={!busy}
      mask={{ closable: !busy }}
      title={
        <div className="qx-modal-title">
          <Icon name="book" size={22} />
          <h2>{initial.id.startsWith('new-') ? 'Soạn câu hỏi' : 'Chỉnh sửa câu hỏi'}</h2>
        </div>
      }
    >
      <div className="qx-modal-body" role="region" aria-label="Nội dung câu hỏi ngân hàng">
        <fieldset disabled={busy} style={{ border: 0, margin: 0, padding: 0, minWidth: 0 }}>
          <section className="qx-form-section">
            <label>
              Nội dung câu hỏi *
              <textarea
                value={draft.content}
                rows={4}
                maxLength={20000}
                onChange={(e) => setDraft({ ...draft, content: e.target.value })}
              />
            </label>
            <div className="qx-form-grid">
              <label>
                Điểm
                <input
                  type="number"
                  min={0}
                  max={999.99}
                  step={0.01}
                  value={draft.points}
                  onChange={(e) => setDraft({ ...draft, points: Number(e.target.value) })}
                />
              </label>
              <label>
                Database của câu hỏi
                {isNew && !databaseLocked ? (
                  <DropdownSelect
                    aria-label="Database của câu hỏi"
                    value={databaseId}
                    disabled={busy}
                    onChange={(value) =>
                      setDraft({
                        ...draft,
                        databaseId: value,
                        prerequisiteIds: [],
                        dependenciesConfirmed: true,
                        previewToken: undefined,
                        order:
                          Math.max(
                            0,
                            ...questions.filter((q) => q.databaseId === value).map((q) => q.order),
                          ) + 1,
                        expectedResult: null,
                      })
                    }
                  >
                    <option value="">Chọn database</option>
                    {databases.map((database) => (
                      <option key={database.id} value={database.id}>
                        {database.databaseName}
                      </option>
                    ))}
                  </DropdownSelect>
                ) : (
                  <input
                    readOnly
                    value={
                      databases.find((d) => d.id === databaseId)?.databaseName ||
                      draft.databaseName ||
                      'Chưa xác định database'
                    }
                  />
                )}
              </label>
            </div>
            <div className="qx-form-grid">
              <label>
                Thứ tự câu hỏi *
                <input
                  type="number"
                  min={1}
                  step={1}
                  value={draft.order}
                  onChange={(e) =>
                    setDraft({ ...draft, order: Number(e.target.value), expectedResult: null })
                  }
                />
              </label>
              <label>
                Trạng thái câu hỏi
                <DropdownSelect
                  aria-label="Trạng thái câu hỏi"
                  disabled={busy}
                  value={draft.unlock ? 'open' : 'locked'}
                  onChange={(value) => setDraft({ ...draft, unlock: value === 'open' })}
                >
                  <option value="open">Đã mở</option>
                  <option value="locked">Đang khóa</option>
                </DropdownSelect>
              </label>
            </div>
            <section className="question-prerequisites" aria-label="Câu tiên quyết">
              <div className="question-prerequisites-heading">
                <h3>Câu tiên quyết</h3>
                <span>
                  {contextIds.length} câu · {draft.prerequisiteIds.length} trực tiếp
                </span>
              </div>
              <div className="room-question-picker-list">
                <label className="room-question-picker-item question-prerequisite-option">
                  <input
                    type="checkbox"
                    disabled={busy}
                    aria-label="Không có câu tiên quyết"
                    checked={draft.dependenciesConfirmed && !draft.prerequisiteIds.length}
                    onChange={(e) => requestIndependent(e.target.checked)}
                  />
                  <span className="room-question-picker-text">
                    <strong>Không có câu tiên quyết</strong>
                    <span className="room-question-picker-content">
                      Câu hỏi chạy độc lập trên database mẫu.
                    </span>
                  </span>
                </label>
                {prerequisiteOptions.map((q) => {
                  const selected = contextIds.includes(q.id)
                  const direct = draft.prerequisiteIds.includes(q.id)
                  return (
                    <label
                      key={q.id}
                      className="room-question-picker-item question-prerequisite-option"
                    >
                      <input
                        type="checkbox"
                        aria-label={`Chọn câu tiên quyết ${q.order}: ${q.content}`}
                        disabled={busy || (!q.unlock && !selected)}
                        checked={selected}
                        onChange={(e) => requestPrerequisite(q.id, e.target.checked)}
                      />
                      <span className="room-question-picker-text">
                        <span className="room-question-picker-heading">
                          <strong>
                            Câu {q.order} · {q.points} điểm
                          </strong>
                          <PrerequisiteBadges questions={sameDatabaseQuestions} question={q} />
                        </span>
                        <span className="room-question-picker-content">{questionPrompt(q)}</span>
                        {selected && (
                          <span className="question-prerequisite-tag">
                            {direct ? 'Tiên quyết trực tiếp' : 'Tiên quyết gián tiếp'}
                          </span>
                        )}
                        {!q.unlock && (
                          <span className="room-question-picker-dependencies">Đang khóa</span>
                        )}
                      </span>
                    </label>
                  )
                })}
                {draft.prerequisiteIds
                  .filter((id) => !prerequisiteOptions.some((q) => q.id === id))
                  .map((id) => (
                    <label
                      key={id}
                      className="room-question-picker-item question-prerequisite-option"
                    >
                      <input
                        type="checkbox"
                        checked
                        disabled={busy}
                        aria-label={`Bỏ ${questionLabel(sameDatabaseQuestions, id)} không hợp lệ`}
                        onChange={() => requestPrerequisite(id, false)}
                      />
                      <span className="room-question-picker-text">
                        <strong>{questionLabel(sameDatabaseQuestions, id)}</strong>
                        <span className="room-question-picker-content">
                          {sameDatabaseQuestions.find((q) => q.id === id)?.content}
                        </span>
                        <span className="room-question-picker-dependencies">
                          Không còn hợp lệ với database hoặc thứ tự hiện tại. Bỏ chọn để sửa quan
                          hệ.
                        </span>
                      </span>
                    </label>
                  ))}
              </div>
              {contextIds.length > 0 && (
                <p className="question-prerequisite-sequence">
                  Chạy trước:{' '}
                  {[...contextIds]
                    .sort(
                      (a, b) =>
                        (sameDatabaseQuestions.find((q) => q.id === a)?.order ?? 0) -
                        (sameDatabaseQuestions.find((q) => q.id === b)?.order ?? 0),
                    )
                    .map((id) => questionLabel(sameDatabaseQuestions, id))
                    .join(' → ')}
                </p>
              )}
            </section>
            {!databaseId && (
              <div className="qx-alert info">
                Chưa xác định database của câu hỏi nên chưa thể chạy đáp án.
              </div>
            )}
            <label>
              SQL đáp án *
              <textarea
                className="qx-code-input"
                spellCheck={false}
                value={draft.referenceSql}
                rows={7}
                maxLength={20000}
                onChange={(e) =>
                  setDraft({ ...draft, referenceSql: e.target.value, expectedResult: null })
                }
              />
            </label>
            <div className="qx-answer-actions">
              <button
                className="qx-btn primary"
                disabled={busy || !databaseId || !draft.referenceSql.trim()}
                onClick={() => void run()}
              >
                <Icon name="play" size={15} />
                Chạy SQL và dùng kết quả làm đáp án
              </button>
            </div>
            <p className="qx-muted">
              Chạy trên bản sao tạm, chỉ thiết lập các câu tiên quyết đã chọn.
            </p>
            <div className="qx-answer-preview">
              <h4>Kết quả mong đợi</h4>
              <ExpectedResult value={draft.expectedResult} />
            </div>
          </section>
        </fieldset>
      </div>
      <div className="qx-modal-footer">
        <div>
          <button className="qx-btn" disabled={busy} onClick={onClose}>
            Hủy bỏ
          </button>
          <button className="qx-btn primary" disabled={busy} onClick={() => void save()}>
            {busy ? 'Đang lưu…' : 'Lưu câu hỏi'}
          </button>
        </div>
      </div>
    </Modal>
  )
}
