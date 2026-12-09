import { Fragment, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Icon } from '@/components/queryx/Icon'
import { useSession } from '@/features/auth/session'
import { apiError } from '@/features/rooms/model'
import { revisionSessionApi, useLectures } from '@/features/review/api'
import type { RevisionSession } from '@/features/review/api'
import '@/features/review/review.css'

const PAGE = 50
const STATUS: Record<RevisionSession['status'], string> = {
    finished: 'Hoàn thành',
    in_progress: 'Đang làm',
    abandoned: 'Bỏ dở',
}

const time = (value: string | null) =>
    value
        ? new Date(value).toLocaleString('vi-VN', {
              hour: '2-digit',
              minute: '2-digit',
              second: '2-digit',
              day: '2-digit',
              month: '2-digit',
              year: 'numeric',
          })
        : '—'

const duration = (s: number | null) =>
    s === null ? '—' : s < 60 ? `${s} giây` : `${Math.floor(s / 60)} phút ${s % 60} giây`

/** Admin: log các phiên ôn tập trắc nghiệm (bảng session_revisions + session_revision_questions):
 *  ai ôn chương nào, lúc nào, gồm những câu nào. Không có điểm vì ôn tập không phải bài thi. */
export function QuizSessionsPage() {
    const session = useSession()
    const client = useQueryClient()
    const lectures = useLectures()
    const chapters = lectures.data?.flatMap((l) => l.chapters.map((c) => ({ ...c, lecture: l.title }))) ?? []
    const [chapterId, setChapterId] = useState<number | undefined>()
    const [state, setState] = useState<RevisionSession['status'] | undefined>()
    const [search, setSearch] = useState('')
    const [q, setQ] = useState('')
    const [offset, setOffset] = useState(0)
    const [open, setOpen] = useState<number | null>(null)
    const isAdmin = session?.user.role === 'admin'

    const params = { chapterId, state, q: q || undefined, limit: PAGE, offset }
    const logs = useQuery({
        queryKey: ['quiz-sessions', params],
        queryFn: () => revisionSessionApi.list(params),
        enabled: isAdmin,
        refetchInterval: 30_000,
    })
    const remove = useMutation({
        mutationFn: (id: number) => revisionSessionApi.remove(id),
        onSuccess: () => void client.invalidateQueries({ queryKey: ['quiz-sessions'] }),
    })

    if (!isAdmin) {
        return <div className="qx-panel qx-empty">Chỉ quản trị viên được xem log ôn tập.</div>
    }

    const total = logs.data?.total ?? 0
    const filter = (apply: () => void) => {
        apply()
        setOffset(0)
    }

    return (
        <div className="ql-page">
            <nav className="rm-crumbs" aria-label="Đường dẫn">
                <span>Quản trị</span>
                <span className="sep">/</span>
                <b className="cur">Log ôn tập trắc nghiệm</b>
            </nav>

            <section className="ql-head">
                <div>
                    <div className="rm-badges">
                        <span className="rm-badge red">ADMIN</span>
                        <span className="rm-badge soft">{total} PHIÊN</span>
                    </div>
                    <h1>Log phiên ôn tập trắc nghiệm</h1>
                    <p>
                        Mỗi lần sinh viên bắt đầu một đợt câu hỏi là một phiên (bảng <code>session_revisions</code>).
                        Hệ thống ghi giờ bắt đầu, giờ xem kết quả và các câu trong đợt, không lưu điểm. Phiên chưa xem
                        kết quả được tính là bỏ dở khi sinh viên rời trang, làm đợt mới hoặc đã quá 30 phút.
                    </p>
                </div>
            </section>

            <div className="ql-filters">
                <form
                    className="rm-search"
                    onSubmit={(e) => {
                        e.preventDefault()
                        filter(() => setQ(search.trim()))
                    }}
                >
                    <Icon name="search" size={14} />
                    <input
                        aria-label="Tìm sinh viên"
                        placeholder="Tìm username hoặc họ tên, Enter để lọc"
                        value={search}
                        onChange={(e) => setSearch(e.target.value)}
                    />
                </form>
                <select
                    aria-label="Lọc theo chương"
                    value={chapterId ?? ''}
                    onChange={(e) => filter(() => setChapterId(e.target.value ? Number(e.target.value) : undefined))}
                >
                    <option value="">Tất cả chương</option>
                    {chapters.map((c) => (
                        <option key={c.id} value={c.id}>
                            {c.lecture} — Chương {c.order}: {c.title}
                        </option>
                    ))}
                </select>
                <select
                    aria-label="Lọc theo trạng thái"
                    value={state ?? ''}
                    onChange={(e) =>
                        filter(() => setState((e.target.value || undefined) as RevisionSession['status'] | undefined))
                    }
                >
                    <option value="">Mọi trạng thái</option>
                    {Object.entries(STATUS).map(([key, label]) => (
                        <option key={key} value={key}>
                            {label}
                        </option>
                    ))}
                </select>
            </div>

            {logs.error && <div className="qx-alert error">{apiError(logs.error)}</div>}
            {remove.error && <div className="qx-alert error">{apiError(remove.error)}</div>}
            {logs.isLoading && <div className="qx-panel qx-empty">Đang tải log…</div>}
            {logs.data?.items.length === 0 && <div className="qx-panel qx-empty">Chưa có phiên ôn tập nào.</div>}

            {logs.data && logs.data.items.length > 0 && (
                <div className="ql-table-wrap">
                    <table className="ql-table">
                        <thead>
                            <tr>
                                <th>#</th>
                                <th>Sinh viên</th>
                                <th>Chương</th>
                                <th>Bắt đầu</th>
                                <th>Kết thúc</th>
                                <th>Thời lượng</th>
                                <th>Câu hỏi</th>
                                <th>Trạng thái</th>
                                <th />
                            </tr>
                        </thead>
                        <tbody>
                            {logs.data.items.map((log) => (
                                <Fragment key={log.id}>
                                    <tr>
                                        <td className="ql-mono">{log.id}</td>
                                        <td>
                                            <strong>{log.fullName ?? log.username}</strong>
                                            <small className="ql-mono">{log.username}</small>
                                        </td>
                                        <td>
                                            <strong>{log.chapterTitle}</strong>
                                            <small>{log.lectureTitle}</small>
                                        </td>
                                        <td className="ql-nowrap">{time(log.startedAt)}</td>
                                        <td className="ql-nowrap">{time(log.endedAt)}</td>
                                        <td className="ql-nowrap">{duration(log.durationSeconds)}</td>
                                        <td>
                                            <button
                                                type="button"
                                                className="ql-link"
                                                disabled={log.questionCount === 0}
                                                onClick={() => setOpen(open === log.id ? null : log.id)}
                                            >
                                                {log.questionCount} câu {log.questionCount > 0 && (open === log.id ? '▲' : '▼')}
                                            </button>
                                        </td>
                                        <td>
                                            <span className={`ql-status ${log.status}`}>{STATUS[log.status]}</span>
                                        </td>
                                        <td>
                                            <button
                                                type="button"
                                                className="ql-delete"
                                                title="Xoá log này"
                                                disabled={remove.isPending}
                                                onClick={() => {
                                                    if (window.confirm(`Xoá log phiên #${log.id}?`)) remove.mutate(log.id)
                                                }}
                                            >
                                                <Icon name="trash" size={14} />
                                            </button>
                                        </td>
                                    </tr>
                                    {open === log.id && (
                                        <tr className="ql-detail">
                                            <td />
                                            <td colSpan={8}>
                                                <ol>
                                                    {log.questions.map((q) => (
                                                        <li key={q.id}>
                                                            <span className="ql-mono">#{q.id}</span> {q.content}
                                                        </li>
                                                    ))}
                                                </ol>
                                            </td>
                                        </tr>
                                    )}
                                </Fragment>
                            ))}
                        </tbody>
                    </table>
                </div>
            )}

            {total > PAGE && (
                <div className="ql-pager">
                    <button
                        type="button"
                        className="rm-btn soft sm"
                        disabled={offset === 0}
                        onClick={() => setOffset(Math.max(0, offset - PAGE))}
                    >
                        ← Trước
                    </button>
                    <span>
                        {offset + 1}–{Math.min(offset + PAGE, total)} / {total}
                    </span>
                    <button
                        type="button"
                        className="rm-btn soft sm"
                        disabled={offset + PAGE >= total}
                        onClick={() => setOffset(offset + PAGE)}
                    >
                        Sau →
                    </button>
                </div>
            )}
        </div>
    )
}