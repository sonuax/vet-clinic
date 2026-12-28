/** Сортування таблиць адміністратора: стан, наступний стан після кліку й сортування на клієнті. */

export type Order = 'asc' | 'desc'
export interface Sort<K extends string> {
  key: K
  order: Order
}

/** Клік на назву колонки: нова колонка — за зростанням, та сама — змінює напрямок. */
export function nextSort<K extends string>(current: Sort<K> | null, key: K): Sort<K> {
  return current?.key === key ? { key, order: current.order === 'asc' ? 'desc' : 'asc' } : { key, order: 'asc' }
}

/** Доступна назва кнопки: «Ціна, відсортовано за зростанням» або просто «Ціна». */
export function sortLabel<K extends string>(label: string, key: K, sort: Sort<K> | null) {
  if (sort?.key !== key) return label
  return `${label}, відсортовано ${sort.order === 'asc' ? 'за зростанням' : 'за спаданням'}`
}

/** Параметри запиту для сервера: без сортування — порожні (порядок за замовчуванням). */
export const sortQuery = <K extends string>(sort: Sort<K> | null) => ({ sort: sort?.key ?? '', order: sort?.order ?? '' })

type Value = string | number | null | undefined

/**
 * Сортування на клієнті: числа як числа, рядки за українською абеткою, порожні значення завжди в кінці.
 * Без сортування повертає рядки в початковому порядку; однакові значення зберігають початковий порядок.
 */
export function sortRows<T, K extends string>(rows: readonly T[], sort: Sort<K> | null, value: (row: T, key: K) => Value): T[] {
  if (!sort) return [...rows]
  const sign = sort.order === 'asc' ? 1 : -1
  return rows
    .map((row, index) => ({ row, index, value: value(row, sort.key) }))
    .sort((a, b) => {
      const empty = (a.value == null || a.value === '' ? 1 : 0) - (b.value == null || b.value === '' ? 1 : 0)
      if (empty) return empty
      let result = 0
      if (typeof a.value === 'number' && typeof b.value === 'number') result = a.value - b.value
      else if (a.value != null && b.value != null) result = String(a.value).localeCompare(String(b.value), 'uk')
      return result * sign || a.index - b.index
    })
    .map(({ row }) => row)
}
