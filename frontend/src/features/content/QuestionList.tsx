import type { BankQuestion, PracticeDatabase } from '@/features/rooms/model'

/** The same question actions are available in the bank and inside a database. */
export function QuestionList({
  questions,
  databases,
  scoped = false,
  emptyText = 'Chưa có câu hỏi phù hợp',
  onEdit,
  onAnswer,
  onDelete,
  onCopy,
}: {
  questions: BankQuestion[]
  databases: PracticeDatabase[]
  scoped?: boolean
  emptyText?: string
  onEdit: (question: BankQuestion) => void
  onAnswer: (question: BankQuestion) => void
  onDelete: (question: BankQuestion) => void
  onCopy?: (question: BankQuestion) => void
}) {
  return (
    <div className="catalog-question-list" aria-label="Ngân hàng câu hỏi SQL">
      {questions.map((q) => (
        <article className="qz-chapter catalog-question" key={q.id}>
          <div className="qz-tags">
            <span className="qz-mono">CÂU {q.order}</span>
            <span className="qz-pill">{q.points} điểm</span>
            <span className="qz-pill">{q.unlock ? 'Đã mở' : 'Đang khóa'}</span>
            {!scoped && (
              <span className="qz-pill">
                {q.databaseName ||
                  databases.find((d) => d.id === q.databaseId)?.databaseName ||
                  'Chưa gắn database'}
              </span>
            )}
          </div>
          <h2>{q.content}</h2>
          <footer>
            <button className="qx-btn primary" onClick={() => onEdit(q)}>
              Chỉnh sửa & chạy đáp án
            </button>
            <button className="qx-btn" onClick={() => onAnswer(q)}>
              Xem đáp án
            </button>
            {onCopy && (
              <button className="qx-btn" onClick={() => onCopy(q)}>
                Tạo bản sao
              </button>
            )}
            <button className="qx-btn catalog-danger" onClick={() => onDelete(q)}>
              Xóa
            </button>
          </footer>
        </article>
      ))}
      {!questions.length && (
        <div className="catalog-empty">
          <h2>{emptyText}</h2>
        </div>
      )}
    </div>
  )
}
