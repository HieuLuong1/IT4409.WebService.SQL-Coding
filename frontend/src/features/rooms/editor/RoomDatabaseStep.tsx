import { DropdownSelect } from '@/components/queryx/DropdownSelect'
import { Icon } from '@/components/queryx/Icon'
import { DatabaseCreator } from '@/features/databases/DatabaseCreator'
import { PrerequisiteBadges } from '@/features/rooms/PrerequisiteBadges'
import type { RoomDesign } from '@/features/workspace/design'
import { questionPrompt } from '@/features/workspace/prerequisites'
import type { PracticeDatabase, Room } from '@/features/workspace/types'

/** Bước 2: chọn database mẫu; với phòng thi thì chọn thêm bộ câu hỏi. */
export function RoomDatabaseStep({
  draft,
  mode,
  templates,
  busy,
  databaseLocked,
  selectionLocked,
  onSelectDatabase,
  onInspect,
  onRequestQuestions,
}: {
  draft: Room
  mode: RoomDesign['mode']
  templates: PracticeDatabase[]
  busy: boolean
  databaseLocked: boolean
  selectionLocked: boolean
  /** null: bỏ chọn database. */
  onSelectDatabase: (database: PracticeDatabase | null) => void
  onInspect: (database: PracticeDatabase) => void
  onRequestQuestions: (ids: string[], acceptLatest?: boolean) => void
}) {
  const database = draft.databases[0]
  return (
    <section className="qx-form-section">
      <label>
        Database
        <DropdownSelect
          aria-label="Database"
          disabled={busy || databaseLocked}
          value={database?.id || ''}
          onChange={(value) => onSelectDatabase(templates.find((d) => d.id === value) ?? null)}
        >
          <option value="">Chưa chọn database</option>
          {templates.map((template) => (
            <option key={template.id} value={template.id}>
              {template.databaseName}
            </option>
          ))}
        </DropdownSelect>
      </label>
      {databaseLocked && (
        <p className="qx-muted">
          Phòng đã có lượt làm, không thể đổi database. Bạn vẫn có thể xem chi tiết.
        </p>
      )}
      {database && (
        <div className="qx-room-database-summary">
          <strong className="room-database-name">
            <Icon name="database" size={18} />
            {database.databaseName}
          </strong>
          {database.note && <p>{database.note}</p>}
          <DatabaseCreator database={database} />
          <span className="room-database-count">
            {draft.questions.length} câu trong database
            {mode === 'exam' ? ` · ${draft.questionIds?.length ?? 0} câu đã chọn` : ''}
          </span>
          <button type="button" className="qx-btn" onClick={() => onInspect(database)}>
            <Icon name="database" size={16} /> Xem chi tiết database
          </button>
        </div>
      )}
      {database && mode === 'exam' && (
        <ExamQuestionPicker
          draft={draft}
          busy={busy}
          selectionLocked={selectionLocked}
          onRequestQuestions={onRequestQuestions}
        />
      )}
    </section>
  )
}

function ExamQuestionPicker({
  draft,
  busy,
  selectionLocked,
  onRequestQuestions,
}: {
  draft: Room
  busy: boolean
  selectionLocked: boolean
  onRequestQuestions: (ids: string[], acceptLatest?: boolean) => void
}) {
  const selected = draft.questionIds ?? []
  return (
    <section className="room-question-picker" aria-label="Chọn câu hỏi cho phòng thi">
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
          Phòng đã có lượt làm. Bộ đề được giữ nguyên để bảo toàn bài làm và điểm.
        </p>
      ) : (
        <>
          <p className="qx-muted">Chọn câu hỏi và bổ sung đầy đủ các câu tiên quyết.</p>
          <div className="room-question-picker-actions">
            <button
              type="button"
              className="qx-btn"
              onClick={() =>
                onRequestQuestions(
                  draft.questions.map((q) => q.id),
                  true,
                )
              }
            >
              Chọn tất cả
            </button>
            <button type="button" className="qx-btn" onClick={() => onRequestQuestions([])}>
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
                checked={selected.includes(q.id)}
                disabled={selectionLocked || busy}
                onChange={(e) =>
                  onRequestQuestions(
                    e.target.checked ? [...selected, q.id] : selected.filter((id) => id !== q.id),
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
                <span className="room-question-picker-content">{questionPrompt(q)}</span>
              </span>
            </label>
          ))}
      </div>
    </section>
  )
}
