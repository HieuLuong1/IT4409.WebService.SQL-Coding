import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { QuestionCard } from './QuestionCard'
import type { TheoryQuestion } from '@/features/review/api'

const question: TheoryQuestion = {
    id: 1,
    content: 'Khóa chính có đặc điểm nào?',
    options: [
        { key: 'A', text: 'Cho phép NULL' },
        { key: 'B', text: 'UNIQUE và NOT NULL' },
    ],
    correctOption: 'B',
    source: 'Slide 1 - Trang 12',
    slideCheckpoint: 1,
}

describe('QuestionCard', () => {
    afterEach(cleanup)

    it('báo đúng khi chọn đúng đáp án', () => {
        const onChecked = vi.fn()
        render(<QuestionCard question={question} onChecked={onChecked} />)
        fireEvent.click(screen.getByRole('radio', { name: /UNIQUE và NOT NULL/ }))
        fireEvent.click(screen.getByRole('button', { name: 'Kiểm tra' }))
        expect(onChecked).toHaveBeenCalledWith(true)
        expect(screen.getByRole('status')).toHaveTextContent('Chính xác')
    })

    it('báo sai và gợi ý nguồn khi chọn sai', () => {
        const onChecked = vi.fn()
        render(<QuestionCard question={question} onChecked={onChecked} />)
        fireEvent.click(screen.getByRole('radio', { name: /Cho phép NULL/ }))
        fireEvent.click(screen.getByRole('button', { name: 'Kiểm tra' }))
        expect(onChecked).toHaveBeenCalledWith(false)
        expect(screen.getByRole('status')).toHaveTextContent('Slide 1 - Trang 12')
    })

    it('chưa chọn thì không kiểm tra được', () => {
        render(<QuestionCard question={question} />)
        expect(screen.getByRole('button', { name: 'Kiểm tra' })).toBeDisabled()
    })
})