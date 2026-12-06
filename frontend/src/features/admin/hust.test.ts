import { describe, expect, it } from 'vitest'
import { studentEmail, studentUsername } from './hust'

describe('studentUsername', () => {
  it('follows the HUST Teams formula, matching the existing sample accounts', () => {
    expect(studentUsername('Đặng Kim Ngân', '20225751')).toBe('ngan.dk225751')
    expect(studentUsername('Lương Quý Hiếu', '20235711')).toBe('hieu.lq235711')
    expect(studentUsername('Nguyễn Quốc Nhật Minh', '20235713')).toBe('minh.nqn235713')
    expect(studentUsername('  ĐỖ   đức  ', '20230001')).toBe('duc.d230001')
  })

  it('returns null until the MSSV has 8 digits and the name has letters', () => {
    expect(studentUsername('Đặng Kim Ngân', '2022575')).toBeNull()
    expect(studentUsername('   ', '20225751')).toBeNull()
  })

  it('builds the student email', () => {
    expect(studentEmail('ngan.dk225751')).toBe('ngan.dk225751@sis.hust.edu.vn')
  })
})
