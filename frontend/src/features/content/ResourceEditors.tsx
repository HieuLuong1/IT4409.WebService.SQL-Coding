import { useState } from 'react'
import { Modal } from 'antd'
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
  const [error, setError] = useState('')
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
          "SELECT table_name FROM information_schema.tables WHERE table_schema NOT IN ('pg_catalog','information_schema') ORDER BY table_name",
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
      className="qx-editor-modal resource-modal"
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
          {error && (
            <div className="qx-alert error" role="alert">
              {error}
            </div>
          )}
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
  onClose,
  onSaved,
}: {
  initial: Question
  databases: PracticeDatabase[]
  onClose: () => void
  onSaved: () => void
}) {
  const [draft, setDraft] = useState(() => structuredClone(initial))
  const databaseId = draft.databaseId || ''
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function run() {
    if (!databaseId || !draft.referenceSql.trim()) return
    setBusy(true)
    setError('')
    try {
      const response = await workspaceApi.questionPreview(draft.id, draft.referenceSql)
      if (response.truncated) return setError('Kết quả vượt 500 dòng. Hãy thu hẹp truy vấn.')
      setDraft({ ...draft, expectedResult: { columns: response.columns, rows: response.rows } })
    } catch (e) {
      setError(apiError(e))
    } finally {
      setBusy(false)
    }
  }
  async function save() {
    if (!draft.content.trim() || !draft.referenceSql.trim())
      return setError('Hãy nhập nội dung câu hỏi và SQL đáp án.')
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
      className="qx-editor-modal resource-modal"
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
          {error && (
            <div className="qx-alert error" role="alert">
              {error}
            </div>
          )}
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
                <input
                  readOnly
                  value={
                    databases.find((d) => d.id === databaseId)?.databaseName ||
                    draft.databaseName ||
                    'Chưa xác định database'
                  }
                />
              </label>
            </div>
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
