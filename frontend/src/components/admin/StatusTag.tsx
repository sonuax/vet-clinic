import type { Status } from '../../api/admin'

export const STATUS_LABEL: Record<Status, string> = {
  SCHEDULED: 'Заплановано',
  COMPLETED: 'Завершено',
  CANCELLED: 'Скасовано',
  CANCELLED_BY_CLINIC: 'Скасовано клінікою',
  NO_SHOW: 'Неявка',
}

export const StatusTag = ({ status }: { status: Status }) => (
  <span className={`status-tag st-${status}`} title={STATUS_LABEL[status]}>{STATUS_LABEL[status]}</span>
)
