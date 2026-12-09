import { useEffect, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link, useParams, useSearchParams } from 'react-router'
import { Icon } from '@/components/queryx/Icon'
import { apiError } from '@/features/rooms/model'
import { lectureApi, revisionSessionApi } from '@/features/review/api'
import { QuestionCard } from '@/features/review/components/QuestionCard'
import '@/features/review/review.css'

const QUIZ_SIZE = 5
const pad = (n: number) => String(n).padStart(2, '0')
const clock = (s: number) => `${pad(Math.floor(s / 60))}:${pad(s % 60)}`

/** Trắc nghiệm — màn 2: làm lần lượt các câu hỏi ngẫu nhiên của một chương. */
export function ChapterQuizPage() {
  const chapterId = Number(useParams().chapterId)
  // ?mode=ai: đề do AI tạo từ slide của chương; mặc định: rút ngẫu nhiên từ ngân hàng câu hỏi
  const ai = useSearchParams()[0].get('mode') === 'ai'
  const [round, setRound] = useState(0) // đổi số này để lấy đợt câu hỏi mới
  const [index, setIndex] = useState(0)
  // results[i] = true/false khi câu i đã trả lời, undefined khi chưa làm
  const [results, setResults] = useState<boolean[]>([])
  const [elapsed, setElapsed] = useState(0)
  const { data, isLoading, error, refetch, isFetching } = useQuery({
    queryKey: ['chapter-quiz', chapterId, ai ? 'ai' : 'bank', round],
    queryFn: () =>
      ai ? lectureApi.aiQuiz(chapterId, QUIZ_SIZE) : lectureApi.quiz(chapterId, QUIZ_SIZE),
    enabled: Number.isInteger(chapterId),
    staleTime: Infinity,
    refetchOnWindowFocus: false,
    retry: ai ? false : 3, // gọi AI tốn thời gian/lượt dùng: lỗi thì để người dùng tự thử lại
  })

  const total = data?.questions.length ?? 0
  const finished = data !== undefined && index >= total
  const current = data?.questions[index]
  const answered = results[index] !== undefined
  const doneCount = results.filter((r) => r !== undefined).length
  const correctCount = results.filter(Boolean).length
  const running = total > 0 && !finished

  // Log phiên ôn tập cho admin (bảng session_revisions): mỗi đợt câu hỏi = 1 phiên,
  // lưu danh sách câu + giờ bắt đầu/kết thúc. Không lưu điểm hay đáp án đã chọn.
  // Lỗi ghi log không được làm hỏng việc ôn tập nên bỏ qua.
  type LogSession = { round: number; id: Promise<number | null>; closed: boolean }
  const session = useRef<LogSession | null>(null)
  useEffect(() => {
    if (!data || data.questions.length === 0 || session.current?.round === round) return
    session.current = {
      round,
      closed: false,
      // Đề AI: backend đã tạo phiên khi sinh đề (để đếm lượt AI/ngày) -> dùng luôn phiên đó
      id: data.sessionId
        ? Promise.resolve(data.sessionId)
        : revisionSessionApi
            .start(
              chapterId,
              data.questions.map((q) => q.id),
            )
            .then((r) => r.id)
            .catch(() => null),
    }
  }, [data, round, chapterId])

  // Xem kết quả = hoàn thành (ghi end_at)
  useEffect(() => {
    const current = session.current
    if (!finished || !current || current.closed) return
    current.closed = true
    void current.id.then((id) => {
      if (id) revisionSessionApi.end(id).catch(() => {})
    })
  }, [finished])

  // Rời đợt khi chưa xem kết quả = bỏ dở: sang trang khác trong web, bấm "Làm đợt mới",
  // tải lại hoặc đóng tab.
  const pendingAbandon = useRef<{ round: number; timer: number } | null>(null)
  useEffect(() => {
    const abandon = (current: LogSession | null) => {
      if (!current || current.closed) return
      current.closed = true
      void current.id.then((id) => {
        if (id) revisionSessionApi.abandon(id)
      })
    }
    // React StrictMode (dev) tháo rồi gắn lại effect ngay với cùng round: huỷ lần bỏ dở vừa hẹn
    if (pendingAbandon.current?.round === round) clearTimeout(pendingAbandon.current.timer)
    const onPageHide = () => abandon(session.current)
    window.addEventListener('pagehide', onPageHide)
    return () => {
      window.removeEventListener('pagehide', onPageHide)
      const current = session.current // phiên của đợt đang rời đi
      pendingAbandon.current = { round, timer: window.setTimeout(() => abandon(current), 0) }
    }
  }, [round])

  // Đồng hồ tự do: chạy khi đang làm bài, dừng khi xem kết quả
  useEffect(() => {
    if (!running) return
    const timer = setInterval(() => setElapsed((s) => s + 1), 1000)
    return () => clearInterval(timer)
  }, [running])

  function restart() {
    setRound(round + 1)
    setIndex(0)
    setResults([])
    setElapsed(0)
  }

  const percent = (n: number) => (total ? Math.round((n / total) * 100) : 0)
  const accuracy = doneCount ? ((correctCount / doneCount) * 100).toFixed(1) : '—'

  return (
    <div className="qc-page catalog-page rooms-page">
      <div className="qc-head workspace-heading">
        <div className="qc-head-top">
          <div className="qc-title">
            <h1>Bài trắc nghiệm</h1>
          </div>
          <div className="qc-head-actions">
            <Link className="rm-btn soft" to="/workspace/quiz">
              Danh sách chương
            </Link>
            {data && total > 0 && (
              <button type="button" className="rm-btn primary" onClick={restart}>
                <Icon name="refresh" />
                Làm đợt mới
              </button>
            )}
          </div>
        </div>
      </div>

      <div className="qx-stats">
        {[
          {
            label: 'TIẾN TRÌNH',
            value: total ? `Câu ${pad(Math.min(index + 1, total))}` : '—',
            sub: total ? `/ ${total} câu` : '',
            icon: 'flag',
          },
          {
            label: 'HOÀN THÀNH',
            value: `${percent(doneCount)}%`,
            sub: `${doneCount} câu đã làm`,
            icon: 'check',
          },
          { label: 'THỜI GIAN', value: clock(elapsed), sub: '', icon: 'clock' },
          {
            label: 'ĐỘ CHÍNH XÁC',
            value: doneCount ? `${accuracy}%` : '—',
            sub: `${correctCount}/${doneCount} câu đúng`,
            icon: 'chart',
          },
        ].map((s) => (
          <div className="qx-stat" key={s.label}>
            <div>
              <span>{s.label}</span>
              <strong>
                {isLoading ? '—' : s.value}
                {s.sub && !isLoading && <small className="qc-stat-sub"> {s.sub}</small>}
              </strong>
            </div>
            <span className="qx-stat-icon">
              <Icon name={s.icon} size={23} />
            </span>
          </div>
        ))}
      </div>

      <section className="qc-section">
        <div className="qx-section-heading">
          <div>
            <h2>
              <span className="qx-heading-line" />
              {data ? data.chapter.title : error && !isFetching ? 'Chưa tạo được đề' : 'Đang tải…'}
            </h2>
            {data && (
              <p>
                {data.chapter.lectureTitle} ·{' '}
                {ai ? 'Đề do AI tạo từ nội dung slide' : 'Câu hỏi từ ngân hàng của chương'}
              </p>
            )}
          </div>
        </div>

        {isFetching && !data && (
          <div className="qx-panel qx-empty">
            {ai
              ? 'AI đang đọc slide và soạn đề, thường mất khoảng 10–60 giây…'
              : 'Đang tải câu hỏi…'}
          </div>
        )}
        {error && !isFetching && (
          <div className="qx-alert error qc-error">
            <span>{apiError(error)}</span>
            {ai && (
              <span className="qc-error-actions">
                <button type="button" className="rm-btn soft sm" onClick={() => void refetch()}>
                  Thử lại
                </button>
                <Link className="rm-btn primary sm" to={`/workspace/quiz/${chapterId}`}>
                  Làm đề ngân hàng câu hỏi
                </Link>
              </span>
            )}
          </div>
        )}
        {data && total === 0 && (
          <div className="qx-panel qx-empty">Chương này chưa có câu hỏi ôn tập.</div>
        )}

        {data && total > 0 && (
          <>
            <div className="qc-layout">
              <div className="qc-main">
                {current && !finished && (
                  <>
                    <section className="qc-card">
                      <div className="qc-card-head">
                        <span className="qc-tag red">CÂU HỎI {pad(index + 1)}</span>
                        <span className="qc-tag">Chương: {data.chapter.title}</span>
                        {current.source && (
                          <span className="qc-tag mono">Nguồn: {current.source}</span>
                        )}
                      </div>
                      <QuestionCard
                        key={`${round}-${current.id}`}
                        question={current}
                        onChecked={(correct) =>
                          setResults((prev) => {
                            const next = [...prev]
                            next[index] = correct
                            return next
                          })
                        }
                      />
                    </section>

                    <section className="qc-nav">
                      <span className="qc-nav-hint">
                        {answered
                          ? 'Đã trả lời, bạn có thể chuyển câu tiếp theo.'
                          : 'Chọn đáp án rồi bấm “Kiểm tra”.'}
                      </span>
                      <button
                        type="button"
                        className="rm-btn primary"
                        disabled={!answered}
                        onClick={() => setIndex(index + 1)}
                      >
                        {index + 1 < total
                          ? `Câu tiếp theo (Câu ${pad(index + 2)})`
                          : 'Xem kết quả'}
                        <Icon name="arrow" size={14} />
                      </button>
                    </section>
                  </>
                )}

                {finished && (
                  <section className="qc-card qc-summary">
                    <span className="qc-tag red">HOÀN THÀNH ĐỢT LUYỆN TẬP</span>
                    <h2>
                      Đúng {correctCount}/{total} câu
                    </h2>
                    <p>
                      Độ chính xác {percent(correctCount)}% • Thời gian {clock(elapsed)}. Kết quả
                      chỉ để ôn tập, không được tính điểm hay lưu lại.
                    </p>
                    <div className="qc-summary-actions">
                      <Link className="rm-btn soft" to="/workspace/lectures">
                        Xem lại bài giảng
                      </Link>
                      <button type="button" className="rm-btn primary" onClick={restart}>
                        Làm đợt mới
                      </button>
                    </div>
                  </section>
                )}
              </div>

              <aside className="qc-side">
                <div className="qc-map">
                  <header>
                    <h2>Bản đồ câu hỏi</h2>
                    <span>{total} câu trắc nghiệm</span>
                  </header>
                  <div className="qc-grid">
                    {data.questions.map((q, i) => {
                      const state =
                        results[i] === true
                          ? 'ok'
                          : results[i] === false
                            ? 'bad'
                            : i === index && !finished
                              ? 'cur'
                              : ''
                      return (
                        <span
                          key={q.id}
                          className={`qc-cell ${state}`}
                          aria-current={state === 'cur'}
                        >
                          {pad(i + 1)}
                        </span>
                      )
                    })}
                  </div>
                  <ul className="qc-legend">
                    <li>
                      <i className="ok" />
                      Đã làm đúng ({correctCount} câu)
                    </li>
                    <li>
                      <i className="bad" />
                      Làm sai ({doneCount - correctCount} câu)
                    </li>
                    <li>
                      <i className="cur" />
                      Đang trả lời
                    </li>
                    <li>
                      <i />
                      Chưa làm ({total - doneCount} câu)
                    </li>
                  </ul>
                </div>
              </aside>
            </div>
          </>
        )}
      </section>
    </div>
  )
}