import { describe, expect, it } from 'vitest'
import { nextSort, sortLabel, sortQuery, sortRows } from './sorting'

type Row = { id: number; name: string; price: number | null }
const rows: Row[] = [
  { id: 1, name: 'Ірина', price: 900 },
  { id: 2, name: 'Ґанна', price: 50 },
  { id: 3, name: 'Гліб', price: null },
  { id: 4, name: 'Євген', price: 50 },
  { id: 5, name: 'Андрій', price: 1200 },
]
const value = (row: Row, key: 'name' | 'price') => row[key]
const ids = (list: Row[]) => list.map((row) => row.id)

describe('nextSort', () => {
  it('нова колонка — за зростанням, повторний клік — за спаданням і назад', () => {
    const first = nextSort(null, 'price')
    expect(first).toEqual({ key: 'price', order: 'asc' })
    const second = nextSort(first, 'price')
    expect(second).toEqual({ key: 'price', order: 'desc' })
    expect(nextSort(second, 'price')).toEqual({ key: 'price', order: 'asc' })
    expect(nextSort(second, 'name')).toEqual({ key: 'name', order: 'asc' })
  })
})

describe('sortLabel і sortQuery', () => {
  it('доступна назва каже, як відсортовано', () => {
    expect(sortLabel('Ціна', 'price', { key: 'price', order: 'asc' })).toBe('Ціна, відсортовано за зростанням')
    expect(sortLabel('Ціна', 'price', { key: 'price', order: 'desc' })).toBe('Ціна, відсортовано за спаданням')
    expect(sortLabel('Ціна', 'price', { key: 'name', order: 'asc' })).toBe('Ціна')
  })
  it('без сортування параметри порожні', () => {
    expect(sortQuery(null)).toEqual({ sort: '', order: '' })
    expect(sortQuery({ key: 'date', order: 'desc' })).toEqual({ sort: 'date', order: 'desc' })
  })
})

describe('sortRows', () => {
  it('без сортування — початковий порядок і нова копія', () => {
    const result = sortRows(rows, null, value)
    expect(ids(result)).toEqual([1, 2, 3, 4, 5])
    expect(result).not.toBe(rows)
  })

  it('рядки — за українською абеткою в обох напрямках', () => {
    expect(sortRows(rows, { key: 'name', order: 'asc' }, value).map((row) => row.name)).toEqual(['Андрій', 'Гліб', 'Ґанна', 'Євген', 'Ірина'])
    expect(sortRows(rows, { key: 'name', order: 'desc' }, value).map((row) => row.name)).toEqual(['Ірина', 'Євген', 'Ґанна', 'Гліб', 'Андрій'])
  })

  it('числа — як числа (1200 більше за 900), порожні в кінці в обох напрямках, рівні — у початковому порядку', () => {
    expect(ids(sortRows(rows, { key: 'price', order: 'asc' }, value))).toEqual([2, 4, 1, 5, 3])
    expect(ids(sortRows(rows, { key: 'price', order: 'desc' }, value))).toEqual([5, 1, 2, 4, 3])
  })

  it('числа в рядках не сортуються як текст, якщо їх перетворили на числа', () => {
    const revenue = [{ id: 1, revenue: '900.00' }, { id: 2, revenue: '12000.00' }, { id: 3, revenue: '150.00' }]
    const sorted = sortRows(revenue, { key: 'revenue', order: 'asc' }, (row) => Number(row.revenue))
    expect(sorted.map((row) => row.id)).toEqual([3, 1, 2])
  })
})
