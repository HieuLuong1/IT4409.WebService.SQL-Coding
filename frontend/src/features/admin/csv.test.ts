import { describe, expect, it } from 'vitest'
import { normalizeHeader, parseAccountsCsv, parseCsvRows, SAMPLE_CSV, toCsv } from './csv'

describe('parseCsvRows', () => {
  it('handles quotes, escaped quotes, CRLF and blank lines', () => {
    const text = 'a,b\r\n"x, y","say ""hi"""\r\n\r\n"multi\nline",z\r\n'
    expect(parseCsvRows(text)).toEqual([
      ['a', 'b'],
      ['x, y', 'say "hi"'],
      ['multi\nline', 'z'],
    ])
  })

  it('detects semicolon delimiter and strips BOM', () => {
    expect(parseCsvRows('\uFEFFa;b\n1;2')).toEqual([
      ['a', 'b'],
      ['1', '2'],
    ])
  })
})

describe('parseAccountsCsv', () => {
  it('maps Vietnamese headers and reports ignored columns', () => {
    const text = 'MSSV,Họ và tên,Vai trò,Ngành,Ghi chú\n20230001, Nguyễn An ,Sinh viên,KHMT,x\n'
    const result = parseAccountsCsv(text)
    expect(result.columns).toEqual(['username', 'full_name', 'role', 'major'])
    expect(result.ignored).toEqual(['Ghi chú'])
    expect(result.rows).toEqual([
      { username: '20230001', full_name: 'Nguyễn An', role: 'Sinh viên', major: 'KHMT' },
    ])
  })

  it('reads the sample file it offers for download', () => {
    const result = parseAccountsCsv(SAMPLE_CSV)
    expect(result.rows).toHaveLength(3)
    expect(result.rows[2]).toMatchObject({ username: 'hoa.le', identity_id: 'GV0123' })
  })
})

describe('helpers', () => {
  it('normalizes headers without diacritics', () => {
    expect(normalizeHeader(' Tên đăng nhập ')).toBe('ten_dang_nhap')
    expect(normalizeHeader('Giới tính')).toBe('gioi_tinh')
  })

  it('escapes cells when writing CSV', () => {
    expect(toCsv(['a'], [['x,"y"']])).toBe('\uFEFFa\r\n"x,""y"""\r\n')
  })
})
