import { useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link, useNavigate, useParams } from 'react-router'
import { Icon } from '@/components/queryx/Icon'
import { apiError } from '@/features/rooms/model'
import { lectureApi } from '@/features/review/api'
import type { SlideDetail } from '@/features/review/api'
import { QuestionCard } from '@/features/review/components/QuestionCard'
import { SlidePresenter } from '@/features/review/components/SlidePresenter'
import { slideFrameUrl, slideOpenUrl } from '@/features/review/pdf'
import '@/features/review/review.css'

const ZOOMS = [75, 100, 125, 150]

/** Lấy tên file từ đường dẫn slide, ví dụ /slides/ch3.pdf -> ch3.pdf */
function fileName(url: string) {
    // Link Google không có tên file trong URL (đuôi là /view, /edit...)
    if (url.includes('docs.google.com/presentation')) return 'Google Slides'
    if (url.includes('drive.google.com') || url.includes('docs.google.com')) return 'Google Drive'
    const last = url.split('?')[0].split('/').pop() || url
    try {
        return decodeURIComponent(last)
    } catch {
        return last
    }
}

/** Bài giảng — màn 3: slide chi tiết. Hết slide thì hiện câu hỏi checkpoint:
 *  đúng -> học tiếp; sai -> xem lại slide hoặc trả lời câu khác. Không lưu kết quả. */
export function SlideViewerPage() {
    const slideId = Number(useParams().slideId)
    const { data, isLoading, error } = useQuery({
        queryKey: ['lecture-slide', slideId],
        queryFn: () => lectureApi.slide(slideId),
        enabled: Number.isInteger(slideId),
    })
    if (isLoading) return <div className="qx-panel qx-empty">Đang tải bài học…</div>
    if (error) return <div className="qx-alert error">{apiError(error)}</div>
    if (!data) return null
    // key: đổi slide thì đặt lại toàn bộ trạng thái câu hỏi
    return <SlideViewer key={data.id} slide={data} />
}

function SlideViewer({ slide }: { slide: SlideDetail }) {
    const navigate = useNavigate()
    const stageRef = useRef<HTMLDivElement>(null)
    const [phase, setPhase] = useState<'slide' | 'question'>('slide')
    const [pointer, setPointer] = useState(0)
    const [result, setResult] = useState<boolean | null>(null)
    const [zoom, setZoom] = useState(100)
    // Vào bài là mở popup trình chiếu (kiểu Google Slides); đóng popup để xem dạng nhúng
    const [presenting, setPresenting] = useState(true)

    // Danh sách bài của chương (cùng cache với màn 2) để vẽ cột thumbnail
    const chapter = useQuery({
        queryKey: ['lecture-chapter', slide.chapterId],
        queryFn: () => lectureApi.chapter(slide.chapterId),
    })
    const slides = chapter.data?.slides ?? []
    const nextSlide = slides.find((s) => s.id === slide.nextSlideId)

    // Ưu tiên câu hỏi gắn với slide này, sau đó mới tới câu khác của chương
    const pool = [...slide.questions, ...slide.fallbackQuestions]
    const current = pool[pointer]
    const chapterUrl = `/workspace/lectures/chapters/${slide.chapterId}`
    const slideUrl = (id: number) => `/workspace/lectures/slides/${id}`

    function goNext() {
        navigate(slide.nextSlideId ? slideUrl(slide.nextSlideId) : chapterUrl)
    }
    function onContinue() {
        // Slide không có câu hỏi checkpoint thì đi tiếp luôn
        if (slide.questions.length === 0) goNext()
        else {
            setPointer(0)
            setResult(null)
            setPhase('question')
        }
    }
    function present() {
        setPhase('slide')
        setPresenting(true)
    }
    function zoomBy(step: number) {
        const i = ZOOMS.indexOf(zoom)
        setZoom(ZOOMS[Math.min(ZOOMS.length - 1, Math.max(0, i + step))])
    }

    return (
        <div className="sv-page">
            {presenting && (
                <SlidePresenter
                    url={slide.url}
                    title={slide.title}
                    subtitle={`${slide.chapterTitle} • Bài ${slide.index}/${slide.total}`}
                    onClose={() => setPresenting(false)}
                    finishLabel={
                        slide.questions.length > 0
                            ? 'Làm câu hỏi củng cố'
                            : slide.nextSlideId
                              ? 'Bài tiếp theo'
                              : 'Hoàn thành chương'
                    }
                    onFinish={() => {
                        setPresenting(false)
                        onContinue()
                    }}
                />
            )}
            <header className="sv-top">
                <div className="sv-top-info">
                    <span className="sv-tag">PDF / SLIDE</span>
                    <strong title={fileName(slide.url)}>{fileName(slide.url)}</strong>
                    <span className="sv-dot">•</span>
                    <span className="sv-sub">
                        {slide.chapterTitle} • Bài {slide.index}/{slide.total}
                    </span>
                </div>
                <div className="sv-top-actions">
                    <a className="sv-btn" href={slideOpenUrl(slide.url)} target="_blank" rel="noreferrer" download>
                        Tải tệp gốc
                    </a>
                    <button className="sv-btn red" type="button" onClick={present}>
                        <Icon name="play" size={12} />
                        Trình chiếu
                    </button>
                </div>
            </header>

            <div className="sv-bar">
                <div className="sv-bar-group">
                    {slide.prevSlideId ? (
                        <Link className="sv-ico" to={slideUrl(slide.prevSlideId)} aria-label="Bài trước">
                            ‹
                        </Link>
                    ) : (
                        <span className="sv-ico disabled">‹</span>
                    )}
                    <span className="sv-page-no">
                        <b>{slide.index}</b>
                        <i>/ {slide.total}</i>
                    </span>
                    {slide.nextSlideId ? (
                        <Link className="sv-ico" to={slideUrl(slide.nextSlideId)} aria-label="Bài sau">
                            ›
                        </Link>
                    ) : (
                        <span className="sv-ico disabled">›</span>
                    )}
                </div>
                <div className="sv-bar-group">
                    <button className="sv-ico" type="button" aria-label="Thu nhỏ" onClick={() => zoomBy(-1)}>
                        −
                    </button>
                    <span className="sv-zoom">{zoom}%</span>
                    <button className="sv-ico" type="button" aria-label="Phóng to" onClick={() => zoomBy(1)}>
                        +
                    </button>
                </div>
            </div>

            <div className="sv-body">
                <aside className="sv-side" aria-label="Danh sách bài trong chương">
                    <div className="sv-side-head">
                        <span>Slide Decks ({slides.length || slide.total})</span>
                        <small>PDF View</small>
                    </div>
                    <div className="sv-thumbs">
                        {slides.map((s, i) => {
                            const active = s.id === slide.id
                            return (
                                <Link
                                    key={s.id}
                                    to={slideUrl(s.id)}
                                    className={`sv-thumb ${active ? 'active' : ''}`}
                                    aria-current={active ? 'page' : undefined}
                                >
                                    <div className="sv-thumb-head">
                                        <span>Bài {i + 1}</span>
                                        {active && <em>ĐANG XEM</em>}
                                    </div>
                                    <div className="sv-thumb-card">
                                        <i />
                                        <p>{s.title}</p>
                                        <small>
                                            {i + 1}/{slides.length}
                                        </small>
                                    </div>
                                </Link>
                            )
                        })}
                    </div>
                </aside>

                <div className="sv-stage" ref={stageRef}>
                    {phase === 'slide' ? (
                        <div className="sv-sheet">
                            <div className="sv-zoomer" style={{ width: `${zoom}%` }}>
                                <iframe className="sv-frame" src={slideFrameUrl(slide.url)} allowFullScreen title={slide.title} />
                            </div>
                            <p className="sv-help">
                                Không xem được slide?{' '}
                                <button type="button" className="sv-link" onClick={present}>
                                    Mở trình chiếu
                                </button>{' '}
                                hoặc{' '}
                                <a href={slideOpenUrl(slide.url)} target="_blank" rel="noreferrer">
                                    mở ở tab mới
                                </a>
                            </p>
                        </div>
                    ) : (
                        <div className="sv-question">
                            <div className="rv-eyebrow">Câu hỏi kiểm tra • Bài {slide.index}</div>
                            <QuestionCard
                                key={current.id}
                                question={current}
                                onChecked={(correct) => setResult(correct)}
                            />
                            {result === true && (
                                <div className="rv-actions">
                                    <span />
                                    <button className="qx-btn primary" onClick={goNext}>
                                        {slide.nextSlideId ? 'Học bài tiếp theo →' : 'Hoàn thành chương'}
                                    </button>
                                </div>
                            )}
                            {result === false && (
                                <div className="rv-actions">
                                    <button className="qx-btn" onClick={() => setPhase('slide')}>
                                        Xem lại slide
                                    </button>
                                    {pool.length > 1 && (
                                        <button
                                            className="qx-btn primary"
                                            onClick={() => {
                                                setPointer((pointer + 1) % pool.length)
                                                setResult(null)
                                            }}
                                        >
                                            Trả lời câu khác
                                        </button>
                                    )}
                                </div>
                            )}
                        </div>
                    )}
                </div>
            </div>

            <footer className="sv-foot">
                <Link className="sv-back" to={chapterUrl}>
                    ← Quay lại mục lục chương
                </Link>
                <div className="sv-foot-actions">
                    <Link className="sv-btn light" to={`/workspace/quiz/${slide.chapterId}`}>
                        <Icon name="exam" size={13} />
                        Ôn tập trắc nghiệm chương
                    </Link>
                    {phase === 'slide' && (
                        <button className="sv-btn red lg" type="button" onClick={onContinue}>
                            {slide.questions.length > 0
                                ? 'Làm câu hỏi củng cố'
                                : slide.nextSlideId
                                    ? 'Tiếp tục →'
                                    : 'Hoàn thành chương'}
                        </button>
                    )}
                </div>
                <div className="sv-next">
                    {nextSlide ? (
                        <>
                            <span>Tiếp theo:</span>
                            <Link to={slideUrl(nextSlide.id)}>
                                Bài {slide.index + 1} - {nextSlide.title} →
                            </Link>
                        </>
                    ) : (
                        <span>Đây là bài cuối của chương</span>
                    )}
                </div>
            </footer>
        </div>
    )
}