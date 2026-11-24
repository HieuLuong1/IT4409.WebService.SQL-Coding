import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link, useParams } from 'react-router'
import { Icon } from '@/components/queryx/Icon'
import { apiError } from '@/features/rooms/model'
import { lectureApi, useLectures } from '@/features/review/api'
import type { SlideSummary } from '@/features/review/api'
import { SlidePresenter } from '@/features/review/components/SlidePresenter'
import '@/features/review/review.css'

const pad = (n: number) => String(n).padStart(2, '0')

/** Bài giảng — màn 2: chi tiết một chương và danh sách bài học (slide). */
export function ChapterLessonsPage() {
    const chapterId = Number(useParams().chapterId)
    const { data, isLoading, error } = useQuery({
        queryKey: ['lecture-chapter', chapterId],
        queryFn: () => lectureApi.chapter(chapterId),
        enabled: Number.isInteger(chapterId),
    })
    // Số câu hỏi và vị trí chương lấy từ danh sách bài giảng (cùng cache với màn 1)
    const lectures = useLectures()
    const lecture = lectures.data?.find((l) => l.id === data?.lectureId)
    const summary = lecture?.chapters.find((c) => c.id === chapterId)
    const questionCount = summary?.questionCount ?? 0
    const first = data?.slides[0]
    const [preview, setPreview] = useState<SlideSummary | null>(null)

    return (
        <div className="rl-page">
            {preview && (
                <SlidePresenter
                    url={preview.url}
                    title={preview.title}
                    subtitle={data?.title}
                    onClose={() => setPreview(null)}
                />
            )}
            <nav className="rm-crumbs" aria-label="Đường dẫn">
                <span>Cổng học tập sinh viên</span>
                <span className="sep">/</span>
                <Link to="/workspace/lectures">Học lý thuyết</Link>
                {data && (
                    <>
                        <span className="sep">/</span>
                        <span>{data.lectureTitle}</span>
                        <span className="sep">/</span>
                        <b className="cur">
                            Chương {data.order}: {data.title}
                        </b>
                    </>
                )}
            </nav>

            {isLoading && <div className="qx-panel qx-empty">Đang tải bài học…</div>}
            {error && <div className="qx-alert error">{apiError(error)}</div>}

            {data && (
                <>
                    <section className="rl-hero">
                        <div className="rl-hero-top">
                            <div className="rl-hero-main">
                                <div className="rm-badges">
                                    <span className="rm-badge red">CHƯƠNG {pad(data.order)}</span>
                                    <span className="rm-badge soft">{data.lectureTitle}</span>
                                </div>
                                <h1>
                                    Chương {data.order}: {data.title}
                                </h1>
                                <p>
                                    Học lần lượt {data.slides.length} bài học bên dưới, sau đó ôn tập bằng câu hỏi
                                    trắc nghiệm của chương.
                                </p>
                            </div>
                            <div className="rl-hero-actions">
                                {questionCount > 0 ? (
                                    <Link className="rm-btn soft sm" to={`/workspace/quiz/${data.id}`}>
                                        <Icon name="exam" size={14} />
                                        Ôn tập trắc nghiệm ({questionCount} câu)
                                    </Link>
                                ) : (
                                    <span className="rm-btn soft sm disabled">
                                        <Icon name="exam" size={14} />
                                        Chưa có câu hỏi ôn tập
                                    </span>
                                )}
                                {first ? (
                                    <Link className="rm-btn primary sm" to={`/workspace/lectures/slides/${first.id}`}>
                                        <Icon name="play" size={14} />
                                        Bắt đầu học
                                    </Link>
                                ) : (
                                    <span className="rm-btn primary sm disabled">Chưa có bài học</span>
                                )}
                            </div>
                        </div>

                        <div className="rl-stats">
                            <div className="rl-stat">
                                <span>Quy mô tài liệu</span>
                                <strong>{data.slides.length}</strong>
                                <em>bài học (slide)</em>
                            </div>
                            <div className="rl-stat">
                                <span>Câu hỏi ôn tập</span>
                                <strong>{questionCount}</strong>
                                <em>câu trắc nghiệm</em>
                            </div>
                            <div className="rl-stat">
                                <span>Vị trí trong bài giảng</span>
                                <strong>{data.order}</strong>
                                <em>/ {lecture?.chapters.length ?? '—'} chương</em>
                            </div>
                        </div>
                    </section>

                    <section className="rl-card">
                        <header className="rl-card-head">
                            <h2>
                                <Icon name="book" size={18} />
                                Danh mục bài học
                            </h2>
                            <span className="rm-badge">{data.slides.length} bài học</span>
                        </header>

                        {data.slides.length === 0 ? (
                            <div className="qx-empty">Chương này chưa có bài học.</div>
                        ) : (
                            <ol className="rl-lessons">
                                {data.slides.map((slide, index) => (
                                    <li key={slide.id} className={`rl-lesson ${index === 0 ? 'first' : ''}`}>
                                        <span className="rl-icon">{pad(index + 1)}</span>
                                        <div className="rl-lesson-body">
                                            <div className="rl-lesson-title">
                                                <h3>
                                                    Bài {pad(index + 1)}: {slide.title}
                                                </h3>
                                                <span className={`rl-pill ${index === 0 ? 'red' : ''}`}>
                                                    {index === 0 ? 'BÀI ĐẦU TIÊN' : 'Đã mở khóa'}
                                                </span>
                                            </div>
                                            <div className="rl-lesson-meta">
                                                <span>
                                                    Bài {index + 1} / {data.slides.length}
                                                </span>
                                                <button
                                                    type="button"
                                                    className="rl-link"
                                                    onClick={() => setPreview(slide)}
                                                >
                                                    Xem nhanh slide
                                                </button>
                                            </div>
                                        </div>
                                        <Link
                                            className={`rm-btn sm ${index === 0 ? 'primary' : 'soft'}`}
                                            to={`/workspace/lectures/slides/${slide.id}`}
                                        >
                                            {index === 0 ? 'Bắt đầu học' : 'Học bài này'}
                                            <Icon name="arrow" size={14} />
                                        </Link>
                                    </li>
                                ))}
                            </ol>
                        )}
                    </section>

                    <aside className="rl-review">
                        <div className="rl-review-head">
                            <span className="rl-review-icon">
                                <Icon name="check" size={14} />
                            </span>
                            <strong>Ôn tập nhanh chương này</strong>
                        </div>
                        <p>
                            Làm 5 câu hỏi ngẫu nhiên
                            {questionCount > 0 ? ` (trên tổng ${questionCount} câu)` : ''} để kiểm tra kiến thức.
                            Kết quả không tính điểm và không được lưu.
                        </p>
                        <div className="rl-review-actions">
                            {questionCount > 0 ? (
                                <Link className="rm-btn primary sm" to={`/workspace/quiz/${data.id}`}>
                                    Làm trắc nghiệm
                                </Link>
                            ) : (
                                <span className="rm-btn primary sm disabled">Chưa có câu hỏi</span>
                            )}
                            <Link className="rm-btn soft sm" to="/workspace/lectures">
                                Về lộ trình học
                            </Link>
                        </div>
                    </aside>
                </>
            )}
        </div>
    )
}