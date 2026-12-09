import { useState, type ReactNode } from 'react'
import { Modal } from 'antd'
import { Icon } from '@/components/queryx/Icon'
import { DropdownSelect } from '@/components/queryx/DropdownSelect'
import { apiError } from '@/features/rooms/model'
import { driveSource } from '@/features/review/pdf'
import type {
  ManagedChapter,
  ManagedLecture,
  ManagedQuestion,
  ManagedSlide,
  QuestionInput,
} from '@/features/review/api'
import { manageApi } from '@/features/review/api'

/** Khung modal dùng chung cho các form quản lý (giống form "DB & Câu hỏi"). */
function FormModal({
  title,
  icon,
  busy,
  error,
  submitLabel,
  width = 560,
  onClose,
  onSubmit,
  children,
}: {
  title: string
  icon: string
  busy: boolean
  error: string
  submitLabel: string
  width?: number
  onClose: () => void
  onSubmit: () => void
  children: ReactNode
}) {
  return (
    <Modal
      open
      centered
      className="qx-editor-modal mg-modal"
      width={`min(${width}px, calc(100vw - 32px))`}
      footer={null}
      onCancel={() => !busy && onClose()}
      closable={!busy}
      mask={{ closable: !busy }}
      title={
        <div className="qx-modal-title">
          <Icon name={icon} size={22} />
          <h2>{title}</h2>
        </div>
      }
    >
      <form
        onSubmit={(e) => {
          e.preventDefault()
          onSubmit()
        }}
      >
        <div className="qx-modal-body">
          <fieldset disabled={busy} className="mg-fieldset">
            {error && (
              <div className="qx-alert error" role="alert">
                {error}
              </div>
            )}
            <section className="qx-form-section">{children}</section>
          </fieldset>
        </div>
        <div className="qx-modal-footer">
          <div>
            <button type="button" className="qx-btn" disabled={busy} onClick={onClose}>
              Hủy bỏ
            </button>
            <button type="submit" className="qx-btn primary" disabled={busy}>
              {busy ? 'Đang lưu…' : submitLabel}
            </button>
          </div>
        </div>
      </form>
    </Modal>
  )
}

/** Gọi API lưu; lỗi thì hiện trong form, xong thì đóng form và tải lại dữ liệu. */
function useSave<T>(onSaved: (result: T) => void, onClose: () => void) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function save(action: () => Promise<T>, validate?: () => string) {
    const problem = validate?.() ?? ''
    if (problem) return setError(problem)
    setBusy(true)
    setError('')
    try {
      onSaved(await action())
      onClose()
    } catch (e) {
      setError(apiError(e))
    } finally {
      setBusy(false)
    }
  }
  return { busy, error, save }
}

export function LectureForm({
  initial,
  onClose,
  onSaved,
}: {
  initial?: ManagedLecture
  onClose: () => void
  onSaved: () => void
}) {
  const [title, setTitle] = useState(initial?.title ?? '')
  const [description, setDescription] = useState(initial?.description ?? '')
  const { busy, error, save } = useSave<unknown>(onSaved, onClose)
  const data = { title: title.trim(), description: description.trim() }
  return (
    <FormModal
      title={initial ? 'Sửa bài giảng' : 'Thêm bài giảng'}
      icon="book"
      busy={busy}
      error={error}
      submitLabel={initial ? 'Lưu thay đổi' : 'Tạo bài giảng'}
      onClose={onClose}
      onSubmit={() =>
        void save(
          () =>
            initial ? manageApi.updateLecture(initial.id, data) : manageApi.createLecture(data),
          () => (data.title ? '' : 'Nhập tên bài giảng.'),
        )
      }
    >
      <label>
        Tên bài giảng *
        <input
          autoFocus
          value={title}
          maxLength={255}
          placeholder="Ví dụ: Cơ sở dữ liệu - Nguyễn Văn A"
          onChange={(e) => setTitle(e.target.value)}
        />
      </label>
      <label>
        Mô tả
        <textarea
          rows={3}
          value={description}
          maxLength={5000}
          placeholder="Lớp, học kỳ, ghi chú cho sinh viên…"
          onChange={(e) => setDescription(e.target.value)}
        />
      </label>
    </FormModal>
  )
}

export function ChapterForm({
  lecture,
  initial,
  onClose,
  onSaved,
}: {
  lecture: ManagedLecture
  initial?: ManagedChapter
  onClose: () => void
  onSaved: () => void
}) {
  const nextOrder = Math.max(0, ...lecture.chapters.map((c) => c.order)) + 1
  const [title, setTitle] = useState(initial?.title ?? '')
  const [order, setOrder] = useState(String(initial?.order ?? nextOrder))
  const { busy, error, save } = useSave<unknown>(onSaved, onClose)
  const data = { title: title.trim(), order: Number(order) || null }
  return (
    <FormModal
      title={initial ? 'Sửa chương' : 'Thêm chương'}
      icon="grid"
      busy={busy}
      error={error}
      submitLabel={initial ? 'Lưu thay đổi' : 'Thêm chương'}
      onClose={onClose}
      onSubmit={() =>
        void save(
          () =>
            initial
              ? manageApi.updateChapter(initial.id, data)
              : manageApi.createChapter(lecture.id, data),
          () => (data.title ? '' : 'Nhập tên chương.'),
        )
      }
    >
      <p className="qx-muted">Bài giảng: {lecture.title}</p>
      <div className="mg-grid-order">
        <label>
          Thứ tự
          <input
            type="number"
            min={1}
            max={999}
            value={order}
            onChange={(e) => setOrder(e.target.value)}
          />
        </label>
        <label>
          Tên chương *
          <input
            autoFocus
            value={title}
            maxLength={255}
            placeholder="Ví dụ: Mô hình dữ liệu quan hệ"
            onChange={(e) => setTitle(e.target.value)}
          />
        </label>
      </div>
    </FormModal>
  )
}

export function SlideForm({
  chapter,
  initial,
  onClose,
  onSaved,
}: {
  chapter: ManagedChapter
  initial?: ManagedSlide
  onClose: () => void
  onSaved: (warning: string | null) => void
}) {
  const [title, setTitle] = useState(initial?.title ?? chapter.title)
  const [url, setUrl] = useState(initial?.url ?? '')
  const { busy, error, save } = useSave<string | null>(onSaved, onClose)
  const data = { title: title.trim(), url: url.trim() }
  const isDrive = data.url ? driveSource(data.url) !== null : true
  return (
    <FormModal
      title={initial ? 'Sửa slide' : 'Thêm slide'}
      icon="play"
      busy={busy}
      error={error}
      submitLabel={initial ? 'Lưu thay đổi' : 'Thêm slide'}
      onClose={onClose}
      onSubmit={() =>
        void save(
          async () =>
            (initial
              ? await manageApi.updateSlide(initial.id, data)
              : await manageApi.createSlide(chapter.id, data)
            ).warning,
          () =>
            !data.title
              ? 'Nhập tiêu đề slide.'
              : !/^https?:\/\//.test(data.url)
                ? 'Dán link slide (bắt đầu bằng https://).'
                : '',
        )
      }
    >
      <p className="qx-muted">Chương: {chapter.title}</p>
      <label>
        Tiêu đề slide *
        <input value={title} maxLength={255} onChange={(e) => setTitle(e.target.value)} />
      </label>
      <label>
        Link Google Drive / Google Slides *
        <input
          autoFocus
          value={url}
          maxLength={2000}
          placeholder="https://drive.google.com/file/d/…/view?usp=sharing"
          onChange={(e) => setUrl(e.target.value)}
        />
      </label>
      {!isDrive && (
        <div className="qx-alert info">
          Link này không phải Google Drive: trang xem slide sẽ nhúng trực tiếp và AI không đọc được
          nội dung để tạo đề.
        </div>
      )}
      <div className="mg-hint">
        <Icon name="help" size={16} />
        <span>
          Trên Google Drive, mở <b>Chia sẻ</b> → <b>Quyền truy cập chung</b> → chọn{' '}
          <b>Bất kỳ ai có đường liên kết</b> (Người xem) rồi bấm <b>Sao chép đường liên kết</b>. Nên
          dùng file PDF hoặc Google Slides.
        </span>
      </div>
    </FormModal>
  )
}

const KEYS = ['A', 'B', 'C', 'D'] as const

export function QuestionForm({
  chapter,
  initial,
  onClose,
  onSaved,
}: {
  chapter: ManagedChapter
  initial?: ManagedQuestion
  onClose: () => void
  onSaved: () => void
}) {
  const [draft, setDraft] = useState<QuestionInput>(() => ({
    content: initial?.content ?? '',
    options: {
      A: initial?.options.find((o) => o.key === 'A')?.text ?? '',
      B: initial?.options.find((o) => o.key === 'B')?.text ?? '',
      C: initial?.options.find((o) => o.key === 'C')?.text ?? '',
      D: initial?.options.find((o) => o.key === 'D')?.text ?? '',
    },
    correctOption: (KEYS as readonly string[]).includes(initial?.correctOption ?? '')
      ? (initial!.correctOption as QuestionInput['correctOption'])
      : 'A',
    source: initial?.source ?? '',
    status: initial?.status ?? 'active',
    slideCheckpoint: initial?.slideCheckpoint ?? null,
  }))
  const { busy, error, save } = useSave<unknown>(onSaved, onClose)
  function validate() {
    if (!draft.content.trim()) return 'Nhập nội dung câu hỏi.'
    const values = KEYS.map((k) => draft.options[k].trim())
    if (values.some((v) => !v)) return 'Nhập đủ 4 đáp án A, B, C, D.'
    if (new Set(values.map((v) => v.toLowerCase())).size < 4) return '4 đáp án không được trùng.'
    return ''
  }
  return (
    <FormModal
      title={initial ? `Sửa câu hỏi #${initial.id}` : 'Thêm câu hỏi trắc nghiệm'}
      icon="exam"
      width={760}
      busy={busy}
      error={error}
      submitLabel={initial ? 'Lưu thay đổi' : 'Thêm vào ngân hàng'}
      onClose={onClose}
      onSubmit={() =>
        void save(
          () =>
            initial
              ? manageApi.updateQuestion(initial.id, draft)
              : manageApi.createQuestion(chapter.id, draft),
          validate,
        )
      }
    >
      <p className="qx-muted">Chương: {chapter.title}</p>
      <label>
        Nội dung câu hỏi *
        <textarea
          autoFocus
          rows={3}
          maxLength={5000}
          value={draft.content}
          onChange={(e) => setDraft({ ...draft, content: e.target.value })}
        />
      </label>
      <div className="mg-options" role="radiogroup" aria-label="Đáp án đúng">
        <span className="mg-options-label">Đáp án * (chọn đáp án đúng ở ô tròn bên trái)</span>
        {KEYS.map((key) => (
          <div key={key} className={`mg-option ${draft.correctOption === key ? 'correct' : ''}`}>
            <input
              type="radio"
              name="correct"
              aria-label={`Đáp án đúng là ${key}`}
              checked={draft.correctOption === key}
              onChange={() => setDraft({ ...draft, correctOption: key })}
            />
            <b>{key}</b>
            <input
              value={draft.options[key]}
              maxLength={1000}
              placeholder={`Đáp án ${key}`}
              aria-label={`Đáp án ${key}`}
              onChange={(e) =>
                setDraft({ ...draft, options: { ...draft.options, [key]: e.target.value } })
              }
            />
          </div>
        ))}
      </div>
      <div className="qx-form-grid">
        <label>
          Nguồn / ghi chú
          <input
            value={draft.source}
            maxLength={255}
            placeholder="Ví dụ: Slide 1 - trang 12"
            onChange={(e) => setDraft({ ...draft, source: e.target.value })}
          />
        </label>
        <label>
          Trạng thái
          <DropdownSelect
            aria-label="Trạng thái câu hỏi"
            value={draft.status}
            disabled={busy}
            onChange={(value) => setDraft({ ...draft, status: value as QuestionInput['status'] })}
          >
            <option value="active">Đang dùng (sinh viên làm được)</option>
            <option value="hidden">Tạm ẩn</option>
          </DropdownSelect>
        </label>
      </div>
      {chapter.slides.length > 0 && (
        <label>
          Câu hỏi củng cố cho slide (không bắt buộc)
          <DropdownSelect
            aria-label="Slide của câu hỏi"
            value={draft.slideCheckpoint ? String(draft.slideCheckpoint) : ''}
            disabled={busy}
            onChange={(value) =>
              setDraft({ ...draft, slideCheckpoint: value ? Number(value) : null })
            }
          >
            <option value="">Không gắn slide</option>
            {chapter.slides.map((s) => (
              <option key={s.id} value={String(s.id)}>
                {s.title}
              </option>
            ))}
          </DropdownSelect>
        </label>
      )}
    </FormModal>
  )
}