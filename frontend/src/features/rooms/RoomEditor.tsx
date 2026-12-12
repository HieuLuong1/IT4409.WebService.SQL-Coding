import { useCallback, useEffect, useRef, useState } from 'react'
import { Modal, App as AntApp } from 'antd'
import { Icon } from '@/components/queryx/Icon'
import { apiError } from '@/api/errors'
import { workspaceApi } from '@/features/workspace/api'
import { blankDesign } from '@/features/workspace/design'
import type { RoomDesign, RoomMode } from '@/features/workspace/design'
import { missingPrerequisites } from '@/features/workspace/prerequisites'
import type { PracticeDatabase, Room } from '@/features/workspace/types'
import { DatabaseDetailModal } from './editor/DatabaseDetailModal'
import { RoomDatabaseStep } from './editor/RoomDatabaseStep'
import { RoomInfoStep } from './editor/RoomInfoStep'
import { requestQuestionSelection } from './editor/questionSelection'
import {
  designPayload,
  initialRoomDraft,
  validateRoomStep,
  withDatabase,
  withQuestionIds,
  type RoomStep,
  type UpdateRoom,
} from './editor/roomDraft'
import { useDatabaseTemplates } from './editor/useDatabaseTemplates'

const STEPS = ['Thông tin phòng', 'Database'] as const
const MODE_TITLES: Record<RoomMode, string> = {
  exam: 'phòng thi',
  practice: 'phòng luyện tập',
  unclassified: 'phòng thực hành',
}

/** Modal tạo / sửa phòng: bước thông tin rồi bước database và chọn câu hỏi. */
export function RoomEditor({
  initial,
  initialStep = 0,
  initialDesign = blankDesign(),
  onClose,
  onSave,
}: {
  initial: Room
  initialStep?: number
  initialDesign?: RoomDesign
  onClose: () => void
  onSave: (room: Room, design: RoomDesign) => Promise<boolean>
}) {
  const { modal } = AntApp.useApp()
  const showError = useCallback(
    (content: string) =>
      modal.error({ centered: true, title: 'Không thể thực hiện thao tác', content }),
    [modal],
  )
  const isNewRoom = initial.id.startsWith('new-')
  const hasAttempts = (initial.attemptCount ?? initial.attempts?.length ?? 0) > 0
  const databaseLocked = hasAttempts
  const selectionLocked = hasAttempts
  const scrollBody = useRef<HTMLDivElement>(null)
  const [draft, setDraft] = useState<Room>(() => initialRoomDraft(initial))
  const [design, setDesign] = useState<RoomDesign>(() => structuredClone(initialDesign))
  const useGeneratedCode = isNewRoom && design.mode === 'practice' && draft.visibility === 'public'
  const [step, setStep] = useState<RoomStep>(initialStep >= 1 ? 1 : 0)
  const [busy, setBusy] = useState(false)
  const [inspecting, setInspecting] = useState<PracticeDatabase | null>(null)
  useEffect(() => {
    if (scrollBody.current) scrollBody.current.scrollTop = 0
  }, [step])
  const templates = useDatabaseTemplates({
    selectedDatabaseId: draft.databases[0]?.id,
    selectionLocked,
    setDraft,
    showError,
  })
  const missing = missingPrerequisites(draft.questions, draft.questionIds ?? [])
  const validate = (target: RoomStep) =>
    validateRoomStep(target, draft, design, { selectionLocked, missing })

  const update: UpdateRoom = (key, value) => setDraft((previous) => ({ ...previous, [key]: value }))
  function changeMode(mode: Exclude<RoomMode, 'unclassified'>) {
    setDesign({ ...design, mode })
    if (mode === 'practice')
      setDraft((previous) => ({ ...previous, duration: null, startsAt: null, endsAt: null }))
  }
  async function selectDatabase(database: PracticeDatabase | null) {
    if (databaseLocked) return
    if (!database) return setDraft((previous) => withDatabase(previous, null))
    if (database.id === draft.databases[0]?.id) return
    setBusy(true)
    try {
      const questions = (await workspaceApi.questions(database.id, true)).filter(
        (q) => q.databaseId === database.id && q.unlock,
      )
      setDraft((previous) => withDatabase(previous, database, questions))
    } catch (e) {
      showError(apiError(e))
    } finally {
      setBusy(false)
    }
  }
  function requestQuestions(ids: string[], acceptLatest = false) {
    requestQuestionSelection({
      modal,
      questions: draft.questions,
      selectedIds: draft.questionIds ?? [],
      ids,
      acceptLatest,
      choose: (chosen, latest) => setDraft((previous) => withQuestionIds(previous, chosen, latest)),
    })
  }
  async function save() {
    for (const target of [0, 1] as const) {
      const problem = validate(target)
      if (problem) {
        setStep(target)
        if (target === 1 && missing.length) requestQuestions(draft.questionIds ?? [])
        else showError(problem)
        return
      }
    }
    setBusy(true)
    try {
      const room = useGeneratedCode ? { ...draft, code: initial.code } : draft
      if (await onSave(room, designPayload(design, draft))) onClose()
    } finally {
      setBusy(false)
    }
  }
  function next() {
    const problem = validate(step)
    if (problem) showError(problem)
    else setStep(1)
  }

  return (
    <>
      <Modal
        open
        centered
        onCancel={() => {
          if (!busy) onClose()
        }}
        closable={!busy}
        mask={{ closable: !busy }}
        footer={null}
        width="min(1040px, calc(100vw - 32px))"
        className="qx-editor-modal qx-room-metadata-editor workspace-catalog-modal"
        title={
          <div className="qx-modal-title">
            <span className="qx-square soft">
              <Icon name="room" />
            </span>
            <div>
              <h2>
                {initial.id.startsWith('new-') ? 'Tạo' : 'Chỉnh sửa'} {MODE_TITLES[design.mode]}
              </h2>
            </div>
          </div>
        }
      >
        <div className="qx-editor-steps">
          {STEPS.map((label, i) => (
            <button
              disabled={busy}
              key={label}
              aria-current={step === i ? 'step' : undefined}
              className={step === i ? 'active' : ''}
              onClick={() => setStep(i as RoomStep)}
            >
              <span>{i + 1}</span>
              {label}
            </button>
          ))}
        </div>
        <div
          className="qx-modal-body"
          ref={scrollBody}
          role="region"
          aria-label="Nội dung chỉnh sửa phòng"
        >
          <fieldset disabled={busy} style={{ border: 0, padding: 0, margin: 0, minWidth: 0 }}>
            {step === 0 && (
              <RoomInfoStep
                draft={draft}
                mode={design.mode}
                createdAt={initial.createdAt}
                useGeneratedCode={useGeneratedCode}
                busy={busy}
                update={update}
                onModeChange={changeMode}
              />
            )}
            {step === 1 && (
              <RoomDatabaseStep
                draft={draft}
                templates={templates}
                busy={busy}
                databaseLocked={databaseLocked}
                selectionLocked={selectionLocked}
                onSelectDatabase={(database) => void selectDatabase(database)}
                onInspect={setInspecting}
                onRequestQuestions={requestQuestions}
              />
            )}
          </fieldset>
        </div>
        <div className="qx-modal-footer" aria-label="Thao tác với phòng">
          <div>
            <button
              disabled={busy}
              className="qx-btn"
              onClick={() => (step ? setStep(0) : onClose())}
            >
              {step ? 'Quay lại' : 'Hủy bỏ'}
            </button>
            {step === 0 ? (
              <button className="qx-btn primary" disabled={busy} onClick={next}>
                Tiếp tục
              </button>
            ) : (
              <button className="qx-btn primary" disabled={busy} onClick={() => void save()}>
                {busy ? 'Đang lưu…' : 'Lưu phòng'}
              </button>
            )}
          </div>
        </div>
      </Modal>
      {inspecting && (
        <DatabaseDetailModal
          key={inspecting.id}
          database={inspecting}
          onClose={() => setInspecting(null)}
          showError={showError}
        />
      )}
    </>
  )
}
