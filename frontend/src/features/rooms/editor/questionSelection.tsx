import type { App } from 'antd'
import { DependencyList } from './DependencyList'
import {
  missingPrerequisites,
  prerequisiteClosure,
  questionLabel,
} from '@/features/workspace/prerequisites'
import type { Question } from '@/features/workspace/types'

type ModalApi = ReturnType<typeof App.useApp>['modal']

const dependsOnAny = (questions: Question[], id: string, parents: string[]) =>
  prerequisiteClosure(questions, [id]).some((parent) => parents.includes(parent))

/**
 * Đổi bộ câu của đề thi sao cho đề luôn đủ câu tiên quyết. Tùy thay đổi, hỏi giảng viên:
 * - bỏ câu: các câu phụ thuộc vào câu bị bỏ cũng bị bỏ theo;
 * - thiếu tiên quyết: bổ sung (hoặc bỏ câu phụ thuộc nếu tiên quyết không còn mở);
 * - thêm câu có tiên quyết đã chọn đủ: xác nhận lại danh sách tiên quyết.
 * `choose` chỉ được gọi với một bộ câu hợp lệ.
 */
export function requestQuestionSelection({
  modal,
  questions,
  selectedIds,
  ids,
  acceptLatest = false,
  choose,
}: {
  modal: ModalApi
  questions: Question[]
  selectedIds: string[]
  ids: string[]
  acceptLatest?: boolean
  choose: (ids: string[], acceptLatest: boolean) => void
}) {
  const removed = selectedIds.filter((id) => !ids.includes(id))
  if (removed.length) {
    const affected = ids.filter((id) => dependsOnAny(questions, id, removed))
    const prerequisiteRemoved = questions.some(
      (q) => !removed.includes(q.id) && dependsOnAny(questions, q.id, removed),
    )
    const nextIds = ids.filter((id) => !affected.includes(id))
    modal.confirm({
      centered: true,
      width: 600,
      title: prerequisiteRemoved || affected.length ? 'Bỏ câu tiên quyết?' : 'Bỏ chọn câu hỏi?',
      content: (
        <div className="question-dependency-dialog">
          <p>Bạn đang bỏ chọn {removed.map((id) => questionLabel(questions, id)).join(', ')}.</p>
          {affected.length > 0 ? (
            <>
              <p>
                Các câu dưới đây phụ thuộc trực tiếp hoặc gián tiếp vào câu vừa bỏ và cũng sẽ bị bỏ
                khỏi đề:
              </p>
              <DependencyList questions={questions} ids={affected} />
            </>
          ) : (
            <p>Không có câu phụ thuộc nào còn được chọn trong đề.</p>
          )}
          <p>Lựa chọn mới sẽ áp dụng cho phòng khi bấm Lưu phòng.</p>
        </div>
      ),
      okText: affected.length ? 'Bỏ cả nhóm phụ thuộc' : 'Bỏ chọn',
      cancelText: 'Giữ nguyên',
      onOk: () => choose(nextIds, acceptLatest),
    })
    return
  }
  const absent = missingPrerequisites(questions, ids)
  if (absent.length) {
    const unavailable = absent.some((id) => !questions.some((q) => q.id === id && q.unlock))
    const content = (
      <div className="question-dependency-dialog">
        <p>Các câu đã chọn cần thêm:</p>
        <DependencyList
          questions={questions}
          ids={absent}
          fallback="Không có trong danh sách câu đang mở."
        />
        {unavailable && <p>Có câu tiên quyết đang khóa hoặc không còn trong danh sách.</p>}
      </div>
    )
    const dropDependent = () =>
      choose(
        ids.filter((id) => !dependsOnAny(questions, id, absent)),
        acceptLatest,
      )
    if (unavailable) {
      modal.warning({
        centered: true,
        width: 600,
        title: 'Chưa thể chọn câu hỏi',
        content,
        okText: 'Bỏ câu phụ thuộc',
        onOk: dropDependent,
      })
    } else {
      modal.confirm({
        centered: true,
        width: 600,
        title: 'Bổ sung câu tiên quyết?',
        content,
        okText: 'Bổ sung và chọn',
        cancelText: 'Bỏ câu phụ thuộc',
        onOk: () => choose([...new Set([...ids, ...absent])], acceptLatest),
        onCancel: dropDependent,
      })
    }
    return
  }
  const added = ids.filter((id) => !selectedIds.includes(id))
  const required = [
    ...new Set(
      added.flatMap((id) => prerequisiteClosure(questions, [id]).filter((parent) => parent !== id)),
    ),
  ]
  if (required.length) {
    modal.confirm({
      centered: true,
      width: 600,
      title: 'Xác nhận câu tiên quyết',
      content: (
        <div className="question-dependency-dialog">
          <p>Câu vừa chọn có các tiên quyết sau. Giữ đầy đủ các câu này trong đề:</p>
          <DependencyList questions={questions} ids={required} />
        </div>
      ),
      okText: 'Xác nhận chọn',
      cancelText: 'Hủy chọn',
      onOk: () => choose(ids, acceptLatest),
    })
    return
  }
  choose(ids, acceptLatest)
}
