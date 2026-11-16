import { Children, isValidElement } from 'react'
import type { CSSProperties, ReactNode } from 'react'
import { Select } from 'antd'
import { Icon } from './Icon'
import './dropdown-select.css'

type Option = { value: string; label: string; disabled?: boolean }
type Props = {
  children: ReactNode
  value: string
  onChange: (value: string) => void
  disabled?: boolean
  id?: string
  'aria-label': string
  className?: string
  style?: CSSProperties
}

function textContent(node: ReactNode): string {
  return Children.toArray(node)
    .map((child) => {
      if (typeof child === 'string' || typeof child === 'number') return String(child)
      if (isValidElement<{ children?: ReactNode }>(child)) return textContent(child.props.children)
      return ''
    })
    .join('')
}

/** One themed popup for every workspace dropdown, including modal forms. */
export function DropdownSelect({
  children,
  value,
  onChange,
  disabled,
  className,
  style,
  ...props
}: Props) {
  const options: Option[] = []
  function collect(nodes: ReactNode) {
    Children.forEach(nodes, (node) => {
      if (
        !isValidElement<{ value?: string | number; disabled?: boolean; children?: ReactNode }>(node)
      )
        return
      if (node.type === 'option') {
        const label = textContent(node.props.children).replace(/\s+/g, ' ').trim()
        options.push({
          value: String(node.props.value ?? label),
          label,
          disabled: node.props.disabled,
        })
      } else collect(node.props.children)
    })
  }
  collect(children)
  return (
    <Select<string>
      {...props}
      value={value}
      onChange={(next) => onChange(next)}
      disabled={disabled}
      options={options}
      showSearch={false}
      virtual={false}
      listHeight={256}
      className={`qx-select ${className || ''}`}
      classNames={{ popup: { root: 'qx-select-popup' } }}
      style={{ width: '100%', ...style }}
      styles={{ root: { borderRadius: 6 }, popup: { root: { borderRadius: 6 } } }}
      suffixIcon={
        <svg
          aria-hidden="true"
          width="14"
          height="14"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.8"
        >
          <path d="m6 9 6 6 6-6" />
        </svg>
      }
      optionRender={(option) => (
        <span className="qx-select-option-label">
          <span>{option.label}</span>
          {option.value === value && <Icon name="check" size={15} />}
        </span>
      )}
      notFoundContent="Không có lựa chọn"
    />
  )
}
