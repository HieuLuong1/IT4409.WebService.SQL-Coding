import { useState } from 'react'
import { Link } from 'react-router'
import { DropdownSelect } from '@/components/queryx/DropdownSelect'
import { Icon } from '@/components/queryx/Icon'
import { apiError } from '@/features/rooms/model'
import { useLectures } from '@/features/review/api'
import type { ChapterSummary, Lecture } from '@/features/review/api'
import { QuizModeModal } from '@/features/review/components/QuizModeModal'
import '@/features/review/review.css'
import '@/features/content/catalog.css'

const pad = (n: number) => String(n).padStart(2, '0')
// Bỏ dấu để tìm "chuan hoa" vẫn ra "Chuẩn hóa"
const MARKS = new RegExp('[\\u0300-\\u036f]', 'g')
const plain = (s: string) => s.normalize('NFD').toLowerCase().replace(MARKS, '').replace(/đ/g, 'd')

type Status = 'all' | 'ready' | 'empty'

/** Trắc nghiệm — màn 1: các chương trong chương trình học (bố cục đồng bộ với màn Phòng học). */
export function QuizChaptersPage() {
  const { data, isLoading, error } = useLectures()
  const [search, setSearch] = useState('')
  const [lectureId, setLectureId] = useState('all')
  const [order, setOrder] = useState('all')
  const [status, setStatus] = useState<Status>('all')
  // Chương vừa bấm "Bắt đầu làm" -> mở popup chọn loại đề
  const [picking, setPicking] = useState<ChapterSummary | null>(null)

  const lectures = data ?? []
  const allChapters = lectures.flatMap((l) => l.chapters)
  const orders = [...new Set(allChapters.map((c) => c.order))].sort((a, b) => a - b)
  const bank = allChapters.reduce((sum, c) => sum + c.questionCount, 0)
  const ready = allChapters.filter((c) => c.questionCount > 0)
  const query = plain(search.trim())

  // Lọc theo bài giảng / chương / từ khoá trước, rồi đếm theo trạng thái cho các tab
  const shownLectures = lectures.filter((l) => lectureId === 'all' || String(l.id) === lectureId)
  const inScope = (c: ChapterSummary) =>
    (order === 'all' || c.order === Number(order)) && plain(c.title).includes(query)
  const scoped = shownLectures.flatMap((l) => l.chapters).filter(inScope)
  const has = (c: ChapterSummary) => c.questionCount > 0
  const matches = (c: ChapterSummary) =>
    inScope(c) && (status === 'all' || (status === 'ready') === has(c))
  const shownCount = scoped.filter(
    (c) => status === 'all' || (status === 'ready') === has(c),
  ).length

  return (
    <div className="qz-page catalog-page rooms-page">
      <div className="qc-head workspace-heading">
        <div className="qc-head-top">
          <div className="qc-title">
            <h1>Ôn tập trắc nghiệm</h1>
          </div>
        </div>
      </div>

      <div className="qx-stats">
        {[
          { label: 'NGÂN HÀNG CÂU HỎI', value: bank, icon: 'exam' },
          {
            label: 'CHƯƠNG CÓ CÂU HỎI',
            value: `${ready.length} / ${allChapters.length}`,
            icon: 'grid',
          },
          {
            label: 'MỖI LƯỢT LÀM',
            value: '5 câu',
            icon: 'check',
            hint: 'Rút ngẫu nhiên, mỗi lượt một bộ khác',
          },
          { label: 'BÀI GIẢNG', value: lectures.length, icon: 'book' },
        ].map((s) => (
          <div className="qx-stat" key={s.label} title={s.hint}>
            <div>
              <span>{s.label}</span>
              <strong>{isLoading ? '—' : s.value}</strong>
            </div>
            <span className="qx-stat-icon">
              <Icon name={s.icon} size={23} />
            </span>
          </div>
        ))}
      </div>

      {isLoading && <div className="qx-panel qx-empty">Đang tải danh sách chương…</div>}
      {error && <div className="qx-alert error">{apiError(error)}</div>}
      {data?.length === 0 && <div className="qx-panel qx-empty">Chưa có chương trình học.</div>}

      {data && data.length > 0 && (
        <section>
          <div className="qx-section-heading">
            <div>
              <h2>
                <span className="qx-heading-line" />
                Bộ câu hỏi theo chương <small>{shownCount}</small>
              </h2>
            </div>
            <div className="rm-tabs qx-room-types" aria-label="Lọc trạng thái câu hỏi">
              {(
                [
                  ['all', 'Tất cả', scoped.length],
                  ['ready', 'Đã có câu hỏi', scoped.filter(has).length],
                  ['empty', 'Chưa có câu hỏi', scoped.filter((c) => !has(c)).length],
                ] as const
              ).map(([value, label, count]) => (
                <button
                  key={value}
                  type="button"
                  aria-pressed={status === value}
                  className={`rm-tab ${status === value ? 'active' : ''}`}
                  onClick={() => setStatus(value)}
                >
                  {label}
                  <span>{count}</span>
                </button>
              ))}
            </div>
          </div>

          <div className="qx-filters rooms-filter">
            <div className="qx-search-field">
              <Icon name="search" size={17} />
              <input
                aria-label="Tìm chương"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Tìm chủ đề, từ khóa (ERD, BCNF, SQL Join…)"
              />
            </div>
            <DropdownSelect
              aria-label="Lọc theo bài giảng"
              value={lectureId}
              onChange={setLectureId}
            >
              <option value="all">Tất cả bài giảng</option>
              {lectures.map((l) => (
                <option key={l.id} value={String(l.id)}>
                  {l.title}
                </option>
              ))}
            </DropdownSelect>
            <DropdownSelect aria-label="Lọc theo chương" value={order} onChange={setOrder}>
              <option value="all">Tất cả chương</option>
              {orders.map((o) => (
                <option key={o} value={String(o)}>
                  Chương {o}
                </option>
              ))}
            </DropdownSelect>
          </div>

          <div className="qz-layout">
            <div className="qz-main">
              {shownCount === 0 && (
                <div className="qx-panel qx-empty">Không có chương nào khớp bộ lọc.</div>
              )}
              {shownLectures.map((lecture) => (
                <LectureGroup
                  key={lecture.id}
                  lecture={lecture}
                  matches={matches}
                  onStart={setPicking}
                />
              ))}
            </div>

            <aside className="qz-side">
              <div className="qz-note">
                <div className="qz-note-head">
                  <Icon name="check" size={14} />
                  <strong>Cách ôn tập</strong>
                </div>
                <ul>
                  <li>
                    Chọn một chương rồi bấm “Bắt đầu làm”, sau đó chọn đề từ ngân hàng câu hỏi hoặc
                    đề do AI tạo từ slide của chương.
                  </li>
                  <li>Mỗi lượt gồm 5 câu hỏi ngẫu nhiên, mỗi lần làm sẽ ra bộ câu khác nhau.</li>
                  <li>Trả lời xong từng câu sẽ có đáp án đúng và phần giải thích.</li>
                  <li>Kết quả không tính điểm và không được lưu lại.</li>
                </ul>
              </div>
              <div className="qz-note soft">
                <div className="qz-note-head">
                  <Icon name="book" size={14} />
                  <strong>Chưa nắm vững lý thuyết?</strong>
                </div>
                <p>Xem lại bài giảng của chương trước khi làm trắc nghiệm để ghi nhớ tốt hơn.</p>
                <Link className="rm-btn soft sm" to="/workspace/lectures">
                  Mở lộ trình bài giảng
                </Link>
              </div>
            </aside>
          </div>
        </section>
      )}
      <QuizModeModal chapter={picking} onClose={() => setPicking(null)} />
    </div>
  )
}

function LectureGroup({
  lecture,
  matches,
  onStart,
}: {
  lecture: Lecture
  matches: (c: ChapterSummary) => boolean
  onStart: (chapter: ChapterSummary) => void
}) {
  const chapters = lecture.chapters.filter(matches)
  if (chapters.length === 0) return null
  return (
    <section className="qz-group">
      <h2>{lecture.title}</h2>
      {chapters.map((chapter) => (
        <ChapterBlock key={chapter.id} chapter={chapter} onStart={onStart} />
      ))}
    </section>
  )
}

function ChapterBlock({
  chapter,
  onStart,
}: {
  chapter: ChapterSummary
  onStart: (chapter: ChapterSummary) => void
}) {
  const has = chapter.questionCount > 0
  // Không có câu trong ngân hàng nhưng có slide thì vẫn làm được đề AI
  const canStart = has || chapter.firstSlideId != null
  return (
    <article className={`qz-chapter ${has ? '' : 'muted'}`}>
      <header className="qz-chapter-head">
        <div>
          <div className="qz-tags">
            <span className={`qz-pill ${has ? 'ok' : ''}`}>
              {has ? 'Sẵn sàng ôn tập' : 'Chưa có câu hỏi'}
            </span>
            <span className="qz-mono">Chương {chapter.order}</span>
          </div>
          <h3>{chapter.title}</h3>
        </div>
        <div className="qz-count">
          <span>Ngân hàng</span>
          <strong>{chapter.questionCount}</strong>
          <em>câu</em>
        </div>
      </header>
      <div className="qz-set">
        <div className="qz-set-body">
          <div className="qz-set-title">
            <span className="qz-mono">Bộ {pad(chapter.order)}</span>
            <strong>Bộ 5 câu ngẫu nhiên - {chapter.title}</strong>
          </div>
          <p>
            {has
              ? `5 câu rút ngẫu nhiên từ ${chapter.questionCount} câu • Có đáp án và giải thích`
              : 'Giảng viên chưa thêm câu hỏi cho chương này'}
          </p>
        </div>
        {canStart ? (
          <button type="button" className="rm-btn primary sm" onClick={() => onStart(chapter)}>
            Bắt đầu làm
            <Icon name="arrow" size={14} />
          </button>
        ) : (
          <span className="rm-btn soft sm disabled">Chưa có câu hỏi</span>
        )}
      </div>
    </article>
  )
}