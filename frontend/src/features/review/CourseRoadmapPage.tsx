import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { Icon } from '@/components/queryx/Icon'
import { apiError } from '@/features/rooms/model'
import { lectureApi, useLectures } from '@/features/review/api'
import type { ChapterSummary, Lecture } from '@/features/review/api'
import '@/features/review/review.css'

const pad = (n: number) => String(n).padStart(2, '0')
// Bỏ dấu để tìm "chuan hoa" vẫn ra "Chuẩn hóa"
const plain = (s: string) =>
    s
        .normalize('NFD')
        .replace(/[\u0300-\u036f]/g, '')
        .replace(/đ/g, 'd')
        .toLowerCase()

/** Bài giảng — màn 1: khung chương trình và lộ trình học. */
export function CourseRoadmapPage() {
    const { data, isLoading, error } = useLectures()
    // null = tab "Tất cả chương": gộp chương của mọi bài giảng trong một danh sách
    const [lectureId, setLectureId] = useState<number | null>(null)
    const [search, setSearch] = useState('')

    const titles = new Map<number, string>()
    data?.forEach((l) => l.chapters.forEach((c) => titles.set(c.id, l.title)))
    const all: Lecture | undefined = data && {
        id: 0,
        title: 'Tất cả bài giảng',
        description: `${data.length} bài giảng • học theo thứ tự từng chương`,
        chapters: data.flatMap((l) => l.chapters),
    }
    const showAll = lectureId === null
    const lecture = showAll ? all : (data?.find((l) => l.id === lectureId) ?? all)
    const chapters = lecture?.chapters.filter((c) =>
        plain(`${c.title} ${titles.get(c.id) ?? ''}`).includes(plain(search.trim())),
    )

    return (
        <div className="rm-page">
            <div className="rm-crumbs">
                <span>Cổng học tập sinh viên</span>
                <span className="sep">/</span>
                <span>Học lý thuyết</span>
                {lecture && (
                    <>
                        <span className="sep">/</span>
                        <b>{lecture.title}</b>
                    </>
                )}
            </div>

            {isLoading && <div className="qx-panel qx-empty">Đang tải bài giảng…</div>}
            {error && <div className="qx-alert error">{apiError(error)}</div>}
            {data?.length === 0 && <div className="qx-panel qx-empty">Chưa có bài giảng nào.</div>}

            {data && lecture && (
                <>
                    <Hero lecture={lecture} />

                    <div className="rm-toolbar">
                        <div className="rm-tabs" role="tablist" aria-label="Chọn bài giảng">
                            <button
                                type="button"
                                role="tab"
                                aria-selected={showAll}
                                className={`rm-tab ${showAll ? 'active' : ''}`}
                                onClick={() => setLectureId(null)}
                            >
                                Tất cả chương ({all?.chapters.length ?? 0})
                            </button>
                            {data.map((l) => (
                                <button
                                    key={l.id}
                                    type="button"
                                    role="tab"
                                    aria-selected={l.id === lecture.id}
                                    className={`rm-tab ${l.id === lecture.id ? 'active' : ''}`}
                                    title={l.title}
                                    onClick={() => setLectureId(l.id)}
                                >
                                    {l.title} ({l.chapters.length})
                                </button>
                            ))}
                        </div>
                        <label className="rm-search">
                            <Icon name="search" size={14} />
                            <input
                                aria-label="Tìm chương"
                                placeholder="Tìm chương, ERD, BCNF, SQL..."
                                value={search}
                                onChange={(e) => setSearch(e.target.value)}
                            />
                        </label>
                    </div>

                    {lecture.chapters.length === 0 ? (
                        <div className="qx-panel qx-empty">Chưa có chương nào.</div>
                    ) : chapters?.length === 0 ? (
                        <div className="qx-panel qx-empty">Không có chương nào khớp “{search}”.</div>
                    ) : (
                        <div className="rm-list">
                            {chapters?.map((chapter) => (
                                <ChapterCard
                                    key={chapter.id}
                                    chapter={chapter}
                                    lectureTitle={showAll && data.length > 1 ? titles.get(chapter.id) : undefined}
                                />
                            ))}
                        </div>
                    )}
                </>
            )}
        </div>
    )
}

function Hero({ lecture }: { lecture: Lecture }) {
    const slides = lecture.chapters.reduce((sum, c) => sum + c.slideCount, 0)
    const questions = lecture.chapters.reduce((sum, c) => sum + c.questionCount, 0)
    const ready = lecture.chapters.filter((c) => c.slideCount > 0).length
    const total = lecture.chapters.length
    const first = lecture.chapters.find((c) => c.slideCount > 0)

    return (
        <section className="rm-hero">
            <div className="rm-hero-main">
                <div className="rm-badges">
                    <span className="rm-badge red mono">LÝ THUYẾT</span>
                    <span className="rm-badge">{total} CHƯƠNG</span>
                    <span className="rm-badge soft">{slides} BÀI HỌC</span>
                </div>
                <h1>{lecture.title}</h1>
                {lecture.description && <p>{lecture.description}</p>}
                <div className="rm-cta">
                    {first ? (
                        <Link className="rm-btn primary" to={`/workspace/lectures/chapters/${first.id}`}>
                            <Icon name="play" size={14} />
                            Bắt đầu học: Chương {first.order}
                        </Link>
                    ) : (
                        <span className="rm-btn primary disabled">Chưa có bài học</span>
                    )}
                    <Link className="rm-btn soft" to="/workspace/quiz">
                        <Icon name="check" size={14} />
                        Ôn tập trắc nghiệm
                    </Link>
                </div>
            </div>

            <aside className="rm-stats-panel" aria-label="Tổng quan bài giảng">
                <header>
                    <span>Tổng quan</span>
                    <small>{total ? Math.round((ready / total) * 100) : 0}% SẴN SÀNG</small>
                </header>
                <div
                    className="rm-bar"
                    role="progressbar"
                    aria-valuemin={0}
                    aria-valuemax={total}
                    aria-valuenow={ready}
                >
                    <i style={{ width: `${total ? (ready / total) * 100 : 0}%` }} />
                </div>
                <div className="rm-stat">
                    <span>Chương đã có bài học</span>
                    <strong>{ready}</strong>
                    <em>/ {total}</em>
                </div>
                <div className="rm-stat">
                    <span>Bài học (slide)</span>
                    <strong>{slides}</strong>
                </div>
                <div className="rm-stat">
                    <span>Câu hỏi ôn tập</span>
                    <strong>{questions}</strong>
                </div>
            </aside>
        </section>
    )
}

function ChapterCard({ chapter, lectureTitle }: { chapter: ChapterSummary; lectureTitle?: string }) {
    const [open, setOpen] = useState(false)
    const empty = chapter.slideCount === 0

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
                        <Link className="rm-btn primary sm" to={`/workspace/lectures/chapters/${chapter.id}`}>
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

/** Chỉ tải danh sách bài học khi người dùng mở chương (cùng cache với màn 2). */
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