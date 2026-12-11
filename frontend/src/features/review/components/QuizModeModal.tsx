import { Modal } from 'antd'
import { useNavigate } from 'react-router'
import { Icon } from '@/components/queryx/Icon'
import { useAiStatus } from '@/features/review/api'
import type { ChapterSummary } from '@/features/review/api'

/** Popup khi bấm "Bắt đầu làm": chọn đề từ ngân hàng câu hỏi hoặc đề do AI tạo từ slide. */
export function QuizModeModal({
  chapter,
  onClose,
}: {
  chapter: ChapterSummary | null
  onClose: () => void
}) {
  const navigate = useNavigate()
  const ai = useAiStatus()
  if (!chapter) return null

  const hasBank = chapter.questionCount > 0
  const hasSlide = chapter.firstSlideId != null
  const aiReady = ai.data?.enabled === true
  const remaining = ai.data?.remaining ?? null // null: không giới hạn (giảng viên, admin)
  const outOfTurns = remaining === 0
  const aiNote = ai.isLoading
    ? 'Đang kiểm tra dịch vụ AI…'
    : !aiReady
      ? 'Hệ thống chưa bật AI (chưa cấu hình GEMINI_API_KEY).'
      : !hasSlide
        ? 'Chương này chưa có slide để AI đọc.'
        : outOfTurns
          ? `Hôm nay bạn đã dùng hết ${ai.data?.limit} lượt tạo đề AI, quay lại vào ngày mai nhé.`
          : 'AI đọc nội dung slide của chương và soạn 5 câu mới, mất khoảng 10–60 giây.'

  const go = (mode: 'bank' | 'ai') => {
    onClose()
    navigate(`/workspace/quiz/${chapter.id}${mode === 'ai' ? '?mode=ai' : ''}`)
  }

  return (
    <Modal
      open
      onCancel={onClose}
      footer={null}
      centered
      width={560}
      title={
        <div className="qm-title">
          <span>Chọn loại đề</span>
          <small>{chapter.title}</small>
        </div>
      }
    >
      <div className="qm-options">
        <button type="button" className="qm-option" disabled={!hasBank} onClick={() => go('bank')}>
          <span className="qm-icon">
            <Icon name="exam" size={22} />
          </span>
          <span className="qm-body">
            <strong>Ngân hàng câu hỏi</strong>
            <span>
              {hasBank
                ? `5 câu rút ngẫu nhiên từ ${chapter.questionCount} câu giảng viên đã soạn.`
                : 'Giảng viên chưa thêm câu hỏi cho chương này.'}
            </span>
          </span>
          <Icon name="arrow" size={16} />
        </button>

        <button
          type="button"
          className="qm-option ai"
          disabled={!aiReady || !hasSlide || outOfTurns}
          onClick={() => go('ai')}
        >
          <span className="qm-icon">
            <Icon name="activity" size={22} />
          </span>
          <span className="qm-body">
            <strong>
              Đề do AI tạo <em>Beta</em>
              {aiReady && remaining !== null && (
                <b className={`qm-turns ${outOfTurns ? 'none' : ''}`}>
                  Còn {remaining}/{ai.data?.limit} lượt hôm nay
                </b>
              )}
            </strong>
            <span>{aiNote}</span>
          </span>
          <Icon name="arrow" size={16} />
        </button>
      </div>
      <p className="qm-foot">Cả hai loại đều chỉ để ôn tập: có đáp án ngay, không tính điểm.</p>
    </Modal>
  )
}
