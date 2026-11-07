import { useState } from 'react'
import { Link } from 'react-router'
import { Icon } from '@/components/queryx/Icon'
import { apiError } from '@/features/rooms/model'
import { useLectures } from '@/features/review/api'
import type { ChapterSummary, Lecture } from '@/features/review/api'
import '@/features/review/review.css'

const pad = (n: number) => String(n).padStart(2, '0')
// Bỏ dấu để tìm "chuan hoa" vẫn ra "Chuẩn hóa"
const MARKS = new RegExp('[\\u0300-\\u036f]', 'g')
const plain = (s: string) => s.normalize('NFD').replace(MARKS, '').replace(/đ/g, 'd').toLowerCase()

type Status = 'all' | 'ready' | 'empty'
const STATUSES: { key: Status; label: string }[] = [
    { key: 'all', label: 'Toàn bộ' },
    { key: 'ready', label: 'Đã có câu hỏi' },
    { key: 'empty', label: 'Chưa có câu hỏi' },
]

/** Trắc nghiệm — màn 1: các chương trong chương trình học. */
export function QuizChaptersPage() {
    const { data, isLoading, error } = useLectures()
    const [search, setSearch] = useState('')
    const [chapterOrder, setChapterOrder] = useState<number | null>(null)
    const [status, setStatus] = useState<Status>('all')

    const allChapters = data?.flatMap((l) => l.chapters) ?? []
    const orders = [...new Set(allChapters.map((c) => c.order))].sort((a, b) => a - b)
    const bank = allChapters.reduce((sum, c) => sum + c.questionCount, 0)
    const ready = allChapters.filter((c) => c.questionCount > 0)
    const first = ready[0]
    const query = plain(search.trim())

    const matches = (c: ChapterSummary) =>
        (chapterOrder === null || c.order === chapterOrder) &&
        (status === 'all' || (status === 'ready') === c.questionCount > 0) &&
        plain(c.title).includes(query)

    return (
        <div className="qz-page">
            <nav className="rm-crumbs" aria-label="Đường dẫn">
                <span>Cổng học tập</span>
                <span className="sep">/</span>
                <span>Ôn tập trắc nghiệm</span>
                <span className="sep">/</span>
                <b className="cur">Danh mục chương &amp; bộ câu hỏi</b>
            </nav>

            {isLoading && <div className="qx-panel qx-empty">Đang tải danh sách chương…</div>}
            {error && <div className="qx-alert error">{apiError(error)}</div>}
            {data?.length === 0 && <div className="qx-panel qx-empty">Chưa có chương trình học.</div>}

            {data && data.length > 0 && (
                <>
                    <section className="qz-hero">
                        <div className="qz-hero-main">
                            <div className="rm-badges">
                                <span className="rm-badge red">ÔN TẬP</span>
                                <span className="rm-badge soft">{allChapters.length} CHƯƠNG</span>
                            </div>
                            <h1>Ôn tập Trắc nghiệm Lý thuyết</h1>
                            <p>
                                Mỗi lượt làm gồm 5 câu hỏi ngẫu nhiên của chương bạn chọn, có giải thích sau khi trả
                                lời. Kết quả không tính điểm và không được lưu.
                            </p>
                            <div className="qz-cta">
                                {first ? (
                                    <Link className="rm-btn primary" to={`/workspace/quiz/${first.id}`}>
                                        <Icon name="play" size={14} />
                                        Bắt đầu: Chương {first.order} - {first.title}
                                    </Link>
                                ) : (
                                    <span className="rm-btn primary disabled">Chưa có câu hỏi</span>
                                )}
                                <Link className="rm-btn soft" to="/workspace/lectures">
                                    <Icon name="book" size={14} />
                                    Về bài giảng
                                </Link>
                            </div>
                        </div>
                        <div className="qz-stats">
                            <div className="qz-stat">
                                <span>Ngân hàng câu</span>
                                <strong>{bank}</strong>
                                <em>câu</em>
                            </div>
                            <div className="qz-stat">
                                <span>Chương có câu hỏi</span>
                                <strong>{ready.length}</strong>
                                <em>/ {allChapters.length}</em>
                            </div>
                            <div className="qz-stat">
                                <span>Mỗi lượt làm</span>
                                <strong>5</strong>
                                <em>câu ngẫu nhiên</em>
                            </div>
                        </div>
                    </section>

                    <section className="qz-filter">
                        <label className="rm-search qz-search">
                            <Icon name="search" size={14} />
                            <input
                                aria-label="Tìm chương"
                                placeholder="Tìm chủ đề, từ khóa (ERD, BCNF, SQL Join...)"
                                value={search}
                                onChange={(e) => setSearch(e.target.value)}
                            />
                        </label>
                        <div className="qz-row">
                            <b>Chương:</b>
                            <button
                                type="button"
                                className={`qz-chip ${chapterOrder === null ? 'on' : ''}`}
                                onClick={() => setChapterOrder(null)}
                            >
                                Tất cả ({allChapters.length})
                            </button>
                            {orders.map((o) => (
                                <button
                                    key={o}
                                    type="button"
                                    className={`qz-chip ${chapterOrder === o ? 'on' : ''}`}
                                    onClick={() => setChapterOrder(o)}
                                >
                                    Chương {o}
                                </button>
                            ))}
                        </div>
                        <div className="qz-row">
                            <b>Trạng thái:</b>
                            {STATUSES.map((s) => (
                                <button
                                    key={s.key}
                                    type="button"
                                    className={`qz-tag ${status === s.key ? 'on' : ''}`}
                                    onClick={() => setStatus(s.key)}
                                >
                                    {s.label}
                                </button>
                            ))}
                        </div>
                    </section>

                    <div className="qz-layout">
                        <div className="qz-main">
                            {data.map((lecture) => (
                                <LectureGroup key={lecture.id} lecture={lecture} matches={matches} />
                            ))}
                        </div>

                        <aside className="qz-side">
                            <div className="qz-note">
                                <div className="qz-note-head">
                                    <Icon name="check" size={14} />
                                    <strong>Cách ôn tập</strong>
                                </div>
                                <ul>
                                    <li>Chọn một chương rồi bấm “Bắt đầu làm”.</li>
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
                </>
            )}
        </div>
    )
}

function LectureGroup({
    lecture,
    matches,
}: {
    lecture: Lecture
    matches: (c: ChapterSummary) => boolean
}) {
    const chapters = lecture.chapters.filter(matches)
    if (chapters.length === 0) return null
    return (
        <section className="qz-group">
            <h2>{lecture.title}</h2>
            {chapters.map((chapter) => (
                <ChapterBlock key={chapter.id} chapter={chapter} />
            ))}
        </section>
    )
}

function ChapterBlock({ chapter }: { chapter: ChapterSummary }) {
    const has = chapter.questionCount > 0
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
                {has ? (
                    <Link className="rm-btn primary sm" to={`/workspace/quiz/${chapter.id}`}>
                        Bắt đầu làm
                        <Icon name="arrow" size={14} />
                    </Link>
                ) : (
                    <span className="rm-btn soft sm disabled">Chưa có câu hỏi</span>
                )}
            </div>
        </article>
    )
}