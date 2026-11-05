import { useState } from 'react'
import type { TheoryQuestion } from '@/features/review/api'
import '@/features/review/review.css'

/** Một câu trắc nghiệm 1 đáp án. Dùng `key={question.id}` ở nơi gọi để đặt lại khi đổi câu.
 *  Chỉ kiểm tra tại chỗ, không tính điểm và không lưu kết quả. */
export function QuestionCard({
    question,
    onChecked,
}: {
    question: TheoryQuestion
    onChecked?: (correct: boolean) => void
}) {
    const [selected, setSelected] = useState('')
    const [checked, setChecked] = useState(false)
    const correct = selected === question.correctOption

    function check() {
        if (!selected || checked) return
        setChecked(true)
        onChecked?.(correct)
    }

    return (
        <div className="rv-question">
            <h3>{question.content}</h3>
            <div className="rv-options" role="radiogroup" aria-label="Các đáp án">
                {question.options.map((option) => {
                    const state = !checked
                        ? selected === option.key
                            ? 'selected'
                            : ''
                        : option.key === question.correctOption
                            ? 'correct'
                            : option.key === selected
                                ? 'wrong'
                                : ''
                    return (
                        <button
                            key={option.key}
                            type="button"
                            role="radio"
                            aria-checked={selected === option.key}
                            className={`rv-option ${state}`}
                            disabled={checked}
                            onClick={() => setSelected(option.key)}
                        >
                            <b>{option.key}</b>
                            <span>{option.text}</span>
                        </button>
                    )
                })}
            </div>
            {!checked ? (
                <button className="qx-btn primary" disabled={!selected} onClick={check}>
                    Kiểm tra
                </button>
            ) : (
                <p className={`rv-result ${correct ? 'ok' : 'bad'}`} role="status">
                    {correct ? 'Chính xác!' : `Chưa đúng. Đáp án đúng là ${question.correctOption}.`}
                    {!correct && question.source && <small> Xem lại: {question.source}</small>}
                </p>
            )}
        </div>
    )
}