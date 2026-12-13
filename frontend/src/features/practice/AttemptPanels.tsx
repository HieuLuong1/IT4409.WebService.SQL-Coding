import type { ReactNode } from 'react'
import { DropdownSelect } from '@/components/queryx/DropdownSelect'
import { Icon } from '@/components/queryx/Icon'
import { modeLabels } from '@/features/workspace/design'
import { statusLabels } from '@/features/workspace/helpers'
import { PrerequisiteBadges } from '@/features/rooms/PrerequisiteBadges'
import { questionPrompt } from '@/features/workspace/prerequisites'
import type { Attempt, Question, Room, SubmissionReceipt } from '@/features/workspace/types'
import { AttemptDatabase } from './AttemptDatabase'
import { formatRemaining } from './attemptScore'

/** Ô tiến độ ở đầu trang: thời gian còn lại / số câu đã mở / trạng thái, kèm điểm khi xong. */
export function AttemptProgress({
  finished,
  expiredState,
  remaining,
  unlocked,
  questionCount,
  finalScore,
}: {
  finished: boolean
  expiredState: boolean
  remaining: number | null
  unlocked: number
  questionCount: number
  /** Chuỗi điểm cuối cùng; undefined thì không hiển thị ô điểm. */
  finalScore?: string
}) {
  return (
    <div className="qx-student-metrics">
      <div className="qx-progress-box">
        <span>
          {finished ? 'TRẠNG THÁI' : remaining === null ? 'CÂU HỎI ĐÃ MỞ' : 'THỜI GIAN CÒN LẠI'}
        </span>
        <strong>
          {finished
            ? expiredState
              ? 'Hết giờ'
              : 'Đã kết thúc'
            : remaining === null
              ? `${unlocked} / ${questionCount}`
              : formatRemaining(remaining)}
        </strong>
      </div>
      {finalScore !== undefined && (
        <div className="qx-progress-box">
          <span>ĐIỂM</span>
          <strong>{finalScore}</strong>
        </div>
      )}
    </div>
  )
}

export function SubmissionNotice({ feedback }: { feedback: SubmissionReceipt }) {
  return (
    <div className={`qx-alert ${feedback.correct ? 'success' : 'info'}`} role="status">
      {feedback.score != null && (
        <>
          <strong>
            {feedback.score}/{feedback.maxScore} điểm
          </strong>
          {' · '}
        </>
      )}
      {feedback.message}
    </div>
  )
}

export function StatusAlerts({ error, success }: { error: string; success: string }) {
  return (
    <>
      {error && (
        <div className="qx-alert error" role="alert">
          {error}
        </div>
      )}
      {success && (
        <div className="qx-alert success" role="status">
          {success}
        </div>
      )}
    </>
  )
}

/** Tên phòng, chế độ (luyện tập / thi) và chủ đề. */
export function RoomIntro({
  room,
  ownAccount,
  mode,
  topic,
  progress,
}: {
  room: Room
  ownAccount: boolean
  mode: 'practice' | 'exam'
  topic?: string
  progress: ReactNode
}) {
  return (
    <>
      <div className="qx-student-header workspace-heading">
        <div className="qx-student-room">
          <span className="qx-square red">
            <Icon name="database" size={23} />
          </span>
          <div>
            {!ownAccount && <span className="qx-eyebrow">{room.code}</span>}
            <h1>{room.name}</h1>
            {!ownAccount && (
              <span className="qx-muted">
                {room.visibility === 'private' ? 'Phòng riêng tư' : 'Phòng công khai'} ·{' '}
                {statusLabels[room.status] || room.status}
              </span>
            )}
          </div>
        </div>
        {progress}
      </div>
      <div className="qx-draft-notice">
        <Icon name={mode === 'exam' ? 'exam' : 'room'} size={18} />
        <div>
          <strong>{modeLabels[mode]}</strong>
          {topic && <p>Chủ đề: {topic}</p>}
          {mode === 'exam' ? (
            <p>Thời lượng: {room.duration ? `${room.duration} phút` : 'chưa đặt'}</p>
          ) : (
            <p>
              Luyện tập theo thứ tự câu hỏi. Việc mở khóa hiện theo cài đặt của giảng viên; chưa tự
              mở khóa theo điểm từng sinh viên.
            </p>
          )}
        </div>
      </div>
    </>
  )
}

export function QuestionPicker({
  question,
  questions,
  onSelect,
}: {
  question: Question
  questions: Question[]
  onSelect: (id: string) => void
}) {
  return (
    <aside>
      <section className="qx-panel qx-student-problem">
        <div className="qx-section-line">
          <span className="qx-eyebrow">CÂU {question.order}</span>
          <span className="qx-difficulty">{question.points} điểm</span>
        </div>
        <PrerequisiteBadges questions={questions} question={question} />
        <p>{questionPrompt(question)}</p>
        <label className="qx-field-label">
          Chọn câu hỏi
          <DropdownSelect aria-label="Chọn câu hỏi" value={question.id} onChange={onSelect}>
            {questions.map((q) => (
              <option key={q.id} value={q.id}>
                Câu {q.order} ({q.points} điểm)
              </option>
            ))}
          </DropdownSelect>
        </label>
        {!question.unlock && (
          <div className="qx-alert info">Giảng viên chưa mở khóa câu hỏi này.</div>
        )}
      </section>
    </aside>
  )
}

/** DB mẫu của phòng; khi đang làm bài thì cho xem cấu trúc và dữ liệu của sandbox. */
export function SampleDatabasePanel({
  room,
  attempt,
  canWork,
}: {
  room: Room
  attempt: Attempt | null
  canWork: boolean
}) {
  return (
    <section className="qx-panel qx-schema-panel">
      <h3>Database mẫu</h3>
      {room.databases.map((d) => (
        <div key={d.id}>
          <code>{d.databaseName}</code>
          <p className="qx-muted">{d.note}</p>
        </div>
      ))}
      {room.status === 'paused' && (
        <div className="qx-alert info" role="status">
          Phòng đang tạm dừng. Giảng viên cần mở lại phòng để bạn tiếp tục làm bài và xem dữ liệu
          mẫu.
        </div>
      )}
      {attempt && canWork && <AttemptDatabase key={attempt.id} attempt={attempt} />}
      {!attempt && room.status === 'open' && (
        <p className="qx-muted">Bắt đầu lượt làm để xem cấu trúc bảng và dữ liệu mẫu.</p>
      )}
    </section>
  )
}

/** Khung soạn SQL có số dòng. */
export function AnswerEditor({
  order,
  query,
  disabled,
  attemptId,
  onChange,
}: {
  order: number
  query: string
  disabled: boolean
  attemptId?: string
  onChange: (value: string) => void
}) {
  return (
    <section className="qx-panel qx-student-editor">
      <div className="qx-editor-toolbar">
        <span>
          <Icon name="code" size={15} />
          bai_lam_{order}.sql
        </span>
        <span>PostgreSQL</span>
      </div>
      <div className="qx-editor-with-lines">
        <div aria-hidden="true">
          {(query || '\n\n\n\n\n\n\n').split('\n').map((_, i) => (
            <span key={i}>{String(i + 1).padStart(2, '0')}</span>
          ))}
        </div>
        <textarea
          aria-label="SQL bài làm"
          spellCheck={false}
          placeholder="-- Viết câu SQL của bạn tại đây"
          disabled={disabled}
          value={query}
          onChange={(e) => onChange(e.target.value)}
        />
      </div>
      <div className="qx-student-editor-footer">
        <span>Thực thi trên database riêng của lượt làm; thay đổi được giữ lại</span>
        <span>{attemptId ? `Lượt #${attemptId}` : 'Hãy bắt đầu lượt làm bài'}</span>
      </div>
    </section>
  )
}
