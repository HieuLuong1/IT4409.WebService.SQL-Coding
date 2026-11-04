import type { CSSProperties } from 'react'
const paths: Record<string, string> = {
  grid: 'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
  room: 'M4 21V3h12v18 M1 21h21 M8 7h4 M8 11h4 M8 15h4 M18 8h3v13',
  database:
    'M20 6c0 2-4 4-8 4S4 8 4 6s4-4 8-4 8 2 8 4z M4 6v12c0 2 4 4 8 4s8-2 8-4V6 M4 12c0 2 4 4 8 4s8-2 8-4',
  book: 'M3 3h6c2 0 3 1 3 2 0-1 1-2 3-2h6v17h-6c-2 0-3 1-3 2 0-1-1-2-3-2H3z M12 5v17',
  code: 'm8 7-5 5 5 5 M16 7l5 5-5 5 M14 4l-4 16',
  exam: 'M9 4H5v18h14V4h-4 M9 2h6v5H9z M8 14l3 3 5-6',
  search: 'M10 3a7 7 0 1 0 0 14 7 7 0 0 0 0-14z M15 15l6 6',
  plus: 'M12 5v14 M5 12h14',
  arrow: 'M4 12h16 M14 6l6 6-6 6',
  users:
    'M9 3a4 4 0 1 0 0 8 4 4 0 0 0 0-8z M2 22v-4c0-3 3-5 7-5s7 2 7 5v4 M17 3a4 4 0 0 1 0 8 M19 14c2 1 3 2 3 5v3',
  clock: 'M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20z M12 6v6l4 2',
  settings: 'M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8z M9 2h6l1 4 4 1 2 5-3 3v5l-5 2-3-3H6l-4-5 3-3V6z',
  copy: 'M8 8h13v13H8z M16 4V1H1v15h3',
  trash: 'M3 6h18 M9 6V3h6v3 M5 6l1 15h12l1-15 M10 10v7 M14 10v7',
  check: 'm4 12 5 5L20 6',
  close: 'm5 5 14 14 M19 5 5 19',
  bell: 'M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9 M10 21h4',
  upload: 'M12 16V2 M7 7l5-5 5 5 M3 15v6h18v-6',
  play: 'm7 3 14 9-14 9z',
  edit: 'm15 3 6 6 M3 21l5-1L21 7l-5-5L3 15z',
  back: 'M20 12H4 M10 6l-6 6 6 6',
  flag: 'M4 22V3c6-5 10 5 16 0v11c-6 5-10-5-16 0',
}
export function Icon({
  name,
  size = 18,
  style,
}: {
  name: string
  size?: number
  style?: CSSProperties
}) {
  return (
    <svg
      aria-hidden="true"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
      style={style}
    >
      <path d={paths[name] ?? paths.code} />
    </svg>
  )
}
