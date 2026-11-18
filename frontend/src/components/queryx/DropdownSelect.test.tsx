import { useState } from 'react'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { DropdownSelect } from './DropdownSelect'

afterEach(cleanup)

function Example() {
  const [value, setValue] = useState('all')
  return (
    <>
      <DropdownSelect aria-label="Lọc theo database" value={value} onChange={setValue}>
        <option value="all">Tất cả database (8)</option>
        {[{ id: '3', name: 'library_demo', count: 5 }].map((d) => (
          <option key={d.id} value={d.id}>
            {d.name} ({d.count})
          </option>
        ))}
        <option value="none">Chưa xác định database (3)</option>
      </DropdownSelect>
      <output aria-label="Giá trị đã chọn">{value}</output>
    </>
  )
}

it('mở menu tùy chỉnh và chọn đúng giá trị, gồm lựa chọn render từ mảng', async () => {
  render(<Example />)
  const combo = screen.getByRole('combobox', { name: 'Lọc theo database' })
  fireEvent.mouseDown(combo)
  const option = await screen.findByRole('option', { name: 'library_demo (5)' })
  expect(option.closest('.qx-select-popup')).toBeInTheDocument()
  fireEvent.click(option)
  await waitFor(() => expect(combo).toHaveAttribute('aria-expanded', 'false'))
  expect(screen.getByLabelText('Giá trị đã chọn')).toHaveTextContent('3')
})

it('hỗ trợ chọn bằng bàn phím và giữ trạng thái disabled', async () => {
  const change = vi.fn()
  const { rerender } = render(
    <DropdownSelect aria-label="Trạng thái" value="open" onChange={change}>
      <option value="open">Đang mở</option>
      <option value="paused">Tạm dừng</option>
    </DropdownSelect>,
  )
  const combo = screen.getByRole('combobox', { name: 'Trạng thái' })
  fireEvent.keyDown(combo, { key: 'ArrowDown', keyCode: 40, which: 40 })
  await screen.findByRole('option', { name: 'Tạm dừng' })
  fireEvent.keyDown(combo, { key: 'ArrowDown', keyCode: 40, which: 40 })
  fireEvent.keyDown(combo, { key: 'Enter', keyCode: 13, which: 13 })
  expect(change).toHaveBeenCalledWith('paused')
  rerender(
    <DropdownSelect aria-label="Trạng thái" value="open" onChange={change} disabled>
      <option value="open">Đang mở</option>
    </DropdownSelect>,
  )
  expect(screen.getByRole('combobox', { name: 'Trạng thái' })).toBeDisabled()
})
