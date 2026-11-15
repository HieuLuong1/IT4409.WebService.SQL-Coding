import { useCallback, useEffect, useState } from 'react'
import { App as AntApp, Modal } from 'antd'
import { Link, useSearchParams } from 'react-router'
import { Icon } from '@/components/queryx/Icon'
import { DatabaseInspector } from '@/features/databases/DatabaseInspector'
import { ExpectedResult } from '@/features/databases/ExpectedResult'
import { apiError, workspaceApi } from '@/features/rooms/model'
import type { BankQuestion, PracticeDatabase, Question } from '@/features/rooms/model'
import { useWorkspace } from '@/hooks/useWorkspace'
import { DatabaseEditor, QuestionEditor } from './ResourceEditors'
import '@/features/review/review.css'
import './catalog.css'

const plain = (value: string) =>
  value
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/đ/g, 'd')
    .toLowerCase()

/** Global catalog with questions linked directly to their database. */
export function RoomContentWorkspace() {
  const { refresh } = useWorkspace()
  const { modal } = AntApp.useApp()
  const [params, setParams] = useSearchParams()
  const view = params.get('view') === 'questions' ? 'questions' : 'databases'
  const [databases, setDatabases] = useState<PracticeDatabase[]>([])
  const [questions, setQuestions] = useState<BankQuestion[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [search, setSearch] = useState('')
  const [databaseFilter, setDatabaseFilter] = useState('all')
  const [databaseEditor, setDatabaseEditor] = useState<PracticeDatabase | 'new' | null>(null)
  const [questionEditor, setQuestionEditor] = useState<Question | null>(null)
  const [inspecting, setInspecting] = useState<PracticeDatabase | null>(null)
  const [answer, setAnswer] = useState<BankQuestion | null>(null)
  const load = useCallback(async () => {
    try {
      const [dbs, qs] = await Promise.all([workspaceApi.databases(), workspaceApi.questions()])
      setDatabases(dbs)
      setQuestions(qs)
      setError('')
    } catch (e) {
      setError(apiError(e))
    } finally {
      setLoading(false)
    }
  }, [])
  useEffect(() => {
    let active = true
    Promise.all([workspaceApi.databases(), workspaceApi.questions()])
      .then(([dbs, qs]) => {
        if (active) {
          setDatabases(dbs)
          setQuestions(qs)
          setError('')
        }
      })
      .catch((e) => {
        if (active) setError(apiError(e))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [])
  const reload = () => {
    void load()
    void refresh().catch(() => {})
  }
  const query = plain(search.trim())
  const matchingDatabases = databases.filter((d) =>
    plain(`${d.databaseName} ${d.note}`).includes(query),
  )
  const matchingQuestions = questions.filter(
    (q) =>
      plain(q.content).includes(query) &&
      (databaseFilter === 'all' ||
        (databaseFilter === 'none' ? !q.databaseId : q.databaseId === databaseFilter)),
  )
  function changeView(value: string) {
    setParams({ view: value })
    setSearch('')
    setDatabaseFilter('all')
  }
  function remove(q: BankQuestion) {
    modal.confirm({
      centered: true,
      className: 'qx-confirm-modal',
      width: 440,
      title: 'Xóa câu hỏi khỏi ngân hàng?',
      content: 'Câu hỏi đang được sử dụng hoặc đã có bài nộp sẽ được giữ lại.',
      okText: 'Xóa câu hỏi',
      cancelText: 'Giữ lại',
      okButtonProps: { danger: true },
      onOk: async () => {
        try {
          await workspaceApi.deleteQuestion(q.id)
          reload()
        } catch (e) {
          setError(apiError(e))
          throw e
        }
      },
    })
  }
  return (
    <div className="qz-page catalog-page">
      <section className="qc-head catalog-header">
        <div className="qc-head-top">
          <div className="qc-title">
            <h1>DB & Ngân hàng câu hỏi</h1>
          </div>
          <div className="qc-head-actions">
            <button className="rm-btn soft" onClick={() => void load()}>
              <Icon name="refresh" size={15} />
              Làm mới
            </button>
            {view === 'databases' && (
              <button className="rm-btn primary" onClick={() => setDatabaseEditor('new')}>
                <Icon name="plus" size={15} />
                Tạo database
              </button>
            )}
          </div>
        </div>
        <div className="catalog-counts">
          <span>
            <Icon name="database" size={14} />
            {databases.length} database
          </span>
          <span>
            <Icon name="book" size={14} />
            {questions.length} câu hỏi
          </span>
        </div>
      </section>
      <section className="qz-filter">
        <div className="qz-row catalog-tabs" aria-label="Loại tài nguyên">
          <button
            className={`qz-chip ${view === 'databases' ? 'on' : ''}`}
            aria-pressed={view === 'databases'}
            onClick={() => changeView('databases')}
          >
            <Icon name="database" size={15} />
            Database
          </button>
          <button
            className={`qz-chip ${view === 'questions' ? 'on' : ''}`}
            aria-pressed={view === 'questions'}
            onClick={() => changeView('questions')}
          >
            <Icon name="book" size={15} />
            Ngân hàng câu hỏi
          </button>
        </div>
        <label className="rm-search qz-search">
          <Icon name="search" size={15} />
          <input
            aria-label="Tìm tài nguyên"
            placeholder={view === 'databases' ? 'Tìm database…' : 'Tìm nội dung câu hỏi…'}
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </label>
        {view === 'questions' && (
          <label className="catalog-database-filter">
            <span>
              <Icon name="database" size={16} />
              Lọc theo database
            </span>
            <select value={databaseFilter} onChange={(e) => setDatabaseFilter(e.target.value)}>
              <option value="all">Tất cả database ({questions.length})</option>
              {databases.map((database) => (
                <option key={database.id} value={database.id}>
                  {database.databaseName} (
                  {questions.filter((q) => q.databaseId === database.id).length})
                </option>
              ))}
              <option value="none">
                Chưa xác định database ({questions.filter((q) => !q.databaseId).length})
              </option>
            </select>
          </label>
        )}
      </section>
      {error && (
        <div className="qx-alert error" role="alert">
          {error}
        </div>
      )}
      {loading ? (
        <div className="qx-panel qx-empty" role="status">
          Đang tải tài nguyên…
        </div>
      ) : view === 'databases' ? (
        <div className="catalog-grid" aria-label="Danh sách database">
          {matchingDatabases.map((database) => (
            <article className="qz-chapter catalog-card" key={database.id}>
              <header>
                <span className="catalog-resource-icon">
                  <Icon name="database" size={21} />
                </span>
                <div>
                  <span className="qz-mono">PostgreSQL</span>
                  <h2>{database.databaseName}</h2>
                </div>
              </header>
              {database.note && <p className="catalog-description">{database.note}</p>}
              <div className="catalog-usage">
                {database.usedBy?.length ? (
                  database.usedBy.map((r) => (
                    <Link key={r.id} to={`/workspace/rooms/${r.id}`} className="qz-pill">
                      {r.name}
                    </Link>
                  ))
                ) : (
                  <span className="qz-pill">Chưa có phòng sử dụng</span>
                )}
              </div>
              <footer>
                <button className="rm-btn primary sm" onClick={() => setInspecting(database)}>
                  Xem & chạy SQL
                  <Icon name="arrow" size={14} />
                </button>
                <button className="rm-btn soft sm" onClick={() => setDatabaseEditor(database)}>
                  Chỉnh sửa
                </button>
              </footer>
            </article>
          ))}
          {!matchingDatabases.length && (
            <Empty text={search ? 'Không tìm thấy database' : 'Chưa có database mẫu'} />
          )}
        </div>
      ) : (
        <div className="catalog-question-list" aria-label="Ngân hàng câu hỏi SQL">
          {matchingQuestions.map((q) => (
            <article className="qz-chapter catalog-question" key={q.id}>
              <div className="qz-tags">
                <span className="qz-mono">CÂU #{q.id}</span>
                <span className="qz-pill">{q.points} điểm</span>
                <span className="qz-pill">
                  {q.databaseName ||
                    databases.find((d) => d.id === q.databaseId)?.databaseName ||
                    'Chưa gắn database'}
                </span>
              </div>
              <h2>{q.content}</h2>
              <footer>
                <button className="rm-btn primary sm" onClick={() => setQuestionEditor(q)}>
                  Chỉnh sửa & chạy đáp án
                </button>
                <button className="rm-btn soft sm" onClick={() => setAnswer(q)}>
                  Xem đáp án
                </button>
                <button
                  className="rm-btn soft sm catalog-danger"
                  disabled={!!q.roomId}
                  onClick={() => remove(q)}
                >
                  Xóa
                </button>
              </footer>
            </article>
          ))}
          {!matchingQuestions.length && (
            <Empty text={search ? 'Không tìm thấy câu hỏi' : 'Chưa có câu hỏi phù hợp'} />
          )}
        </div>
      )}
      {databaseEditor && (
        <DatabaseEditor
          initial={databaseEditor === 'new' ? undefined : databaseEditor}
          onClose={() => setDatabaseEditor(null)}
          onSaved={reload}
        />
      )}
      {questionEditor && (
        <QuestionEditor
          initial={questionEditor}
          databases={databases}
          onClose={() => setQuestionEditor(null)}
          onSaved={reload}
        />
      )}
      {inspecting && (
        <Modal
          open
          centered
          className="qx-editor-modal resource-modal"
          width="min(1000px, calc(100vw - 32px))"
          footer={null}
          onCancel={() => setInspecting(null)}
          title={
            <div className="qx-modal-title">
              <h2>{inspecting.databaseName}</h2>
            </div>
          }
        >
          <div className="qx-modal-body">
            <DatabaseInspector key={inspecting.id} database={inspecting} editable />
          </div>
          <div className="qx-modal-footer">
            <div>
              <button className="qx-btn" onClick={() => setInspecting(null)}>
                Đóng
              </button>
            </div>
          </div>
        </Modal>
      )}
      {answer && (
        <Modal
          open
          centered
          className="qx-editor-modal resource-modal"
          width="min(900px, calc(100vw - 32px))"
          footer={null}
          onCancel={() => setAnswer(null)}
          title={
            <div className="qx-modal-title">
              <h2>Đáp án câu #{answer.id}</h2>
            </div>
          }
        >
          <div className="qx-modal-body">
            <pre className="qx-sql-block dark">{answer.referenceSql}</pre>
            <ExpectedResult value={answer.expectedResult} />
          </div>
          <div className="qx-modal-footer">
            <div>
              <button className="qx-btn" onClick={() => setAnswer(null)}>
                Đóng
              </button>
            </div>
          </div>
        </Modal>
      )}
    </div>
  )
}
function Empty({ text }: { text: string }) {
  return (
    <div className="qz-chapter catalog-empty">
      <Icon name="search" size={24} />
      <h2>{text}</h2>
    </div>
  )
}
