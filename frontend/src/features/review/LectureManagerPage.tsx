import { useState } from 'react'
import { Link } from 'react-router'
import { App as AntApp } from 'antd'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Icon } from '@/components/queryx/Icon'
import { apiError } from '@/features/rooms/model'
import { manageApi } from '@/features/review/api'
import type { ManagedChapter, ManagedLecture, ManagedSlide } from '@/features/review/api'
import { ChapterForm, LectureForm, SlideForm } from '@/features/review/components/ManageForms'
import '@/features/content/catalog.css'
import '@/features/review/review.css'

// Bỏ dấu để tìm "chuan hoa" vẫn ra "Chuẩn hóa"; "đại" / "dai" vẫn ra "Đại"
const plain = (s: string) =>
  s
    .normalize('NFD')
    .toLowerCase()
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/đ/g, 'd')

type Editing =
  | { kind: 'lecture'; lecture?: ManagedLecture }
  | { kind: 'chapter'; lecture: ManagedLecture; chapter?: ManagedChapter }
  | { kind: 'slide'; chapter: ManagedChapter; slide?: ManagedSlide }
  | null
type Scope = 'mine' | 'all'

/** Màn "Bài giảng" của giáo viên: thêm, sửa, xoá bài giảng, chương và slide. */
export function LectureManagerPage() {
  const { modal, message } = AntApp.useApp()
  const client = useQueryClient()
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ['manage-lectures'],
    queryFn: manageApi.overview,
  })
  const [editing, setEditing] = useState<Editing>(null)
  const [scope, setScope] = useState<Scope>('mine')
  const [query, setQuery] = useState('')

  const lectures = data ?? []
  const editable = lectures.filter((l) => l.canEdit)
  // Tìm theo tên bài giảng hoặc tên chương. Khớp tên bài giảng -> hiện cả bài giảng;
  // chỉ khớp tên chương -> chỉ hiện những chương khớp.
  const q = plain(query.trim())
  const shown = lectures
    .filter((l) => scope === 'all' || l.canEdit)
    .map((lecture) => ({
      lecture,
      chapters:
        !q || plain(lecture.title).includes(q)
          ? lecture.chapters
          : lecture.chapters.filter((c) => plain(c.title).includes(q)),
    }))
    .filter(({ lecture, chapters }) => !q || plain(lecture.title).includes(q) || chapters.length)

  const chapters = editable.flatMap((l) => l.chapters)
  const stats = [
    { label: 'BÀI GIẢNG CỦA BẠN', value: editable.length, icon: 'book' },
    { label: 'CHƯƠNG', value: chapters.length, icon: 'grid' },
    { label: 'SLIDE', value: chapters.reduce((n, c) => n + c.slides.length, 0), icon: 'play' },
    {
      label: 'CÂU HỎI TRẮC NGHIỆM',
      value: chapters.reduce((n, c) => n + c.activeCount + c.hiddenCount, 0),
      icon: 'exam',
    },
  ]

  function reload() {
    void client.invalidateQueries({ queryKey: ['manage-lectures'] })
    void client.invalidateQueries({ queryKey: ['lectures'] }) // dữ liệu dùng chung với màn sinh viên
    void client.invalidateQueries({ queryKey: ['lecture-chapter'] })
  }

  function confirmDelete(title: string, content: string, action: () => Promise<unknown>) {
    modal.confirm({
      centered: true,
      className: 'qx-confirm-modal',
      width: 460,
      title,
      content,
      okText: 'Xoá',
      cancelText: 'Giữ lại',
      okButtonProps: { danger: true },
      onOk: async () => {
        try {
          await action()
          reload()
          void message.success('Đã xoá.')
        } catch (e) {
          void message.error(apiError(e))
          throw e
        }
      },
    })
  }

  return (
    <div className="qz-page catalog-page rooms-page">
      <div className="qc-head workspace-heading">
        <div className="qc-head-top">
          <div className="qc-title">
            <h1>Quản lý bài giảng</h1>
          </div>
          <div className="qc-head-actions">
            <button
              type="button"
              className="rm-btn primary"
              onClick={() => setEditing({ kind: 'lecture' })}
            >
              <Icon name="plus" />
              Thêm bài giảng
            </button>
          </div>
        </div>
      </div>

      <div className="qx-stats">
        {stats.map((s) => (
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

      <div className="qx-section-heading">
        <div>
          <h2>
            <span className="qx-heading-line" />
            Bài giảng, chương và slide
            <small>{shown.length}</small>
          </h2>
        </div>
        <div className="rm-tabs qx-room-types" aria-label="Bộ lọc">
          {(
            [
              ['mine', 'Bài giảng của tôi', editable.length],
              ['all', 'Tất cả bài giảng', lectures.length],
            ] as const
          ).map(([key, label, count]) => (
            <button
              key={key}
              type="button"
              aria-pressed={scope === key}
              className={`rm-tab ${scope === key ? 'active' : ''}`}
              onClick={() => setScope(key)}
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
            aria-label="Tìm bài giảng"
            value={query}
            placeholder="Tìm bài giảng hoặc chương…"
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
      </div>

      {isLoading && <div className="qx-panel qx-empty">Đang tải bài giảng…</div>}
      {error && (
        <div className="qx-alert error qc-error">
          <span>{apiError(error)}</span>
          <button type="button" className="rm-btn soft sm" onClick={() => void refetch()}>
            Thử lại
          </button>
        </div>
      )}
      {data && shown.length === 0 && (
        <div className="qx-panel qx-empty">
          {scope === 'mine' && !query
            ? 'Bạn chưa có bài giảng nào. Bấm "Thêm bài giảng" để bắt đầu.'
            : 'Không có bài giảng nào khớp bộ lọc.'}
        </div>
      )}

      <div className="mg-list">
        {shown.map(({ lecture, chapters }) => (
          <section key={lecture.id} className="mg-lecture">
            <header className="mg-lecture-head">
              <div>
                <h3>
                  {lecture.title}
                  {lecture.mine ? (
                    <span className="mg-badge mine">Của bạn</span>
                  ) : (
                    lecture.ownerName && <span className="mg-badge">{lecture.ownerName}</span>
                  )}
                </h3>
                {lecture.description && <p>{lecture.description}</p>}
              </div>
              {lecture.canEdit && (
                <div className="mg-actions">
                  <button
                    type="button"
                    className="rm-btn primary sm"
                    onClick={() => setEditing({ kind: 'chapter', lecture })}
                  >
                    <Icon name="plus" size={14} />
                    Thêm chương
                  </button>
                  <button
                    type="button"
                    className="mg-icon-btn"
                    title="Sửa bài giảng"
                    onClick={() => setEditing({ kind: 'lecture', lecture })}
                  >
                    <Icon name="edit" size={16} />
                  </button>
                  <button
                    type="button"
                    className="mg-icon-btn danger"
                    title="Xoá bài giảng"
                    onClick={() =>
                      confirmDelete(
                        `Xoá bài giảng "${lecture.title}"?`,
                        `Sẽ xoá luôn ${lecture.chapters.length} chương cùng toàn bộ slide, câu hỏi và log ôn tập của bài giảng này. Không hoàn tác được.`,
                        () => manageApi.deleteLecture(lecture.id),
                      )
                    }
                  >
                    <Icon name="trash" size={16} />
                  </button>
                </div>
              )}
            </header>

            {chapters.length === 0 && <p className="mg-empty">Chưa có chương nào.</p>}
            <ol className="mg-chapters">
              {chapters.map((chapter) => (
                <li key={chapter.id} className="mg-chapter">
                  <div className="mg-chapter-head">
                    <span className="mg-order">{String(chapter.order).padStart(2, '0')}</span>
                    <div className="mg-chapter-title">
                      <strong>{chapter.title}</strong>
                      <span>
                        {chapter.slides.length} slide · {chapter.activeCount} câu hỏi đang dùng
                        {chapter.hiddenCount > 0 && ` · ${chapter.hiddenCount} câu ẩn`}
                      </span>
                    </div>
                    <div className="mg-actions">
                      <Link className="rm-btn soft sm" to={`/workspace/quiz?chapter=${chapter.id}`}>
                        Câu hỏi
                      </Link>
                      {lecture.canEdit && (
                        <>
                          <button
                            type="button"
                            className="rm-btn soft sm"
                            onClick={() => setEditing({ kind: 'slide', chapter })}
                          >
                            <Icon name="plus" size={14} />
                            Slide
                          </button>
                          <button
                            type="button"
                            className="mg-icon-btn"
                            title="Sửa chương"
                            onClick={() => setEditing({ kind: 'chapter', lecture, chapter })}
                          >
                            <Icon name="edit" size={16} />
                          </button>
                          <button
                            type="button"
                            className="mg-icon-btn danger"
                            title="Xoá chương"
                            onClick={() =>
                              confirmDelete(
                                `Xoá chương "${chapter.title}"?`,
                                `Sẽ xoá luôn ${chapter.slides.length} slide, ${chapter.activeCount + chapter.hiddenCount} câu hỏi và log ôn tập của chương. Không hoàn tác được.`,
                                () => manageApi.deleteChapter(chapter.id),
                              )
                            }
                          >
                            <Icon name="trash" size={16} />
                          </button>
                        </>
                      )}
                    </div>
                  </div>

                  {chapter.slides.length > 0 && (
                    <ul className="mg-slides">
                      {chapter.slides.map((slide) => (
                        <li key={slide.id}>
                          <Icon name="play" size={14} />
                          <div className="mg-slide-text">
                            <span>{slide.title}</span>
                            {slide.warning && <small className="mg-warn">{slide.warning}</small>}
                          </div>
                          <Link
                            className="mg-link"
                            to={`/workspace/lectures/slides/${slide.id}`}
                            title="Xem slide như sinh viên"
                          >
                            Xem
                          </Link>
                          {lecture.canEdit && (
                            <>
                              <button
                                type="button"
                                className="mg-icon-btn"
                                title="Sửa slide"
                                onClick={() => setEditing({ kind: 'slide', chapter, slide })}
                              >
                                <Icon name="edit" size={15} />
                              </button>
                              <button
                                type="button"
                                className="mg-icon-btn danger"
                                title="Xoá slide"
                                onClick={() =>
                                  confirmDelete(
                                    `Xoá slide "${slide.title}"?`,
                                    'File trên Google Drive vẫn giữ nguyên, chỉ gỡ slide khỏi chương.',
                                    () => manageApi.deleteSlide(slide.id),
                                  )
                                }
                              >
                                <Icon name="trash" size={15} />
                              </button>
                            </>
                          )}
                        </li>
                      ))}
                    </ul>
                  )}
                </li>
              ))}
            </ol>
          </section>
        ))}
      </div>

      {editing?.kind === 'lecture' && (
        <LectureForm initial={editing.lecture} onClose={() => setEditing(null)} onSaved={reload} />
      )}
      {editing?.kind === 'chapter' && (
        <ChapterForm
          lecture={editing.lecture}
          initial={editing.chapter}
          onClose={() => setEditing(null)}
          onSaved={reload}
        />
      )}
      {editing?.kind === 'slide' && (
        <SlideForm
          chapter={editing.chapter}
          initial={editing.slide}
          onClose={() => setEditing(null)}
          onSaved={(warning) => {
            reload()
            if (warning) void message.warning(warning, 6)
          }}
        />
      )}
    </div>
  )
}