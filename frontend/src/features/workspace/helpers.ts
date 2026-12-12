import type { Question, Room } from './types'

function randomUuid(): string {
  if (typeof globalThis.crypto.randomUUID === 'function') return globalThis.crypto.randomUUID()
  // HTTP LAN does not expose randomUUID; getRandomValues remains available.
  const bytes = globalThis.crypto.getRandomValues(new Uint8Array(16))
  bytes[6] = (bytes[6] & 0x0f) | 0x40
  bytes[8] = (bytes[8] & 0x3f) | 0x80
  const hex = Array.from(bytes, (byte) => byte.toString(16).padStart(2, '0')).join('')
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`
}

export const uid = () => `new-${randomUuid()}`
export const statusLabels: Record<string, string> = {
  open: 'Đang mở',
  paused: 'Tạm dừng',
  closed: 'Đã đóng',
}
export const roomClosedMessage = 'Phòng đã đóng.'

export const roomHasEnded = (room: Pick<Room, 'endsAt'>, now: number) =>
  room.endsAt !== null && Date.parse(room.endsAt) <= now

export const dateLabel = (date: string) =>
  new Date(date).toLocaleString('vi-VN', {
    hour: '2-digit',
    minute: '2-digit',
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
  })
export const questionTitle = (q: Question) => q.content.split('\n')[0]
export function blankQuestion(order: number): Question {
  return {
    id: uid(),
    content: '',
    referenceSql: '',
    expectedResult: null,
    points: 0,
    order,
    unlock: order === 1,
  }
}
export function blankRoom(): Room {
  return {
    id: uid(),
    code: `QX-${randomUuid().slice(0, 8).toUpperCase()}`,
    name: '',
    description: '',
    visibility: 'private',
    status: 'open',
    duration: null,
    startsAt: null,
    endsAt: null,
    createdAt: '',
    memberCount: 0,
    databases: [],
    questions: [],
    submissions: [],
  }
}
export function roomPayload(room: Room) {
  return {
    ...(room.questionIds !== undefined && room.databases.length > 0
      ? {
          questionIds: room.questionIds.map(Number),
          ...(room.questionRevisions &&
          Object.keys(room.questionRevisions).length === room.questionIds.length
            ? { questionRevisions: room.questionRevisions }
            : {}),
        }
      : {}),
    code: room.code,
    name: room.name,
    description: room.description,
    visibility: room.visibility,
    status: room.status,
    duration: room.duration,
    startsAt: room.startsAt ? new Date(room.startsAt).toISOString() : null,
    endsAt: room.endsAt ? new Date(room.endsAt).toISOString() : null,
    databases: room.databases.map((d) => ({
      databaseName: d.databaseName,
      note: d.note,
      id: d.id.startsWith('new-') ? null : Number(d.id),
    })),
  }
}
/** Team convention: a positive duration identifies an exam; no duration is practice. */
export const roomMode = (room: Pick<Room, 'duration'>): 'practice' | 'exam' =>
  room.duration != null && room.duration > 0 ? 'exam' : 'practice'
