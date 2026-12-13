import { DropdownSelect } from '@/components/queryx/DropdownSelect'
import { Icon } from '@/components/queryx/Icon'
import type { RoomDesign, RoomMode } from '@/features/workspace/design'
import type { Room } from '@/features/workspace/types'
import type { UpdateRoom } from './roomDraft'

const MODES = [
  ['practice', 'Luyện tập', 'Theo kịch bản và từng câu hỏi'],
  ['exam', 'Phòng thi', 'Có lịch và thời lượng làm bài'],
] as const

/** Bước 1: loại phòng, tên, mã, chủ đề, quyền truy cập, trạng thái và lịch thi. */
export function RoomInfoStep({
  draft,
  mode,
  createdAt,
  useGeneratedCode,
  busy,
  update,
  onModeChange,
}: {
  draft: Room
  mode: RoomDesign['mode']
  createdAt?: string | null
  useGeneratedCode: boolean
  busy: boolean
  update: UpdateRoom
  onModeChange: (mode: Exclude<RoomMode, 'unclassified'>) => void
}) {
  return (
    <section className="qx-form-section">
      <h3>Thông tin & quyền truy cập</h3>
      <div className="qx-design-fields">
        <div className="qx-mode-picker" aria-label="Loại phòng">
          {MODES.map(([value, label, detail]) => (
            <button
              key={value}
              type="button"
              aria-label={label}
              aria-pressed={mode === value}
              className={mode === value ? 'selected' : ''}
              onClick={() => onModeChange(value)}
            >
              <Icon name={value === 'exam' ? 'exam' : 'room'} size={22} />
              <span>
                <strong>{label}</strong>
                <small>{detail}</small>
              </span>
              {mode === value && <Icon name="check" size={16} />}
            </button>
          ))}
        </div>
        {mode === 'unclassified' && (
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
              {mode === 'exam' ? 'Mã vào phòng thi *' : 'Mã phòng *'}
              <input
                value={draft.code}
                maxLength={50}
                onChange={(e) => update('code', e.target.value.toUpperCase())}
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
          {createdAt
            ? new Date(createdAt).toLocaleString('vi-VN')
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
      {mode === 'exam' && <ExamSchedule draft={draft} update={update} />}
      <div className="qx-alert info">
        Phòng thi có lịch và giới hạn thời gian. Phòng luyện tập dùng cùng luồng làm bài SQL.
      </div>
    </section>
  )
}

function ExamSchedule({ draft, update }: { draft: Room; update: UpdateRoom }) {
  return (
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
            onChange={(e) => update('duration', e.target.value ? Number(e.target.value) : null)}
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
  )
}
