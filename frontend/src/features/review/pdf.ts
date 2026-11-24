import type { PDFDocumentProxy } from 'pdfjs-dist'
import { API_BASE_URL } from '@/api/client'

/** URL slide lưu trong DB -> URL tải được từ trình duyệt.
 *  File upload nằm ở backend (/api/v1/lectures/files/...), production backend khác origin. */
export function assetUrl(url: string) {
    if (!url.startsWith('/api/')) return url
    return API_BASE_URL.replace(/\/api\/v1$/, '') + url
}

let lib: Promise<typeof import('pdfjs-dist')> | null = null
const cache = new Map<string, Promise<PDFDocumentProxy>>()

/** Nạp pdf.js khi cần (tách bundle) và cache tài liệu theo URL. */
export function loadPdf(url: string): Promise<PDFDocumentProxy> {
    const src = pdfUrl(url)
    let doc = cache.get(src)
    if (!doc) {
        lib ??= Promise.all([
            import('pdfjs-dist'),
            import('pdfjs-dist/build/pdf.worker.min.mjs?url'),
        ]).then(([pdfjs, worker]) => {
            pdfjs.GlobalWorkerOptions.workerSrc = worker.default
            return pdfjs
        })
        doc = lib.then((pdfjs) => pdfjs.getDocument({ url: src }).promise)
        doc.catch(() => cache.delete(src))
        cache.set(src, doc)
    }
    return doc
}

/** Link Google Drive / Google Slides lưu trong bảng slides -> link nhúng (iframe) được.
 *  Trả về null nếu không phải link Google. File phải chia sẻ "Bất kỳ ai có đường liên kết". */
export function googleEmbedUrl(url: string): string | null {
    let u: URL
    try {
        u = new URL(url.trim())
    } catch {
        return null
    }
    const host = u.hostname
    if (host === 'drive.google.com') {
        // /file/d/<id>/view, /file/d/<id>/edit, /open?id=<id>, /uc?id=<id>
        const id = u.pathname.match(/\/file\/d\/([\w-]+)/)?.[1] ?? u.searchParams.get('id')
        return id ? `https://drive.google.com/file/d/${id}/preview` : null
    }
    if (host === 'docs.google.com') {
        // Bản "Publish to the web": /presentation/d/e/<pubId>/pub -> /embed
        const published = u.pathname.match(/\/presentation\/d\/e\/([\w-]+)/)?.[1]
        if (published) return `https://docs.google.com/presentation/d/e/${published}/embed?start=false&loop=false`
        const slides = u.pathname.match(/\/presentation\/d\/([\w-]+)/)?.[1]
        if (slides) return `https://docs.google.com/presentation/d/${slides}/embed?start=false&loop=false`
        const doc = u.pathname.match(/\/document\/d\/([\w-]+)/)?.[1]
        if (doc) return `https://docs.google.com/document/d/${doc}/preview`
    }
    return null
}

/** Link Google Drive / Slides / Docs -> loại + ID file (để backend tải PDF hộ). */
export function driveSource(url: string): { kind: 'file' | 'slides' | 'document'; id: string; key: string | null } | null {
    let u: URL
    try {
        u = new URL(url.trim())
    } catch {
        return null
    }
    const key = u.searchParams.get('resourcekey')
    if (u.hostname === 'drive.google.com') {
        const id = u.pathname.match(/\/file\/d\/([\w-]+)/)?.[1] ?? u.searchParams.get('id')
        return id ? { kind: 'file', id, key } : null
    }
    if (u.hostname === 'docs.google.com') {
        // Bản "Publish to the web" (/d/e/...) không xuất PDF được -> để chế độ nhúng xử lý
        if (/\/d\/e\//.test(u.pathname)) return null
        const slides = u.pathname.match(/\/presentation\/d\/([\w-]+)/)?.[1]
        if (slides) return { kind: 'slides', id: slides, key }
        const doc = u.pathname.match(/\/document\/d\/([\w-]+)/)?.[1]
        if (doc) return { kind: 'document', id: doc, key }
    }
    return null
}

/** URL file PDF để vẽ slide: link Google Drive -> qua backend (không phụ thuộc tài khoản Google
 *  của người xem), còn lại là file PDF tĩnh / file upload. */
export function pdfUrl(url: string) {
    const drive = driveSource(url)
    if (!drive) return assetUrl(url)
    const query = drive.key ? `?resourcekey=${encodeURIComponent(drive.key)}` : ''
    return `${API_BASE_URL}/lectures/drive/${drive.kind}/${drive.id}.pdf${query}`
}

/** URL cho iframe xem slide nhúng trong trang. */
export const slideFrameUrl = (url: string) => (driveSource(url) ? pdfUrl(url) : (googleEmbedUrl(url) ?? assetUrl(url)))

/** URL mở ở tab mới / tải về: link Google giữ nguyên link gốc. */
export const slideOpenUrl = (url: string) => (googleEmbedUrl(url) ? url : assetUrl(url))