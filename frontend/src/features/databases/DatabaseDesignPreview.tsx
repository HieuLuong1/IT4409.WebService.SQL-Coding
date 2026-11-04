import type { SqlDraft } from '@/features/rooms/design'
export function DatabaseDesignPreview({ source }: { source?: SqlDraft }) {
  return (
    <div className="qx-source-preview">
      <div className="qx-draft-notice">SQL khởi tạo · Bản thiết kế trên máy này, chưa thực thi</div>
      {source?.ddl || source?.seed ? (
        <>
          <details open>
            <summary>SQL cấu trúc {source.ddlFile && `· ${source.ddlFile}`}</summary>
            <pre className="qx-sql-block">{source.ddl || 'Chưa nhập SQL cấu trúc.'}</pre>
          </details>
          <details>
            <summary>Dữ liệu mẫu {source.seedFile && `· ${source.seedFile}`}</summary>
            <pre className="qx-sql-block">{source.seed || 'Chưa cung cấp dữ liệu mẫu.'}</pre>
          </details>
        </>
      ) : (
        <p className="qx-muted">
          Chưa có SQL cấu trúc/dữ liệu mẫu trong bản thiết kế. Chọn Chỉnh sửa database để nhập hoặc
          tải lên file .sql.
        </p>
      )}
    </div>
  )
}
