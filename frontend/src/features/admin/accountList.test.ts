import { describe, expect, it } from 'vitest'
import { parseAccountList } from './accountList'

const TAB = '\t'
const NL = '\n'

describe('parseAccountList', () => {
  it('reads tab-separated rows pasted from Excel and skips the header row', () => {
    const text = [
      ['MSSV', 'Họ và tên', 'Ngành', 'Email'].join(TAB),
      ['20230001', 'Nguyễn Văn An', 'KHMT', 'an@hust.vn'].join(TAB),
      '',
      ['20230002', 'Trần Bình', ''].join(TAB),
    ].join(NL)
    expect(parseAccountList(text)).toEqual([
      { username: '20230001', full_name: 'Nguyễn Văn An', extra: 'KHMT', email: 'an@hust.vn' },
      { username: '20230002', full_name: 'Trần Bình', extra: '', email: '' },
    ])
  })

  it('reads comma or semicolon separated rows typed by hand', () => {
    const text = ['hoa.le, Lê Thị Hoa, GV0123, hoa@hust.vn', 'nam.tran; Trần Nam'].join(NL)
    expect(parseAccountList(text)).toEqual([
      { username: 'hoa.le', full_name: 'Lê Thị Hoa', extra: 'GV0123', email: 'hoa@hust.vn' },
      { username: 'nam.tran', full_name: 'Trần Nam', extra: '', email: '' },
    ])
  })

  it('returns an empty list for blank input', () => {
    expect(parseAccountList(['  ', ' ', ''].join(NL))).toEqual([])
  })
})
