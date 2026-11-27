import { useCallback, useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import type { PDFDocumentProxy, RenderTask } from 'pdfjs-dist'
import { Icon } from '@/components/queryx/Icon'
import { driveSource, googleEmbedUrl, loadPdf, slideOpenUrl } from '@/features/review/pdf'
import '@/features/review/presenter.css'

interface Props {
    url: string
    title: string
    subtitle?: string
    startPage?: number
    onClose: () => void
    /** Nút ở trang cuối, ví dụ "Làm câu hỏi củng cố" */
    finishLabel?: string
    onFinish?: () => void
}

const ZOOMS = [0.5, 0.75, 1, 1.25, 1.5, 2]

/** Vẽ một trang PDF lên canvas, vừa khung (fit) theo width/height cho trước. */
async function paint(
    doc: PDFDocumentProxy,
    pageNo: number,
    canvas: HTMLCanvasElement,
    box: { width: number; height: number },
    onTask?: (task: RenderTask) => void,
): Promise<void> {
    const page = await doc.getPage(pageNo)
    const base = page.getViewport({ scale: 1 })
    const fit = Math.min(box.width / base.width, box.height / base.height)
    const ratio = window.devicePixelRatio || 1
    const viewport = page.getViewport({ scale: fit * ratio })
    canvas.width = Math.floor(viewport.width)
    canvas.height = Math.floor(viewport.height)
    canvas.style.width = `${Math.floor(viewport.width / ratio)}px`
    canvas.style.height = `${Math.floor(viewport.height / ratio)}px`
    const task = page.render({ canvas, viewport })
    onTask?.(task)
    try {
        await task.promise
    } catch {
        /* bị huỷ do chuyển trang nhanh */
    }
}

function Thumb({
    doc,
    pageNo,
    active,
    onPick,
}: {
    doc: PDFDocumentProxy
    pageNo: number
    active: boolean
    onPick: () => void
}) {
    const ref = useRef<HTMLCanvasElement>(null)
    const button = useRef<HTMLButtonElement>(null)
    useEffect(() => {
        const canvas = ref.current
        if (!canvas) return
        // Chỉ vẽ thumbnail khi cuộn tới (slide dài hàng trăm trang)
        const observer = new IntersectionObserver((entries) => {
            if (entries.some((e) => e.isIntersecting)) {
                observer.disconnect()
                void paint(doc, pageNo, canvas, { width: 150, height: 100 })
            }
        })
        observer.observe(canvas)
        return () => observer.disconnect()
    }, [doc, pageNo])
    useEffect(() => {
        if (active) button.current?.scrollIntoView({ block: 'nearest' })
    }, [active])
    return (
        <button
            ref={button}
            type="button"
            className={`gp-thumb ${active ? 'on' : ''}`}
            onClick={onPick}
            aria-label={`Trang ${pageNo}`}
            aria-current={active ? 'page' : undefined}
        >
            <span>{pageNo}</span>
            <canvas ref={ref} />
        </button>
    )
}

/** Popup trình chiếu slide. Link Google Drive / Google Slides -> nhúng iframe của Google;
 *  file PDF (/slides/..., file upload) -> tự vẽ bằng pdf.js. */
export function SlidePresenter(props: Props) {
    const embed = googleEmbedUrl(props.url)
    // Link Drive: ưu tiên PDF do backend tải về; lỗi thì cho chuyển sang trình xem nhúng của Google
    const [useEmbed, setUseEmbed] = useState(() => Boolean(embed) && !driveSource(props.url))
    if (embed && useEmbed) return <EmbedPresenter {...props} embed={embed} />
    return <PdfPresenter {...props} onFallback={embed ? () => setUseEmbed(true) : undefined} />
}

/** Slide trên Google Drive/Slides: Google tự lo chuyển trang, popup chỉ thêm khung, toàn màn hình, đóng. */
function EmbedPresenter({ url, embed, title, subtitle, onClose, finishLabel, onFinish }: Props & { embed: string }) {
    const root = useRef<HTMLDivElement>(null)
    const [full, setFull] = useState(false)
    const [loaded, setLoaded] = useState(false)

    useEffect(() => {
        const old = document.body.style.overflow
        document.body.style.overflow = 'hidden'
        root.current?.focus()
        const sync = () => setFull(document.fullscreenElement === root.current)
        document.addEventListener('fullscreenchange', sync)
        return () => {
            document.body.style.overflow = old
            document.removeEventListener('fullscreenchange', sync)
        }
    }, [])

    const toggleFull = () => {
        if (document.fullscreenElement) void document.exitFullscreen?.()
        else void root.current?.requestFullscreen?.()
    }

    return createPortal(
        <div
            className={`gp-overlay ${full ? 'full' : ''}`}
            ref={root}
            role="dialog"
            aria-modal="true"
            aria-label={`Trình chiếu: ${title}`}
            tabIndex={-1}
            onKeyDown={(e) => {
                if (e.key === 'Escape' && !document.fullscreenElement) onClose()
            }}
        >
            <header className="gp-top">
                <div className="gp-title">
                    <span className="gp-logo">
                        <Icon name="play" size={14} />
                    </span>
                    <div>
                        <strong title={title}>{title}</strong>
                        {subtitle && <small>{subtitle}</small>}
                    </div>
                </div>
                <div className="gp-tools">
                    <a className="gp-tool" href={url} target="_blank" rel="noreferrer" title="Mở trên Google Drive">
                        <Icon name="arrow" size={15} />
                    </a>
                    <button type="button" className="gp-tool" onClick={toggleFull} title="Toàn màn hình">
                        {full ? '⤡' : '⤢'}
                    </button>
                    <button type="button" className="gp-tool close" onClick={onClose} title="Đóng (Esc)">
                        <Icon name="close" size={16} />
                    </button>
                </div>
            </header>
            <div className="gp-body">
                <div className="gp-stage gp-embed">
                    {!loaded && (
                        <div className="gp-msg">
                            <span className="gp-spin" />
                            Đang tải slide từ Google Drive…
                        </div>
                    )}
                    <iframe
                        src={embed}
                        title={title}
                        allow="autoplay; fullscreen"
                        allowFullScreen
                        onLoad={() => setLoaded(true)}
                    />
                </div>
            </div>
            <footer className="gp-foot">
                <div className="gp-foot-row">
                    <span className="gp-hint">
                        Không xem được? Kiểm tra file đã chia sẻ “Bất kỳ ai có đường liên kết” trên Google Drive.
                    </span>
                    {onFinish && finishLabel && (
                        <button type="button" className="gp-finish ready" onClick={onFinish}>
                            {finishLabel} →
                        </button>
                    )}
                </div>
            </footer>
        </div>,
        document.body,
    )
}

/** Trình chiếu slide PDF dạng popup giống Google Slides:
 *  cột thumbnail, ←/→ chuyển trang, F toàn màn hình, Esc đóng, click nửa phải/trái để tới/lùi. */
function PdfPresenter({
    url,
    title,
    subtitle,
    startPage = 1,
    onClose,
    finishLabel,
    onFinish,
    onFallback,
}: Props & { onFallback?: () => void }) {
    const [doc, setDoc] = useState<PDFDocumentProxy | null>(null)
    const [error, setError] = useState('')
    const [page, setPage] = useState(startPage)
    const [zoom, setZoom] = useState(1)
    const [thumbs, setThumbs] = useState(() => window.innerWidth > 760)
    const [full, setFull] = useState(false)
    const root = useRef<HTMLDivElement>(null)
    const stage = useRef<HTMLDivElement>(null)
    const canvas = useRef<HTMLCanvasElement>(null)
    const task = useRef<RenderTask | null>(null)
    // Các lần vẽ trang chính chạy nối tiếp nhau: pdf.js không cho 2 lần render cùng một canvas
    const queue = useRef<Promise<void>>(Promise.resolve())
    const seq = useRef(0)
    const [size, setSize] = useState({ width: 0, height: 0 })
    const total = doc?.numPages ?? 0
    const last = total > 0 && page >= total

    useEffect(() => {
        let alive = true
        loadPdf(url)
            .then((d) => alive && setDoc(d))
            .catch(() =>
                alive &&
                setError(
                    driveSource(url)
                        ? 'Backend không tải được slide từ Google Drive (file chưa chia sẻ công khai hoặc backend không có mạng).'
                        : 'Không mở được file slide. Hãy thử tải tệp gốc.',
                ),
            )
        return () => {
            alive = false
        }
    }, [url])

    // Khoá cuộn trang nền khi popup mở
    useEffect(() => {
        const old = document.body.style.overflow
        document.body.style.overflow = 'hidden'
        root.current?.focus()
        return () => {
            document.body.style.overflow = old
        }
    }, [])

    useEffect(() => {
        const el = stage.current
        if (!el) return
        const observer = new ResizeObserver(([entry]) => {
            const { width, height } = entry.contentRect
            setSize({ width, height })
        })
        observer.observe(el)
        return () => observer.disconnect()
    }, [])

    useEffect(() => {
        const target = canvas.current
        if (!doc || !target || size.width < 10) return
        const box = { width: (size.width - 32) * zoom, height: (size.height - 32) * zoom }
        const id = ++seq.current
        task.current?.cancel()
        queue.current = queue.current.then(async () => {
            if (id !== seq.current) return // đã có yêu cầu vẽ mới hơn
            await paint(doc, Math.min(page, doc.numPages), target, box, (t) => {
                task.current = t
            })
        })
    }, [doc, page, size, zoom])

    useEffect(() => {
        const sync = () => setFull(document.fullscreenElement === root.current)
        document.addEventListener('fullscreenchange', sync)
        return () => document.removeEventListener('fullscreenchange', sync)
    }, [])

    const go = useCallback(
        (next: number) => setPage((p) => Math.max(1, Math.min(total || 1, next === 0 ? p : next))),
        [total],
    )
    const toggleFull = useCallback(() => {
        if (document.fullscreenElement) void document.exitFullscreen?.()
        else void root.current?.requestFullscreen?.()
    }, [])

    function onKey(e: React.KeyboardEvent) {
        const keys: Record<string, () => void> = {
            ArrowRight: () => go(page + 1),
            ArrowDown: () => go(page + 1),
            PageDown: () => go(page + 1),
            ' ': () => go(page + 1),
            ArrowLeft: () => go(page - 1),
            ArrowUp: () => go(page - 1),
            PageUp: () => go(page - 1),
            Backspace: () => go(page - 1),
            Home: () => go(1),
            End: () => go(total),
            f: toggleFull,
            F: toggleFull,
            t: () => setThumbs((v) => !v),
            Escape: () => {
                if (!document.fullscreenElement) onClose()
            },
        }
        const action = keys[e.key]
        if (action && !(e.target instanceof HTMLInputElement)) {
            e.preventDefault()
            action()
        }
    }

    function zoomBy(step: number) {
        const i = ZOOMS.indexOf(zoom)
        setZoom(ZOOMS[Math.max(0, Math.min(ZOOMS.length - 1, i + step))])
    }

    function onStageClick(e: React.MouseEvent<HTMLDivElement>) {
        if (zoom > 1) return // đang phóng to: click để cuộn, không chuyển trang
        const rect = e.currentTarget.getBoundingClientRect()
        go(e.clientX - rect.left > rect.width / 2 ? page + 1 : page - 1)
    }

    return createPortal(
        <div
            className={`gp-overlay ${full ? 'full' : ''}`}
            ref={root}
            role="dialog"
            aria-modal="true"
            aria-label={`Trình chiếu: ${title}`}
            tabIndex={-1}
            onKeyDown={onKey}
        >
            <header className="gp-top">
                <div className="gp-title">
                    <span className="gp-logo">
                        <Icon name="play" size={14} />
                    </span>
                    <div>
                        <strong title={title}>{title}</strong>
                        {subtitle && <small>{subtitle}</small>}
                    </div>
                </div>
                <div className="gp-tools">
                    <button
                        type="button"
                        className={`gp-tool ${thumbs ? 'on' : ''}`}
                        onClick={() => setThumbs(!thumbs)}
                        title="Ẩn/hiện danh sách trang (T)"
                    >
                        <Icon name="grid" size={15} />
                    </button>
                    <span className="gp-sep" />
                    <button type="button" className="gp-tool" onClick={() => zoomBy(-1)} title="Thu nhỏ">
                        −
                    </button>
                    <button type="button" className="gp-zoom" onClick={() => setZoom(1)} title="Vừa khung">
                        {Math.round(zoom * 100)}%
                    </button>
                    <button type="button" className="gp-tool" onClick={() => zoomBy(1)} title="Phóng to">
                        +
                    </button>
                    <span className="gp-sep" />
                    <a className="gp-tool" href={slideOpenUrl(url)} target="_blank" rel="noreferrer" title="Tải tệp gốc">
                        <Icon name="upload" size={15} style={{ transform: 'rotate(180deg)' }} />
                    </a>
                    <button type="button" className="gp-tool" onClick={toggleFull} title="Toàn màn hình (F)">
                        {full ? '⤡' : '⤢'}
                    </button>
                    <button type="button" className="gp-tool close" onClick={onClose} title="Đóng (Esc)">
                        <Icon name="close" size={16} />
                    </button>
                </div>
            </header>

            <div className="gp-body">
                {thumbs && doc && (
                    <aside className="gp-thumbs" aria-label="Danh sách trang">
                        {Array.from({ length: total }, (_, i) => (
                            <Thumb key={i} doc={doc} pageNo={i + 1} active={page === i + 1} onPick={() => go(i + 1)} />
                        ))}
                    </aside>
                )}
                <div className={`gp-stage ${zoom > 1 ? 'zoomed' : ''}`} ref={stage} onClick={onStageClick}>
                    {error ? (
                        <div className="gp-msg gp-error" onClick={(e) => e.stopPropagation()}>
                            <span>{error}</span>
                            {onFallback && (
                                <button type="button" className="gp-finish ready" onClick={onFallback}>
                                    Xem bằng trình xem Google Drive
                                </button>
                            )}
                        </div>
                    ) : !doc ? (
                        <div className="gp-msg">
                            <span className="gp-spin" />
                            Đang tải slide…
                        </div>
                    ) : null}
                    <canvas ref={canvas} className="gp-canvas" hidden={!doc || !!error} />
                    {doc && (
                        <>
                            <button
                                type="button"
                                className="gp-nav prev"
                                disabled={page <= 1}
                                aria-label="Trang trước"
                                onClick={(e) => {
                                    e.stopPropagation()
                                    go(page - 1)
                                }}
                            >
                                ‹
                            </button>
                            <button
                                type="button"
                                className="gp-nav next"
                                disabled={last}
                                aria-label="Trang sau"
                                onClick={(e) => {
                                    e.stopPropagation()
                                    go(page + 1)
                                }}
                            >
                                ›
                            </button>
                        </>
                    )}
                </div>
            </div>

            <footer className="gp-foot">
                <div className="gp-progress" aria-hidden="true">
                    <i style={{ width: total ? `${(page / total) * 100}%` : 0 }} />
                </div>
                <div className="gp-foot-row">
                    <div className="gp-pager">
                        <button type="button" onClick={() => go(page - 1)} disabled={page <= 1}>
                            ‹
                        </button>
                        <label>
                            <input
                                aria-label="Số trang"
                                value={page}
                                inputMode="numeric"
                                onChange={(e) => {
                                    const n = Number(e.target.value)
                                    if (Number.isInteger(n) && n > 0) go(n)
                                }}
                            />
                            <span>/ {total || '…'}</span>
                        </label>
                        <button type="button" onClick={() => go(page + 1)} disabled={last}>
                            ›
                        </button>
                    </div>
                    <span className="gp-hint">← → chuyển trang · F toàn màn hình · T danh sách trang · Esc đóng</span>
                    {onFinish && finishLabel && (
                        <button
                            type="button"
                            className={`gp-finish ${last ? 'ready' : ''}`}
                            onClick={onFinish}
                            title={last ? '' : 'Bạn có thể làm ngay hoặc xem hết slide trước'}
                        >
                            {finishLabel} →
                        </button>
                    )}
                </div>
            </footer>
        </div>,
        document.body,
    )
}