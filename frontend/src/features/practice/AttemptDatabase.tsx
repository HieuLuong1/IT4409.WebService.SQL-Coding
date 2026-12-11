import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Modal } from 'antd'
import { useId, useState } from 'react'
import { DropdownSelect } from '@/components/queryx/DropdownSelect'
import { Icon } from '@/components/queryx/Icon'
import { SqlResult } from '@/features/databases/SqlResult'
import { apiError } from '@/api/errors'
import { workspaceApi } from '@/features/workspace/api'
import type { Attempt, DatabaseTableName } from '@/features/workspace/types'

function tableValue(table: DatabaseTableName) {
  return JSON.stringify([table.schema, table.name])
}

export function AttemptDatabase({ attempt }: { attempt: Attempt }) {
  const pickerId = useId()
  const [table, setTable] = useState<DatabaseTableName | null>(null)
  const [open, setOpen] = useState(false)
  const { data, error, isFetching, isPlaceholderData, refetch } = useQuery({
    queryKey: ['attempt-database-structure', attempt.id, attempt.userId, table],
    queryFn: ({ signal }) =>
      workspaceApi.attemptSampleData(attempt, { table, includeData: false, signal }),
    placeholderData: keepPreviousData,
    gcTime: 0,
    retry: false,
    refetchOnWindowFocus: false,
  })
  const selection = table ?? data?.table
  const currentTable = !error && !isPlaceholderData ? data?.table : null
  const structure = currentTable ? data?.structure : null

  return (
    <>
      {data && data.tables.length > 0 && (
        <>
          <label htmlFor={pickerId} className="qx-field-label">
            Bảng trong database
          </label>
          <DropdownSelect
            id={pickerId}
            aria-label="Bảng trong database"
            value={selection ? tableValue(selection) : ''}
            disabled={isFetching}
            onChange={(value) => {
              const next = data.tables.find((item) => tableValue(item) === value)
              if (next) setTable(next)
            }}
          >
            {data.tables.map((item) => (
              <option key={tableValue(item)} value={tableValue(item)}>
                {item.schema}.{item.name}
              </option>
            ))}
          </DropdownSelect>
          {data.tablesTruncated && <p className="qx-muted">Đang hiển thị 200 bảng đầu tiên.</p>}
        </>
      )}
      {isFetching && (
        <p className="qx-muted" role="status">
          Đang tải cấu trúc bảng…
        </p>
      )}
      {error && (
        <p className="qx-alert error" role="alert">
          {apiError(error)}
        </p>
      )}
      {data?.tables.length === 0 && <p className="qx-muted">Database chưa có bảng dữ liệu.</p>}
      {currentTable && !structure && <p className="qx-muted">Chưa nhận được cấu trúc bảng.</p>}
      <div className="qx-schema-actions">
        {currentTable && (
          <button
            type="button"
            className="qx-btn"
            disabled={isFetching}
            onClick={() => setOpen(true)}
          >
            Xem dữ liệu mẫu
          </button>
        )}
        {error && table && (
          <button
            type="button"
            className="qx-btn"
            disabled={isFetching}
            onClick={() => setTable(null)}
          >
            Chọn lại bảng
          </button>
        )}
        <button
          type="button"
          className="qx-icon-btn"
          title="Tải lại cấu trúc bảng"
          aria-label="Tải lại cấu trúc bảng"
          disabled={isFetching}
          onClick={() => void refetch()}
        >
          <Icon name="refresh" size={16} />
        </button>
      </div>
      {structure && (
        <div className="qx-schema-structure">
          <div>
            <h4>Cột và kiểu dữ liệu</h4>
            <dl className="qx-schema-columns">
              {structure.columns.map((column) => (
                <div key={column.name}>
                  <dt>
                    <code>{column.name}</code>
                  </dt>
                  <dd>
                    {column.type}
                    {!column.nullable && ' · NOT NULL'}
                  </dd>
                </div>
              ))}
            </dl>
          </div>
          <div>
            <h4>Khóa và ràng buộc</h4>
            {structure.constraints.length > 0 ? (
              <ul className="qx-schema-constraints">
                {structure.constraints.map((constraint) => (
                  <li key={constraint.name}>
                    <code title={constraint.name}>{constraint.definition}</code>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="qx-muted">Bảng chưa có khóa hoặc ràng buộc.</p>
            )}
          </div>
        </div>
      )}
      <Modal
        open={open}
        centered
        className="qx-editor-modal qx-attempt-sample"
        width={920}
        footer={null}
        onCancel={() => setOpen(false)}
        title={
          <div className="qx-modal-title">
            <h2>Dữ liệu mẫu</h2>
          </div>
        }
      >
        {open && currentTable && (
          <SampleTable key={tableValue(currentTable)} attempt={attempt} table={currentTable} />
        )}
      </Modal>
    </>
  )
}

function SampleTable({ attempt, table }: { attempt: Attempt; table: DatabaseTableName }) {
  const [offset, setOffset] = useState(0)
  const { data, error, isFetching, refetch } = useQuery({
    queryKey: ['attempt-sample-data', attempt.id, attempt.userId, table, offset],
    queryFn: ({ signal }) => workspaceApi.attemptSampleData(attempt, { table, offset, signal }),
    placeholderData: keepPreviousData,
    gcTime: 0,
    retry: false,
    refetchOnWindowFocus: false,
  })
  const page = data?.page

  return (
    <div className="qx-modal-body">
      <code>
        {table.schema}.{table.name}
      </code>
      {isFetching && (
        <p className="qx-muted" role="status">
          Đang tải dữ liệu…
        </p>
      )}
      {error && (
        <div className="qx-alert error" role="alert">
          {apiError(error)}
          <div className="qx-student-actions">
            <button
              type="button"
              className="qx-btn"
              disabled={isFetching}
              onClick={() => void refetch()}
            >
              Thử lại
            </button>
          </div>
        </div>
      )}
      {page && (
        <>
          <SqlResult result={page} />
          {(page.offset > 0 || page.hasNext) && (
            <div className="qx-student-actions">
              <span className="qx-muted">
                {page.rows.length
                  ? `Dòng ${page.offset + 1}–${page.offset + page.rows.length}${page.totalRows != null ? ` / ${page.totalRows.toLocaleString('vi-VN')} bản ghi` : ''}`
                  : 'Trang này không có dữ liệu'}
              </span>
              <div>
                <button
                  type="button"
                  className="qx-btn"
                  disabled={isFetching || page.offset === 0}
                  onClick={() => setOffset(Math.max(0, page.offset - page.limit))}
                >
                  Trang trước
                </button>
                <button
                  type="button"
                  className="qx-btn"
                  disabled={isFetching || !page.hasNext || page.offset + page.limit > 1_000_000}
                  onClick={() => setOffset(page.offset + page.limit)}
                >
                  Trang sau
                </button>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  )
}
