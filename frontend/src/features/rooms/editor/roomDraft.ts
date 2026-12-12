import type { PracticeDatabase, Room } from '@/features/workspace/types'
import type { RoomDesign } from '@/features/workspace/design'

/** Bước của trình chỉnh sửa phòng: 0 = thông tin, 1 = database / bộ đề. */
export type RoomStep = 0 | 1

export type UpdateRoom = <K extends keyof Room>(key: K, value: Room[K]) => void

const pad = (value: number) => String(value).padStart(2, '0')

/** Chuyển thời điểm ISO sang giá trị của ô datetime-local theo giờ máy người dùng. */
export function localDateTime(value: string | null) {
  if (!value) return null
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`
}

export function initialRoomDraft(initial: Room): Room {
  return {
    ...structuredClone(initial),
    status: initial.configuredStatus ?? initial.status,
    startsAt: localDateTime(initial.startsAt),
    endsAt: localDateTime(initial.endsAt),
    questionIds: initial.id.startsWith('new-')
      ? []
      : initial.questions
          .filter((q) => (initial.attemptCount ?? initial.attempts?.length ?? 0) > 0 || q.unlock)
          .map((q) => q.id),
    questionRevisions: Object.fromEntries(
      initial.questions.filter((q) => q.revision).map((q) => [q.id, q.revision!]),
    ),
  }
}

/** Đổi database của phòng: bộ đề đã chọn được làm lại từ đầu. */
export function withDatabase(
  draft: Room,
  database: PracticeDatabase | null,
  questions: Room['questions'] = [],
): Room {
  return {
    ...draft,
    databases: database ? [database] : [],
    questions,
    questionIds: [],
    questionRevisions: {},
  }
}

/**
 * Chọn bộ câu hỏi cho đề thi. Câu đã có trong đề giữ phiên bản đã chọn trước đó,
 * trừ khi acceptLatest (chọn lại toàn bộ) thì lấy phiên bản mới nhất.
 */
export function withQuestionIds(draft: Room, ids: string[], acceptLatest = false): Room {
  return {
    ...draft,
    questionIds: ids,
    questionRevisions: Object.fromEntries(
      draft.questions
        .filter((q) => ids.includes(q.id) && q.revision)
        .map((q) => [
          q.id,
          !acceptLatest && draft.questionIds?.includes(q.id)
            ? (draft.questionRevisions?.[q.id] ?? q.revision!)
            : q.revision!,
        ]),
    ),
  }
}

/** Dữ liệu thiết kế gửi kèm khi lưu phòng. */
export function designPayload(design: RoomDesign, draft: Room): RoomDesign {
  return {
    ...design,
    topic: draft.description,
    questionCount: draft.questionIds?.length ?? 0,
    databaseSql: {},
  }
}

/** Lỗi đầu tiên của một bước, hoặc chuỗi rỗng nếu bước đó hợp lệ. */
export function validateRoomStep(
  target: RoomStep,
  draft: Room,
  design: RoomDesign,
  { selectionLocked, missing }: { selectionLocked: boolean; missing: string[] },
) {
  if (target === 0) {
    const useGeneratedCode =
      draft.id.startsWith('new-') && design.mode === 'practice' && draft.visibility === 'public'
    if (!draft.name.trim()) return 'Hãy nhập tên phòng.'
    if (!useGeneratedCode && !draft.code.trim()) return 'Hãy nhập mã phòng.'
    if (design.mode === 'exam' && (!draft.startsAt || !draft.endsAt || !draft.duration))
      return 'Phòng thi cần giờ bắt đầu, giờ kết thúc và thời lượng làm bài.'
    if (!draft.description.trim()) return 'Hãy nhập chủ đề / kịch bản cho phòng.'
    if (
      draft.duration !== null &&
      (!Number.isInteger(draft.duration) || draft.duration < 1 || draft.duration > 10080)
    )
      return 'Thời lượng phải từ 1 đến 10080 phút hoặc để trống.'
    if (draft.startsAt && draft.endsAt && draft.endsAt <= draft.startsAt)
      return 'Giờ kết thúc phải sau giờ bắt đầu.'
  }
  if (target === 1 && draft.databases.length && !selectionLocked) {
    if (!draft.questionIds?.length)
      return design.mode === 'exam'
        ? 'Chọn ít nhất một câu hỏi cho đề thi.'
        : 'Chọn ít nhất một câu hỏi cho phòng luyện tập.'
    if (missing.length) return 'Bộ đề thiếu câu tiên quyết. Hãy bổ sung hoặc bỏ câu phụ thuộc.'
    const chosen = draft.questions.filter((q) => draft.questionIds?.includes(q.id))
    if (chosen.length !== draft.questionIds.length)
      return 'Có câu đã bị khóa hoặc không còn trong danh sách. Hãy chọn lại.'
    if (
      chosen.some(
        (q) =>
          q.revision &&
          draft.questionRevisions?.[q.id] &&
          q.revision !== draft.questionRevisions[q.id],
      )
    )
      return 'Có câu đã được cập nhật. Hãy bỏ chọn rồi chọn lại câu đó.'
  }
  return ''
}
