import { DropdownSelect } from '@/components/queryx/DropdownSelect'
import { useCallback, useEffect, useState } from 'react'
import { App as AntApp, Modal } from 'antd'
import { useSearchParams } from 'react-router'
import { Icon } from '@/components/queryx/Icon'
import { DatabaseInspector } from '@/features/databases/DatabaseInspector'
import { ExpectedResult } from '@/features/databases/ExpectedResult'
import { apiError, blankQuestion, workspaceApi } from '@/features/rooms/model'
import type { BankQuestion, PracticeDatabase, Question } from '@/features/rooms/model'
import { useWorkspace } from '@/hooks/useWorkspace'
import { DatabaseEditor, QuestionEditor } from './ResourceEditors'
import { QuestionList } from './QuestionList'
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
  const { modal, message } = AntApp.useApp()
  const [params, setParams] = useSearchParams()
  const view = params.get('view') === 'questions' ? 'questions' : 'databases'
  const [databases, setDatabases] = useState<PracticeDatabase[]>([])
  const [questions, setQuestions] = useState<BankQuestion[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [search, setSearch] = useState('')
  const databaseFilter = params.get('database') || 'all'
  const [databaseLocked, setDatabaseLocked] = useState(false)
  const [inspectorTab, setInspectorTab] = useState<'tables' | 'questions'>('tables')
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
  const matchingQuestions = questions
    .filter(
      (q) =>
        plain(q.content).includes(query) &&
        (databaseFilter === 'all' ||
          (databaseFilter === 'none' ? !q.databaseId : q.databaseId === databaseFilter)),
    )
    .sort(
      (a, b) =>
        (a.databaseName || '').localeCompare(b.databaseName || '') ||
        a.order - b.order ||
        Number(a.id) - Number(b.id),
    )
  function changeView(value: string) {
    setParams({ view: value })
    setSearch('')
  }
  function editQuestion(question: BankQuestion) {
    setDatabaseLocked(true)
    setQuestionEditor(question)
  }
  function createQuestion(database?: PracticeDatabase) {
    const selected = database || databases.find((d) => d.id === databaseFilter)
    const order =
      Math.max(0, ...questions.filter((q) => q.databaseId === selected?.id).map((q) => q.order)) + 1
    setDatabaseLocked(!!database)
    setQuestionEditor({
      ...blankQuestion(order),
      databaseId: selected?.id,
      databaseName: selected?.databaseName,
    })
  }
  function copyQuestion(question: BankQuestion) {
    const order =
      Math.max(
        0,
        ...questions.filter((q) => q.databaseId === question.databaseId).map((q) => q.order),
      ) + 1
    setDatabaseLocked(true)
    setQuestionEditor({ ...question, id: blankQuestion(order).id, order, expectedResult: null })
  }
  function inspect(database: PracticeDatabase, tab: 'tables' | 'questions') {
    setInspectorTab(tab)
    setInspecting(database)
  }
  const databaseQuestions = inspecting
    ? questions
        .filter((q) => q.databaseId === inspecting.id)
        .sort((a, b) => a.order - b.order || Number(a.id) - Number(b.id))
    : []
  function remove(q: BankQuestion) {
    modal.confirm({
      centered: true,
      className: 'qx-confirm-modal',
      width: 440,
      title: 'Xóa câu hỏi khỏi ngân hàng?',
      content:
        'Các phòng dùng DB này sẽ cập nhật danh sách câu hỏi. Câu hỏi đã có bài nộp sẽ được giữ lại.',
      okText: 'Xóa câu hỏi',
      cancelText: 'Giữ lại',
      okButtonProps: { danger: true },
      onOk: async () => {
        try {
          await workspaceApi.deleteQuestion(q.id)
          reload()
        } catch (e) {
          void message.error(apiError(e))
          throw e
        }
      },
    })
  }
  return (
    <div className="qz-page catalog-page">
      <section className="qc-head workspace-heading catalog-header">
        <div className="qc-head-top">
          <div className="qc-title">
            <h1>DB & Ngân hàng câu hỏi</h1>
          </div>
          <div className="qc-head-actions">
            <button className="rm-btn soft" onClick={() => void load()}>
              <Icon name="refresh" size={15} />
              Làm mới
            </button>
            {view === 'questions' && (
              <button
                className="rm-btn primary"
                disabled={!databases.length || loading}
                onClick={() => createQuestion()}
              >
                <Icon name="plus" size={15} />
                Thêm câu hỏi
              </button>
            )}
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
        <div className="rm-tabs catalog-tabs" aria-label="Loại tài nguyên">
          <button
            className={`rm-tab ${view === 'databases' ? 'active' : ''}`}
            aria-pressed={view === 'databases'}
            onClick={() => changeView('databases')}
          >
            <Icon name="database" size={15} />
            Database
          </button>
          <button
            className={`rm-tab ${view === 'questions' ? 'active' : ''}`}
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
            <DropdownSelect
              aria-label="Lọc theo database"
              value={databaseFilter}
              onChange={(value) => setParams({ view: 'questions', database: value })}
            >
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
            </DropdownSelect>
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
                  <h2>{database.databaseName}</h2>
                </div>
                <button
                  className="qx-icon-btn catalog-edit"
                  aria-label={`Chỉnh sửa database ${database.databaseName}`}
                  title="Chỉnh sửa thông tin"
                  onClick={() => setDatabaseEditor(database)}
                >
                  <Icon name="edit" size={16} />
                </button>
              </header>
              {database.note && (
                <p className="catalog-description" title={database.note}>
                  {database.note}
                </p>
              )}
              <footer>
                <button className="rm-btn primary sm" onClick={() => inspect(database, 'tables')}>
                  Xem & chạy SQL
                  <Icon name="arrow" size={14} />
                </button>
                <button className="rm-btn soft sm" onClick={() => inspect(database, 'questions')}>
                  Câu hỏi ({questions.filter((q) => q.databaseId === database.id).length})
                </button>
              </footer>
            </article>
          ))}
          {!matchingDatabases.length && (
            <Empty text={search ? 'Không tìm thấy database' : 'Chưa có database mẫu'} />
          )}
        </div>
      ) : (
        <QuestionList
          questions={matchingQuestions}
          databases={databases}
          emptyText={search ? 'Không tìm thấy câu hỏi' : 'Chưa có câu hỏi phù hợp'}
          onEdit={editQuestion}
          onAnswer={setAnswer}
          onDelete={remove}
          onCopy={copyQuestion}
        />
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
          databaseLocked={databaseLocked}
          questions={questions}
          onClose={() => setQuestionEditor(null)}
          onSaved={reload}
        />
      )}
      {inspecting && (
        <Modal
          open={!questionEditor && !answer}
          centered
          className="qx-editor-modal resource-modal db-inspector-modal"
          width="min(1180px, calc(100vw - 48px))"
          footer={null}
          onCancel={() => setInspecting(null)}
          title={
            <div className="qx-modal-title">
              <h2>{inspecting.databaseName}</h2>
            </div>
          }
        >
          <div className="qx-modal-body">
            <DatabaseInspector
              key={`${inspecting.id}:${inspectorTab}`}
              database={inspecting}
              editable
              initialTab={inspectorTab}
              questionCount={databaseQuestions.length}
              questionsPanel={
                <div className="database-questions">
                  <div className="qx-section-line">
                    <h3>
                      Câu hỏi của database <small>{databaseQuestions.length}</small>
                    </h3>
                    <button className="qx-btn primary" onClick={() => createQuestion(inspecting)}>
                      <Icon name="plus" size={15} />
                      Thêm câu hỏi
                    </button>
                  </div>
                  <QuestionList
                    questions={databaseQuestions}
                    databases={databases}
                    scoped
                    emptyText="DB này chưa có câu hỏi. Bấm Thêm câu hỏi để bắt đầu."
                    onEdit={editQuestion}
                    onAnswer={setAnswer}
                    onDelete={remove}
                    onCopy={copyQuestion}
                  />
                </div>
              }
            />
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
