import { Alert, Empty, Modal, Tag } from 'antd'
import type { Question, Submission } from '@/features/workspace/types'
import { dateLabel } from '@/features/workspace/helpers'
import { SqlResult } from '@/features/databases/SqlResult'
import { ExpectedResult } from '@/features/databases/ExpectedResult'
import { assessAnswer } from './grading'

export function AnswerDetail({
  question,
  answer,
  studentName,
  onClose,
  finalized = false,
}: {
  question: Question | null
  answer?: Submission
  studentName?: string
  onClose: () => void
  finalized?: boolean
}) {
  const assessment = question ? assessAnswer(question, answer, finalized) : null
  return (
    <Modal
      open={Boolean(question)}
      onCancel={onClose}
      footer={null}
      width={1080}
      title={`Chi tiết câu ${question?.order ?? ''}`}
      className="teacher-answer-modal"
      destroyOnHidden
    >
      {question && (
        <div className="teacher-answer-detail">
          <div className="teacher-answer-meta">
            <strong>{studentName || answer?.studentName}</strong>
            <Tag
              color={
                assessment?.correct === true
                  ? 'green'
                  : assessment?.correct === false
                    ? 'red'
                    : undefined
              }
            >
              {assessment?.label}
              {assessment?.score != null ? ` · ${assessment.score}/${question.points} điểm` : ''}
            </Tag>
            {answer && (
              <small className="teacher-muted">Nộp lúc {dateLabel(answer.createdAt)}</small>
            )}
          </div>
          <section>
            <h3>Nội dung câu hỏi</h3>
            <p className="teacher-question">{question.content}</p>
          </section>
          <div className="teacher-sql-columns">
            <section>
              <h3>Câu trả lời của sinh viên</h3>
              {answer ? (
                <pre className="qx-sql-block dark">{answer.query}</pre>
              ) : (
                <Empty description={finalized ? 'Không trả lời · 0 điểm' : 'Chưa nộp câu này'} />
              )}
            </section>
            <section>
              <h3>SQL đáp án</h3>
              <pre className="qx-sql-block dark">
                {question.referenceSql || '-- Chưa có SQL đáp án'}
              </pre>
            </section>
          </div>
          <div className="teacher-sql-columns">
            <section>
              <h3>Kết quả chạy của sinh viên</h3>
              {answer?.executionError ? (
                <Alert type="error" title="Lỗi thực thi SQL" description={answer.executionError} />
              ) : answer?.executionResult ? (
                <SqlResult result={answer.executionResult} />
              ) : (
                <Empty description={answer ? 'Chưa có kết quả chạy được lưu' : 'Chưa có bài nộp'} />
              )}
            </section>
            <section>
              <h3>Kết quả đáp án</h3>
              <ExpectedResult value={question.expectedResult} />
            </section>
          </div>
        </div>
      )}
    </Modal>
  )
}
