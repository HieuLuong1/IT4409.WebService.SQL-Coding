import { useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { App as AntApp } from 'antd'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Icon } from '@/components/queryx/Icon'
import { DropdownSelect } from '@/components/queryx/DropdownSelect'
import { apiError } from '@/features/rooms/model'
import { manageApi } from '@/features/review/api'
import type { ManagedQuestion, QuestionInput, QuestionStatus } from '@/features/review/api'
import { QuestionForm } from '@/features/review/components/ManageForms'
import '@/features/content/catalog.css'
import '@/features/review/review.css'

const plain = (s: string) =>
  s
    .normalize('NFD')
    .toLowerCase()
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/đ/g, 'd')

type Filter = 'all' | QuestionStatus

/** Màn "Ôn tập trắc nghiệm" của giáo viên: ngân hàng câu hỏi theo chương. */
export function QuestionBankPage() {
  const { modal, message } = AntApp.useApp()
  const client = useQueryClient()
  const [params, setParams] = useSearchParams()
  const overview = useQuery({ queryKey: ['manage-lectures'], queryFn: manageApi.overview })
  const lectures = useMemo(() => overview.data ?? [], [overview.data])

  // Bài giảng / chương đang xem lấy từ URL: ?chapter=… (từ màn Quản lý bài giảng) hoặc ?lecture=…;
  // mặc định là chương đầu tiên của bài giảng do mình tạo
  const allChapters = lectures.flatMap((l) => l.chapters.map((c) => ({ ...c, lecture: l })))
  const pickedLecture = lectures.find((l) => String(l.id) === params.get('lecture'))
  const fallback = pickedLecture
    ? pickedLecture.chapters[0]
    : (lectures.find((l) => l.canEdit && l.chapters.length) ?? lectures[0])?.chapters[0]
  const chapterId = Number(params.get('chapter')) || fallback?.id || 0
  const current = allChapters.find((c) => c.id === chapterId)
  const lecture = pickedLecture ?? current?.lecture

  const questions = useQuery({
    queryKey: ['manage-questions', chapterId],
    queryFn: () => manageApi.questions(chapterId),
    enabled: chapterId > 0,
  })
  const [filter, setFilter] = useState<Filter>('all')
  const [search, setSearch] = useState('')
  const [editing, setEditing] = useState<{ question?: ManagedQuestion } | null>(null)

  const list = questions.data?.questions ?? []
  const canEdit = questions.data?.canEdit ?? false
  const shown = list.filter(
    (q) =>
      (filter === 'all' || q.status === filter) &&
      (!search.trim() ||
        plain(`${q.content} ${q.options.map((o) => o.text).join(' ')}`).includes(
          plain(search.trim()),
        )),
  )
  const active = list.filter((q) => q.status === 'active').length
  const editableChapters = lectures.filter((l) => l.canEdit).flatMap((l) => l.chapters)
  const stats = [
    { label: 'CÂU HỎI CỦA CHƯƠNG', value: list.length, icon: 'exam' },
    { label: 'ĐANG DÙNG', value: active, icon: 'check' },
    { label: 'TẠM ẨN', value: list.length - active, icon: 'eye' },
    {
      label: 'TỔNG CÂU CỦA BẠN',
      value: editableChapters.reduce((n, c) => n + c.activeCount + c.hiddenCount, 0),
      icon: 'book',
    },
  ]

  function choose(next: { chapter?: number; lecture?: number }) {
    const value: Record<string, string> = {}
    if (next.chapter) value.chapter = String(next.chapter)
    else if (next.lecture) value.lecture = String(next.lecture)
    setParams(value, { replace: true })
  }

  function reload() {
    void client.invalidateQueries({ queryKey: ['manage-questions', chapterId] })
    void client.invalidateQueries({ queryKey: ['manage-lectures'] })
    void client.invalidateQueries({ queryKey: ['lectures'] })
  }

  async function toggle(q: ManagedQuestion) {
    const input: QuestionInput = {
      content: q.content,
      options: Object.fromEntries(
        q.options.map((o) => [o.key, o.text]),
      ) as QuestionInput['options'],
      correctOption: q.correctOption as QuestionInput['correctOption'],
      source: q.source ?? '',
      status: q.status === 'active' ? 'hidden' : 'active',
      slideCheckpoint: q.slideCheckpoint,
    }
    try {
      await manageApi.updateQuestion(q.id, input)
      reload()
    } catch (e) {
      void message.error(apiError(e))
    }
  }

  function remove(q: ManagedQuestion) {
    modal.confirm({
      centered: true,
      className: 'qx-confirm-modal',
      width: 460,
      title: `Xoá câu hỏi #${q.id}?`,
      content:
        'Log ôn tập đã dùng câu này cũng mất câu đó. Muốn giữ log thì chọn "Ẩn" thay vì xoá.',
      okText: 'Xoá câu hỏi',
      cancelText: 'Giữ lại',
      okButtonProps: { danger: true },
      onOk: async () => {
        try {
          await manageApi.deleteQuestion(q.id)
          reload()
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
            <h1>Ngân hàng câu hỏi trắc nghiệm</h1>
          </div>
          <div className="qc-head-actions">
            {current && (
              <Link className="rm-btn soft" to={`/workspace/quiz/${current.id}`}>
                Làm thử như sinh viên
              </Link>
            )}
            <button
              type="button"
              className="rm-btn primary"
              disabled={!current || !canEdit}
              title={current && !canEdit ? 'Chỉ chủ bài giảng mới thêm được câu hỏi' : undefined}
              onClick={() => setEditing({})}
            >
              <Icon name="plus" />
              Thêm câu hỏi
            </button>
          </div>
        </div>
      </div>

      <div className="qx-stats">
        {stats.map((s) => (
          <div className="qx-stat" key={s.label}>
            <div>
              <span>{s.label}</span>
              <strong>{questions.isLoading || overview.isLoading ? '—' : s.value}</strong>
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
            {current ? current.title : 'Chọn chương'}
            <small>{shown.length}</small>
          </h2>
          {current && (
            <p>
              {current.lecture.title}
              {!canEdit && ' · Chỉ xem (bài giảng của giáo viên khác)'}
            </p>
          )}
        </div>
        <div className="rm-tabs qx-room-types" aria-label="Bộ lọc">
          {(
            [
              ['all', 'Tất cả', list.length],
              ['active', 'Đang dùng', active],
              ['hidden', 'Tạm ẩn', list.length - active],
            ] as const
          ).map(([key, label, count]) => (
            <button
              key={key}
              type="button"
              aria-pressed={filter === key}
              className={`rm-tab ${filter === key ? 'active' : ''}`}
              onClick={() => setFilter(key)}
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
            aria-label="Tìm câu hỏi"
            value={search}
            placeholder="Tìm trong nội dung câu hỏi, đáp án…"
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <DropdownSelect
          aria-label="Bài giảng"
          value={lecture ? String(lecture.id) : ''}
          onChange={(value) => choose({ lecture: Number(value) })}
        >
          {lectures.map((l) => (
            <option key={l.id} value={String(l.id)}>
              {l.mine ? `${l.title} (của bạn)` : l.title}
            </option>
          ))}
        </DropdownSelect>
        <DropdownSelect
          aria-label="Chương"
          value={current ? String(current.id) : ''}
          onChange={(value) => choose({ chapter: Number(value) })}
        >
          {(lecture?.chapters ?? []).map((c) => (
            <option key={c.id} value={String(c.id)}>
              {`Chương ${c.order}: ${c.title}`}
            </option>
          ))}
        </DropdownSelect>
      </div>

      {(overview.error || questions.error) && (
        <div className="qx-alert error">{apiError(overview.error ?? questions.error)}</div>
      )}
      {overview.data && lectures.length === 0 && (
        <div className="qx-panel qx-empty">
          Chưa có bài giảng nào. Vào <Link to="/workspace/lectures">Quản lý bài giảng</Link> để tạo
          bài giảng và chương trước.
        </div>
      )}
      {lecture && lecture.chapters.length === 0 && (
        <div className="qx-panel qx-empty">
          Bài giảng này chưa có chương. Vào <Link to="/workspace/lectures">Quản lý bài giảng</Link>{' '}
          để thêm chương.
        </div>
      )}
      {questions.isLoading && <div className="qx-panel qx-empty">Đang tải câu hỏi…</div>}
      {questions.data && shown.length === 0 && (
        <div className="qx-panel qx-empty">
          {list.length === 0
            ? canEdit
              ? 'Chương này chưa có câu hỏi. Bấm "Thêm câu hỏi" để soạn câu đầu tiên.'
              : 'Chương này chưa có câu hỏi.'
            : 'Không có câu hỏi nào khớp bộ lọc.'}
        </div>
      )}

      <ol className="mg-questions">
        {shown.map((q, i) => (
          <li key={q.id} className={`mg-question ${q.status}`}>
            <div className="mg-question-head">
              <span className="mg-order">{String(i + 1).padStart(2, '0')}</span>
              <p>{q.content}</p>
              <span className={`mg-badge ${q.status === 'active' ? 'ok' : ''}`}>
                {q.status === 'active' ? 'Đang dùng' : 'Tạm ẩn'}
              </span>
            </div>
            <ul className="mg-answers">
              {q.options.map((o) => (
                <li key={o.key} className={o.key === q.correctOption ? 'correct' : ''}>
                  <b>{o.key}</b>
                  <span>{o.text}</span>
                  {o.key === q.correctOption && <Icon name="check" size={15} />}
                </li>
              ))}
            </ul>
            <div className="mg-question-foot">
              <small>
                #{q.id}
                {q.source && ` · Nguồn: ${q.source}`}
                {q.slideCheckpoint &&
                  ` · Củng cố slide: ${
                    current?.slides.find((s) => s.id === q.slideCheckpoint)?.title ??
                    `#${q.slideCheckpoint}`
                  }`}
              </small>
              {canEdit && (
                <div className="mg-actions">
                  <button type="button" className="rm-btn soft sm" onClick={() => void toggle(q)}>
                    {q.status === 'active' ? 'Ẩn' : 'Dùng lại'}
                  </button>
                  <button
                    type="button"
                    className="mg-icon-btn"
                    title="Sửa câu hỏi"
                    onClick={() => setEditing({ question: q })}
                  >
                    <Icon name="edit" size={16} />
                  </button>
                  <button
                    type="button"
                    className="mg-icon-btn danger"
                    title="Xoá câu hỏi"
                    onClick={() => remove(q)}
                  >
                    <Icon name="trash" size={16} />
                  </button>
                </div>
              )}
            </div>
          </li>
        ))}
      </ol>

      {editing && current && (
        <QuestionForm
          chapter={current}
          initial={editing.question}
          onClose={() => setEditing(null)}
          onSaved={reload}
        />
      )}
    </div>
  )
}