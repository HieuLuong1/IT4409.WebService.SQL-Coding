import type { BulkUserRow } from './api'

/** Tiêu đề cột hay gặp khi dán cả bảng từ Excel: dòng đầu khớp thì bỏ qua. */
const HEADER = /^(mssv|mã\s*(sv|sinh viên|gv|giảng viên)|username|tên đăng nhập|tài khoản)$/i

/** Đọc danh sách dán vào ô nhập: mỗi dòng một tài khoản, các cột cách nhau bằng
 *  Tab (dán từ Excel), dấu phẩy hoặc chấm phẩy: tên đăng nhập, họ tên, ngành / mã GV, email. */
export function parseAccountList(text: string): BulkUserRow[] {
  const rows = text
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line) => {
      const cells = (line.includes('\t') ? line.split('\t') : line.split(/[;,]/)).map((cell) =>
        cell.trim(),
      )
      return {
        username: cells[0] ?? '',
        full_name: cells[1] ?? '',
        extra: cells[2] ?? '',
        email: cells[3] ?? '',
      }
    })
  if (rows.length && HEADER.test(rows[0].username)) rows.shift()
  return rows
}
