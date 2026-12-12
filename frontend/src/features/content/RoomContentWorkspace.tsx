import '@/styles/workspace-catalog.css'
import { DropdownSelect } from '@/components/queryx/DropdownSelect'
import { useCallback, useEffect, useState } from 'react'
import { App as AntApp, Modal } from 'antd'
import { useSearchParams } from 'react-router'
import { Icon } from '@/components/queryx/Icon'
import { DatabaseCreator } from '@/features/databases/DatabaseCreator'
import { DatabaseInspector } from '@/features/databases/DatabaseInspector'
import { ExpectedResult } from '@/features/databases/ExpectedResult'
import { prerequisiteClosure } from '@/features/workspace/prerequisites'
import { apiError } from '@/api/errors'
import { blankQuestion } from '@/features/workspace/helpers'
import { workspaceApi } from '@/features/workspace/api'
import type { BankQuestion, PracticeDatabase, Question } from '@/features/workspace/types'
import { useWorkspace } from '@/features/workspace/useWorkspace'
import { DatabaseEditor } from './DatabaseEditor'
import { QuestionEditor } from './QuestionEditor'
import { QuestionList } from './QuestionList'
import '@/features/review/review.css'
import '@/styles/catalog.css'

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
  const editableDatabases = databases.filter((d) => d.canEdit === true)
  const canCreateQuestion =
    editableDatabases.length > 0 &&
    (databaseFilter === 'all' ||
      databaseFilter === 'none' ||
      editableDatabases.some((d) => d.id === databaseFilter))
  const query = plain(search.trim())
  const matchingDatabases = databases
    .filter((d) =>
      plain(`${d.databaseName} ${d.note} ${d.creatorName ?? ''} ${d.creatorUsername ?? ''}`).includes(
        query,
      ),
    )
    .sort((a, b) => Number(b.id) - Number(a.id))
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
    if (question.canEdit !== true) return
    setDatabaseLocked(true)
    setQuestionEditor(question)
  }
  function createQuestion(database?: PracticeDatabase) {
    const selected = database || editableDatabases.find((d) => d.id === databaseFilter)
    if (!editableDatabases.length || (selected && selected.canEdit !== true)) return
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
    if (question.canEdit !== true) return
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
        .filter((q) => q.databaseId === inspecting.id && q.unlock)
        .sort((a, b) => a.order - b.order || Number(a.id) - Number(b.id))
    : []
  function changeAvailability(q: BankQuestion) {
    if (q.canEdit !== true) return
    const affected = questions.filter(
      (candidate) =>
        candidate.id !== q.id &&
        candidate.databaseId === q.databaseId &&
        prerequisiteClosure(questions, [candidate.id]).includes(q.id),
    )
    modal.confirm({
      centered: true,
      className: 'qx-confirm-modal',
      width: 440,
      title: q.unlock ? 'Khóa câu hỏi?' : 'Mở khóa câu hỏi?',
      content: q.unlock
        ? `Câu hỏi không đưa vào đề mới. ${affected.length ? `Có ${affected.length} câu phụ thuộc sẽ không thể chọn nếu thiếu câu này. ` : ''}Đề và bài làm đã lưu giữ nguyên.`
        : 'Câu hỏi sẽ được dùng cho đề mới. Đề và bài làm đã lưu giữ nguyên.',
      okText: q.unlock ? 'Khóa câu hỏi' : 'Mở khóa câu hỏi',
      cancelText: 'Hủy',
      okButtonProps: { danger: q.unlock },
      onOk: async () => {
        try {
          await workspaceApi.setQuestionAvailability(q.id, !q.unlock, q.revision)
          reload()
        } catch (e) {
          void message.error(apiError(e))
          throw e
        }
      },
    })
  }
  return (
    <div className="qz-page catalog-page workspace-catalog">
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
            {view === 'questions' && canCreateQuestion && (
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
      </section>
      <div className="qx-stats workspace-resource-stats">
        {[
          { label: 'DATABASE', value: databases.length, icon: 'database' },
          { label: 'NGÂN HÀNG CÂU HỎI', value: questions.length, icon: 'book' },
        ].map((item) => (
          <div className="qx-stat" key={item.label}>
            <div>
              <span>{item.label}</span>
              <strong>{loading ? '—' : item.value}</strong>
            </div>
            <span className="qx-stat-icon">
              <Icon name={item.icon} size={23} />
            </span>
          </div>
        ))}
      </div>
      <section className="qz-filter workspace-resource-filter">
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
        <div className="rm-list workspace-database-list" aria-label="Danh sách database">
          {matchingDatabases.map((database) => (
            <article className="rm-chapter workspace-database-row" key={database.id}>
              <div className="rm-chapter-head">
                <div className="rm-chapter-main">
                  <span className="rm-num">
                    <Icon name="database" size={21} />
                  </span>
                  <div className="rm-chapter-text">
                    <div className="rm-tags">
                      <span className="rm-badge soft">Database</span>
                    </div>
                    <h2 className="workspace-database-title">{database.databaseName}</h2>
                  </div>
                </div>
                <div className="rm-actions">
                  <button className="rm-btn soft sm" onClick={() => inspect(database, 'questions')}>
                    Câu hỏi ({questions.filter((q) => q.databaseId === database.id).length})
                  </button>
                  <button className="rm-btn primary sm" onClick={() => inspect(database, 'tables')}>
                    {database.canEdit ? 'Xem & chạy SQL' : 'Xem database'}
                    <Icon name="arrow" size={16} />
                  </button>
                  {database.canEdit === true && (
                    <button
                      className="qx-icon-btn"
                      aria-label={`Chỉnh sửa database ${database.databaseName}`}
                      title="Chỉnh sửa thông tin"
                      onClick={() => setDatabaseEditor(database)}
                    >
                      <Icon name="edit" size={16} />
                    </button>
                  )}
                </div>
              </div>
              <div className="rm-meta workspace-database-meta">
                {database.note && (
                  <span className="workspace-database-description">{database.note}</span>
                )}
                <DatabaseCreator database={database} />
              </div>
            </article>
          ))}
          {!matchingDatabases.length && (
            <Empty text={search ? 'Không tìm thấy database' : 'Chưa có database mẫu'} />
          )}
        </div>
      ) : (
        <QuestionList
          questions={matchingQuestions}
          allQuestions={questions}
          databases={databases}
          emptyText={search ? 'Không tìm thấy câu hỏi' : 'Chưa có câu hỏi phù hợp'}
          onEdit={editQuestion}
          onAnswer={setAnswer}
          onToggleLock={changeAvailability}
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
          databases={editableDatabases}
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
          className="qx-editor-modal resource-modal db-inspector-modal workspace-catalog-modal"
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
              readOnly={inspecting.canEdit !== true}
              initialTab={inspectorTab}
              questionCount={databaseQuestions.length}
              questionsPanel={
                <div className="database-questions">
                  <div className="qx-section-line">
                    <h3>
                      Câu hỏi của database <small>{databaseQuestions.length}</small>
                    </h3>
                    {inspecting.canEdit === true && (
                      <button className="qx-btn primary" onClick={() => createQuestion(inspecting)}>
                        <Icon name="plus" size={15} />
                        Thêm câu hỏi
                      </button>
                    )}
                  </div>
                  <QuestionList
                    questions={databaseQuestions}
                    allQuestions={questions}
                    databases={databases}
                    scoped
                    emptyText={
                      inspecting.canEdit
                        ? 'DB này chưa có câu hỏi. Bấm Thêm câu hỏi để bắt đầu.'
                        : 'DB này chưa có câu hỏi.'
                    }
                    onEdit={editQuestion}
                    onAnswer={setAnswer}
                    onToggleLock={changeAvailability}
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
          className="qx-editor-modal resource-modal workspace-catalog-modal"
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
