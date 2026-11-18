import type { CSSProperties } from 'react'
const paths: Record<string, string> = {
  chart: 'M3 3v18h18 M7 16v-4 M12 16V7 M17 16v-7',
  activity: 'M2 12h5l3-8 4 16 3-8h5',
  refresh: 'M20 7v5h-5 M4 17v-5h5 M6 7a7 7 0 0 1 12-2l2 3 M4 16l2 3a7 7 0 0 0 12-2',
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
  user: 'M12 3a4 4 0 1 0 0 8 4 4 0 0 0 0-8z M4 21v-1c0-3.3 3.6-6 8-6s8 2.7 8 6v1',
  lock: 'M5 11h14v10H5z M8 11V7a4 4 0 0 1 8 0v4',
  eye: 'M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6z',
  'eye-off':
    'M3 3l18 18 M10.6 5.1A10 10 0 0 1 12 5c6.5 0 10 7 10 7a17 17 0 0 1-3.2 4.2 M6.6 6.6C3.8 8.4 2 12 2 12s3.5 7 10 7a9.7 9.7 0 0 0 5.4-1.6 M9.9 9.9a3 3 0 0 0 4.2 4.2',
  login: 'M15 3h5v18h-5 M10 17l5-5-5-5 M15 12H3',
  logout: 'M9 3H4v18h5 M16 17l5-5-5-5 M21 12H9',
  shield: 'M12 2l8 3v6c0 5-3.5 9.5-8 11-4.5-1.5-8-6-8-11V5z',
  cap: 'M2 9l10-5 10 5-10 5z M6 11v5c0 1.5 2.7 3 6 3s6-1.5 6-3v-5 M22 9v6',
  alert: 'M12 3 2 21h20z M12 10v4 M12 17h.01',
  'user-plus':
    'M9 3a4 4 0 1 0 0 8 4 4 0 0 0 0-8z M2 21v-1c0-3.3 3.1-6 7-6s7 2.7 7 6v1 M19 8v6 M16 11h6',
  key: 'M7 7a4 4 0 1 0 0 8 4 4 0 0 0 0-8z M11 11h10 M17 11v4 M20 11v3',
  download: 'M12 3v13 M7 11l5 5 5-5 M3 17v4h18v-4',
  chevron: 'm9 6 6 6-6 6',
  terminal: 'M3 4h18v16H3z M7 9l3 3-3 3 M12 15h5',
  server: 'M3 4h18v6H3z M3 14h18v6H3z M7 7h.01 M7 17h.01',
  sync: 'M4 12a8 8 0 0 1 14-5.3L20 9 M20 4v5h-5 M20 12a8 8 0 0 1-14 5.3L4 15 M4 20v-5h5',
  monitor: 'M3 4h18v12H3z M8 20h8 M12 16v4',
  layers: 'm12 3 9 5-9 5-9-5z M3 13l9 5 9-5',
  list: 'M8 6h13 M8 12h13 M8 18h13 M3 6h.01 M3 12h.01 M3 18h.01',
  calendar: 'M4 5h16v16H4z M4 10h16 M9 3v4 M15 3v4',
  filter: 'M3 4h18l-7 8v7l-4 2v-9z',
  file: 'M14 3H6v18h12V7z M14 3v4h4 M9 13h6 M9 17h6',
  help: 'M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20z M9.5 9a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.6V14 M12 17h.01',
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
