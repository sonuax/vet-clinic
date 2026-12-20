import type { Status } from '../../api/admin'

export const STATUS_LABEL: Record<Status, string> = {
  SCHEDULED: 'Заплановано',
  COMPLETED: 'Завершено',
  CANCELLED: 'Скасовано',
  NO_SHOW: 'Неявка',
}

export const StatusTag = ({ status }: { status: Status }) => (
  <span className={`status-tag st-${status}`}>{STATUS_LABEL[status]}</span>
)
