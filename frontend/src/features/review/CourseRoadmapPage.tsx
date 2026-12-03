import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { DropdownSelect } from '@/components/queryx/DropdownSelect'
import { Icon } from '@/components/queryx/Icon'
import { apiError } from '@/features/rooms/model'
import { lectureApi, useLectures } from '@/features/review/api'
import type { ChapterSummary } from '@/features/review/api'
import '@/features/review/review.css'
import '@/features/content/catalog.css'

const pad = (n: number) => String(n).padStart(2, '0')
// Bỏ dấu để tìm "chuan hoa" vẫn ra "Chuẩn hóa"
const plain = (s: string) =>
  s
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/đ/g, 'd')
    .toLowerCase()

type Status = 'all' | 'ready' | 'empty'

/** Bài giảng — màn 1: danh sách chương của các bài giảng (bố cục đồng bộ với màn Phòng học). */
export function CourseRoadmapPage() {
  const { data, isLoading, error } = useLectures()
  const [lectureId, setLectureId] = useState('all')
  const [order, setOrder] = useState('all')
  const [status, setStatus] = useState<Status>('all')
  const [search, setSearch] = useState('')

  const lectures = data ?? []
  const titles = new Map<number, string>()
  const lectureOf = new Map<number, number>()
  lectures.forEach((l) =>
    l.chapters.forEach((c) => {
      titles.set(c.id, l.title)
      lectureOf.set(c.id, l.id)
    }),
  )
  const allChapters = lectures.flatMap((l) => l.chapters)
  const slides = allChapters.reduce((sum, c) => sum + c.slideCount, 0)
  const questions = allChapters.reduce((sum, c) => sum + c.questionCount, 0)
  const first = allChapters.find((c) => c.firstSlideId != null)
  const orders = [...new Set(allChapters.map((c) => c.order))].sort((a, b) => a - b)

  // Lọc theo bài giảng / thứ tự chương / từ khoá trước, rồi mới đếm theo trạng thái cho các tab
  const scoped = allChapters.filter(
    (c) =>
      (lectureId === 'all' || String(lectureOf.get(c.id)) === lectureId) &&
      (order === 'all' || c.order === Number(order)) &&
      plain(`${c.title} ${titles.get(c.id) ?? ''}`).includes(plain(search.trim())),
  )
  const isReady = (c: ChapterSummary) => c.firstSlideId != null
  const chapters = scoped.filter((c) => status === 'all' || (status === 'ready') === isReady(c))

  return (
    <div className="qz-page catalog-page rooms-page">
      <div className="qc-head workspace-heading">
        <div className="qc-head-top">
          <div className="qc-title">
            <h1>Bài giảng</h1>
          </div>
          <div className="qc-head-actions">
            <Link className="rm-btn soft" to="/workspace/quiz">
              Ôn tập trắc nghiệm
            </Link>
            {first && (
              <Link
                className="rm-btn primary"
                to={`/workspace/lectures/slides/${first.firstSlideId}`}
              >
                <Icon name="play" />
                Bắt đầu học
              </Link>
            )}
          </div>
        </div>
      </div>

      <div className="qx-stats">
        {[
          { label: 'BÀI GIẢNG', value: lectures.length, icon: 'book' },
          { label: 'CHƯƠNG', value: allChapters.length, icon: 'grid' },
          { label: 'BÀI HỌC (SLIDE)', value: slides, icon: 'play' },
          { label: 'CÂU HỎI ÔN TẬP', value: questions, icon: 'exam' },
        ].map((s) => (
          <div className="qx-stat" key={s.label}>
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

      <section>
        <div className="qx-section-heading">
          <div>
            <h2>
              <span className="qx-heading-line" />
              Danh sách chương <small>{chapters.length}</small>
            </h2>
          </div>
          <div className="rm-tabs qx-room-types" aria-label="Lọc trạng thái chương">
            {(
              [
                ['all', 'Tất cả', scoped.length],
                ['ready', 'Sẵn sàng học', scoped.filter(isReady).length],
                ['empty', 'Chưa có bài học', scoped.filter((c) => !isReady(c)).length],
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
              placeholder="Tìm chương, ERD, BCNF, SQL…"
            />
          </div>
          <DropdownSelect aria-label="Lọc theo bài giảng" value={lectureId} onChange={setLectureId}>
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

        {isLoading && <div className="qx-panel qx-empty">Đang tải bài giảng…</div>}
        {error && <div className="qx-alert error">{apiError(error)}</div>}
        {data && allChapters.length === 0 && (
          <div className="qx-panel qx-empty">Chưa có chương nào.</div>
        )}
        {allChapters.length > 0 && chapters.length === 0 && (
          <div className="qx-panel qx-empty">Không có chương nào khớp bộ lọc.</div>
        )}
        {chapters.length > 0 && (
          <div className="rm-list">
            {chapters.map((chapter) => (
              <ChapterCard
                key={chapter.id}
                chapter={chapter}
                lectureTitle={lectures.length > 1 ? titles.get(chapter.id) : undefined}
              />
            ))}
          </div>
        )}
      </section>
    </div>
  )
}

function ChapterCard({
  chapter,
  lectureTitle,
}: {
  chapter: ChapterSummary
  lectureTitle?: string
}) {
  const [open, setOpen] = useState(false)
  const empty = chapter.firstSlideId == null

  return (
    <article className={`rm-chapter ${empty ? 'muted' : ''}`}>
      <div className="rm-chapter-head">
        <div className="rm-chapter-main">
          <span className="rm-num">{pad(chapter.order)}</span>
          <div className="rm-chapter-text">
            <div className="rm-tags">
              <span className={`rm-pill ${empty ? '' : 'ok'}`}>
                {empty ? 'Chưa có bài học' : 'Sẵn sàng học'}
              </span>
              <span className="rm-mono">Chương {chapter.order}</span>
              {lectureTitle && <span className="rm-badge soft">{lectureTitle}</span>}
            </div>
            <h3>
              Chương {chapter.order}: {chapter.title}
            </h3>
          </div>
        </div>
        <div className="rm-actions">
          {chapter.questionCount > 0 ? (
            <Link className="rm-btn soft sm" to={`/workspace/quiz/${chapter.id}`}>
              Ôn tập
            </Link>
          ) : (
            <span className="rm-btn soft sm disabled">Ôn tập</span>
          )}
          {empty ? (
            <span className="rm-btn primary sm disabled">Vào học</span>
          ) : (
            <Link
              className="rm-btn primary sm"
              to={`/workspace/lectures/slides/${chapter.firstSlideId}`}
            >
              Vào học
              <Icon name="arrow" size={14} />
            </Link>
          )}
        </div>
      </div>

      <div className="rm-meta">
        <span>
          <Icon name="book" size={13} />
          {chapter.slideCount} bài học
        </span>
        <span>
          <Icon name="exam" size={13} />
          {chapter.questionCount} câu hỏi ôn tập
        </span>
        {!empty && (
          <button
            type="button"
            className="rm-link"
            aria-expanded={open}
            onClick={() => setOpen(!open)}
          >
            {open ? 'Ẩn danh sách bài học' : 'Xem danh sách bài học'}
          </button>
        )}
      </div>

      {open && <LessonList chapterId={chapter.id} />}
    </article>
  )
}

/** Chỉ tải danh sách slide khi người dùng mở rộng chương (cùng cache với trang xem slide). */
function LessonList({ chapterId }: { chapterId: number }) {
  const { data, isLoading, error } = useQuery({
    queryKey: ['lecture-chapter', chapterId],
    queryFn: () => lectureApi.chapter(chapterId),
  })
  if (isLoading) return <div className="rm-note">Đang tải bài học…</div>
  if (error) return <div className="qx-alert error">{apiError(error)}</div>
  return (
    <ul className="rm-lessons">
      <li className="rm-lessons-title">Danh sách bài học trong chương:</li>
      {data?.slides.map((slide, index) => (
        <li key={slide.id}>
          <Link to={`/workspace/lectures/slides/${slide.id}`}>
            <span className="idx">{index + 1}</span>
            {slide.title}
            <span className="go">Học →</span>
          </Link>
        </li>
      ))}
    </ul>
  )
}