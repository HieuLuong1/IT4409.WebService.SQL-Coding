import { formatDate, formatDuration, formatTime, minutesUntil } from './api'
import type { AdminRoom, RoomPhase } from './api'
import type { Tone } from './components'

export const PHASE_LABELS: Record<RoomPhase, string> = {
  live: 'Đang diễn ra',
  upcoming: 'Sắp diễn ra',
  ended: 'Đã kết thúc',
  practice: 'Luyện tập',
  closed: 'Đã đóng',
}

export const PHASE_TONES: Record<RoomPhase, Tone> = {
  live: 'red',
  upcoming: 'blue',
  ended: 'grey',
  practice: 'green',
  closed: 'grey',
}

/** "ĐANG DIỄN RA · CÒN 24 PHÚT", "SẮP DIỄN RA · SAU 2 GIỜ"… */
export function phaseText(room: AdminRoom, now = Date.now()): string {
  const label = PHASE_LABELS[room.phase].toUpperCase()
  if (room.phase === 'live') {
    const left = minutesUntil(room.end_time, now)
    return left !== null ? `${label} · CÒN ${formatDuration(left).toUpperCase()}` : label
  }
  if (room.phase === 'upcoming') {
    const wait = minutesUntil(room.start_time, now)
    return wait !== null ? `${label} · SAU ${formatDuration(wait).toUpperCase()}` : label
  }
  if (room.phase === 'practice') return `${label} · ĐANG MỞ`
  return label
}

/** "14:00 18/11 – 15:30 18/11 (90 phút)" hoặc "Không giới hạn thời gian". */
export function roomSchedule(room: AdminRoom): string {
  if (!room.start_time && !room.end_time) return 'Không giới hạn thời gian'
  const start = room.start_time
    ? `${formatTime(room.start_time)} ${formatDate(room.start_time)}`
    : '…'
  const end = room.end_time ? `${formatTime(room.end_time)} ${formatDate(room.end_time)}` : '…'
  const duration = room.duration ? ` · làm bài ${room.duration} phút` : ''
  return `${start} – ${end}${duration}`
}
