import { describe, expect, it } from 'vitest'
import { readAccountFile } from './accountFile'

describe('readAccountFile', () => {
  it('reads an uploaded CSV file and handles quoted commas in names', async () => {
    const file = new File(
      [
        'MSSV,Họ và tên,Ngành,Email\n20230001,"Nguyễn An, Bình",KHMT,an@sis.hust.edu.vn\n20230002,Trần Bình,',
      ],
      'students.csv',
      { type: 'text/csv' },
    )

    await expect(readAccountFile(file)).resolves.toEqual({
      fileName: 'students.csv',
      rows: [
        {
          username: '20230001',
          full_name: 'Nguyễn An, Bình',
          extra: 'KHMT',
          email: 'an@sis.hust.edu.vn',
        },
        { username: '20230002', full_name: 'Trần Bình', extra: '', email: '' },
      ],
    })
  })

  it('reads a tab-separated file exported from Excel', async () => {
    const file = new File(
      ['Tên đăng nhập\tHọ và tên\tMã giảng viên\nhoa.le\tLê Thị Hoa\tGV0123'],
      'teachers.tsv',
    )
    const result = await readAccountFile(file)
    expect(result.rows).toEqual([
      { username: 'hoa.le', full_name: 'Lê Thị Hoa', extra: 'GV0123', email: '' },
    ])
  })

  it('rejects unsupported file types', async () => {
    const file = new File(['content'], 'accounts.pdf')
    await expect(readAccountFile(file)).rejects.toThrow(
      'Chỉ hỗ trợ file .xlsx, .csv, .tsv hoặc .txt.',
    )
  })
})
