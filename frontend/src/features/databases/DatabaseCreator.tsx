import { Icon } from '@/components/queryx/Icon'
import type { PracticeDatabase } from '@/features/workspace/types'
import './database-creator.css'

export function DatabaseCreator({ database }: { database: PracticeDatabase }) {
  return (
    <p
      className="database-creator"
      title={database.creatorUsername ? `Tài khoản: ${database.creatorUsername}` : undefined}
    >
      <Icon name="user" size={15} />
      <span>
        Người tạo:{' '}
        <strong>{database.creatorName || database.creatorUsername || 'Chưa xác định'}</strong>
      </span>
    </p>
  )
}
