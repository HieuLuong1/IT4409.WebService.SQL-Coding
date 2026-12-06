/** Quy tắc tên đăng nhập sinh viên giống Microsoft Teams / email HUST (khớp backend
 *  app/modules/users/hust.py): Đặng Kim Ngân, 20225751 -> ngan.dk225751@sis.hust.edu.vn.
 *  Chỉ dùng để xem trước trên giao diện; backend mới là nơi sinh giá trị thật. */

export const STUDENT_EMAIL_DOMAIN = 'sis.hust.edu.vn'
export const MSSV_PATTERN = /^\d{8}$/

function asciiWords(fullName: string): string[] {
  return fullName
    .replace(/đ/g, 'd')
    .replace(/Đ/g, 'D')
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .toLowerCase()
    .split(/\s+/)
    .map((word) => word.replace(/[^a-z]/g, ''))
    .filter(Boolean)
}

/** null nếu MSSV chưa đủ 8 chữ số hoặc họ tên chưa có chữ. */
export function studentUsername(fullName: string, mssv: string): string | null {
  const code = mssv.trim()
  const words = asciiWords(fullName)
  if (!MSSV_PATTERN.test(code) || words.length === 0) return null
  const given = words[words.length - 1]
  const initials = words
    .slice(0, -1)
    .map((word) => word[0])
    .join('')
  return `${given}.${initials}${code.slice(-6)}`
}

export function studentEmail(username: string): string {
  return `${username}@${STUDENT_EMAIL_DOMAIN}`
}
