/** Đọc / ghi CSV cho chức năng tạo tài khoản hàng loạt (Excel: File → Save As → CSV UTF-8). */

export const ACCOUNT_FIELDS = [
  'username',
  'role',
  'full_name',
  'major',
  'identity_id',
  'gender',
  'password',
] as const
export type AccountField = (typeof ACCOUNT_FIELDS)[number]

/** Tên cột chấp nhận được (đã bỏ dấu, chữ thường, khoảng trắng -> "_"). */
const HEADER_ALIASES: Record<string, AccountField> = {
  username: 'username',
  ten_dang_nhap: 'username',
  tai_khoan: 'username',
  mssv: 'username',
  ma_sv: 'username',
  ma_sinh_vien: 'username',
  role: 'role',
  vai_tro: 'role',
  full_name: 'full_name',
  fullname: 'full_name',
  ho_ten: 'full_name',
  ho_va_ten: 'full_name',
  major: 'major',
  nganh: 'major',
  nganh_hoc: 'major',
  identity_id: 'identity_id',
  ma_dinh_danh: 'identity_id',
  cccd: 'identity_id',
  ma_gv: 'identity_id',
  ma_giang_vien: 'identity_id',
  gender: 'gender',
  gioi_tinh: 'gender',
  password: 'password',
  mat_khau: 'password',
}

export function normalizeHeader(header: string): string {
  return header
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .replace(/đ/g, 'd')
    .replace(/Đ/g, 'D')
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '_')
    .replace(/^_|_$/g, '')
}

/** Tách CSV theo RFC 4180 (hỗ trợ ô có dấu ngoặc kép, xuống dòng trong ô). */
export function parseCsvRows(text: string): string[][] {
  const source = text.replace(/^\uFEFF/, '')
  const firstLine = source.split(/\r?\n/, 1)[0] ?? ''
  // Excel bản tiếng Việt hay xuất CSV phân cách bằng ";"
  const delimiter =
    (firstLine.match(/;/g)?.length ?? 0) > (firstLine.match(/,/g)?.length ?? 0) ? ';' : ','
  const rows: string[][] = []
  let row: string[] = []
  let cell = ''
  let quoted = false
  for (let i = 0; i < source.length; i++) {
    const char = source[i]
    if (quoted) {
      if (char === '"' && source[i + 1] === '"') {
        cell += '"'
        i++
      } else if (char === '"') {
        quoted = false
      } else {
        cell += char
      }
    } else if (char === '"') {
      quoted = true
    } else if (char === delimiter) {
      row.push(cell)
      cell = ''
    } else if (char === '\n' || char === '\r') {
      if (char === '\r' && source[i + 1] === '\n') i++
      row.push(cell)
      rows.push(row)
      row = []
      cell = ''
    } else {
      cell += char
    }
  }
  if (cell !== '' || row.length > 0) {
    row.push(cell)
    rows.push(row)
  }
  return rows.filter((cells) => cells.some((value) => value.trim() !== ''))
}

export interface ParsedAccounts {
  rows: Record<string, string>[]
  /** Cột được nhận diện, theo thứ tự trong file. */
  columns: AccountField[]
  /** Cột không nhận diện được (bị bỏ qua). */
  ignored: string[]
}

export function parseAccountsCsv(text: string): ParsedAccounts {
  return parseAccountsTable(parseCsvRows(text))
}

/** Bảng ô (dòng đầu là tiêu đề cột) -> các dòng tài khoản. Dùng chung cho CSV và Excel. */
export function parseAccountsTable(table: string[][]): ParsedAccounts {
  const [header, ...body] = table
  if (!header) return { rows: [], columns: [], ignored: [] }
  const mapping = header.map((name) => HEADER_ALIASES[normalizeHeader(name)])
  const rows = body.map((cells) => {
    const row: Record<string, string> = {}
    mapping.forEach((field, index) => {
      if (field) row[field] = (cells[index] ?? '').trim()
    })
    return row
  })
  return {
    rows,
    columns: mapping.filter((field): field is AccountField => Boolean(field)),
    ignored: header.filter((_, index) => !mapping[index]).map((name) => name.trim()),
  }
}

function escapeCell(value: string): string {
  return /[",\r\n;]/.test(value) ? `"${value.replace(/"/g, '""')}"` : value
}

/** CSV có BOM để Excel đọc đúng tiếng Việt. */
export function toCsv(header: string[], rows: (string | null | undefined)[][]): string {
  const lines = [header, ...rows].map((cells) => cells.map((v) => escapeCell(v ?? '')).join(','))
  return `\uFEFF${lines.join('\r\n')}\r\n`
}

export const SAMPLE_CSV = toCsv(
  ['username', 'role', 'full_name', 'major', 'identity_id', 'gender', 'password'],
  [
    ['20230001', 'Sinh viên', 'Nguyễn Văn An', 'Khoa học Máy tính', '', '', ''],
    ['20230002', 'Sinh viên', 'Trần Thị Bình', 'Kỹ thuật Máy tính', '', '', ''],
    ['hoa.le', 'Giảng viên', 'Lê Thị Hoa', '', 'GV0123', 'Nữ', ''],
  ],
)

export const STUDENT_TEMPLATE = toCsv(
  ['MSSV', 'Họ và tên', 'Ngành', 'Vai trò'],
  [
    ['20230001', 'Nguyễn Văn An', 'Khoa học Máy tính', 'Sinh viên'],
    ['20230002', 'Trần Thị Bình', 'Kỹ thuật Máy tính', 'Sinh viên'],
  ],
)

export const TEACHER_TEMPLATE = toCsv(
  ['Tên đăng nhập', 'Họ và tên', 'Mã định danh', 'Giới tính', 'Vai trò'],
  [['hoa.le', 'Lê Thị Hoa', 'GV0123', 'Nữ', 'Giảng viên']],
)

function cellText(value: unknown): string {
  if (value === null || value === undefined) return ''
  if (value instanceof Date) return value.toISOString().slice(0, 10)
  return String(value).trim()
}

/** Đọc file .xlsx (sheet đầu tiên) hoặc .csv thành danh sách tài khoản. */
export async function readAccountsFile(file: File): Promise<ParsedAccounts> {
  if (/\.xlsx$/i.test(file.name)) {
    // Tải thư viện Excel khi cần, không làm nặng các trang khác
    const { readSheet } = await import('read-excel-file/browser')
    const sheet = await readSheet(file)
    const table = sheet
      .map((row) => row.map(cellText))
      .filter((cells) => cells.some((value) => value !== ''))
    return parseAccountsTable(table)
  }
  return parseAccountsCsv(await file.text())
}

export function downloadText(filename: string, content: string, type = 'text/csv;charset=utf-8') {
  const url = URL.createObjectURL(new Blob([content], { type }))
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  setTimeout(() => URL.revokeObjectURL(url), 0)
}
