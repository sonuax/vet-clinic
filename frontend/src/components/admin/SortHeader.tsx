import { useId } from 'react'
import { nextSort, sortLabel, type Sort } from './sorting'

export interface SortColumn<K extends string> {
  label: string
  /** без ключа колонка не сортується (наприклад, кнопки дій) */
  key?: K
}

interface Props<K extends string> {
  columns: SortColumn<K>[]
  sort: Sort<K> | null
  onSort: (sort: Sort<K> | null) => void
  /** `--cols` таблиці */
  style: React.CSSProperties
}

/**
 * Рядок заголовків таблиці адміністратора: назва колонки — кнопка, клік сортує за зростанням, повторний — за спаданням.
 * Нижче 900px рядок заголовків схований (рядки стають картками), тож там замість нього список «Сортувати за».
 */
export function SortHeader<K extends string>({ columns, sort, onSort, style }: Props<K>) {
  const id = useId()
  const sortable = columns.filter((column): column is Required<SortColumn<K>> => Boolean(column.key))
  const value = sort ? `${sort.key}:${sort.order}` : ''

  return (
    <>
      <label className="a-sort-select" htmlFor={id}>
        Сортувати за
        <select
          id={id}
          value={value}
          onChange={(e) => {
            const [key, order] = e.target.value.split(':') as [K, 'asc' | 'desc']
            onSort(e.target.value ? { key, order } : null)
          }}
        >
          <option value="">Типовим порядком</option>
          {sortable.map((column) => [
            <option key={`${column.key}:asc`} value={`${column.key}:asc`}>{column.label} — за зростанням</option>,
            <option key={`${column.key}:desc`} value={`${column.key}:desc`}>{column.label} — за спаданням</option>,
          ])}
        </select>
      </label>
      <div className="a-row a-head small muted" style={style}>
        {columns.map((column, index) =>
          column.key ? (
            <span key={column.key}>
              <button type="button" className="a-sort" aria-label={sortLabel(column.label, column.key, sort)} onClick={() => onSort(nextSort(sort, column.key!))}>
                {column.label}
                <span className="a-sort-arrow" aria-hidden="true">{sort?.key === column.key ? (sort.order === 'asc' ? '▲' : '▼') : ''}</span>
              </button>
            </span>
          ) : (
            <span key={`empty-${index}`} aria-hidden="true">{column.label}</span>
          ),
        )}
      </div>
    </>
  )
}
