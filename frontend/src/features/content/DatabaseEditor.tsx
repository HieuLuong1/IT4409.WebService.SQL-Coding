import '@/styles/workspace-catalog.css'
import { useState } from 'react'
import { Modal, App as AntApp } from 'antd'
import { Icon } from '@/components/queryx/Icon'
import { SqlSourceEditor } from '@/features/databases/SqlSourceEditor'
import { SqlResult } from '@/features/databases/SqlResult'
import { emptySql } from '@/features/workspace/design'
import { apiError } from '@/api/errors'
import { workspaceApi } from '@/features/workspace/api'
import type { PracticeDatabase, SqlResultData } from '@/features/workspace/types'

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
  const showError = (content: string) =>
    modal.error({ centered: true, title: 'Không thể thực hiện thao tác', content })
  const [busy, setBusy] = useState(false)
  async function save() {
    if (!/^[A-Za-z_][A-Za-z0-9_]{0,62}$/.test(name)) {
      showError('Tên DB dùng chữ cái, số và gạch dưới; tối đa 63 ký tự, không bắt đầu bằng số.')
      return
    }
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
      showError(apiError(e))
    } finally {
      setBusy(false)
    }
  }
  async function check() {
    setBusy(true)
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
      showError(apiError(e))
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
