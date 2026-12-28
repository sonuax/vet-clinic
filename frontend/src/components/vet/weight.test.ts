import { describe, expect, it } from 'vitest'
import { axisLabel, kg, scale, weightChange, weightPoints } from './weight'

const rec = (id: number, created_at: string, weight_kg: string | null) => ({ id, created_at, weight_kg })

describe('weightPoints', () => {
  it('лише записи з вагою, за зростанням дати', () => {
    const { points } = weightPoints([
      rec(3, '2026-12-20T10:00:00Z', '4.6'),
      rec(1, '2026-10-01T10:00:00Z', '4.2'),
      rec(2, '2026-11-01T10:00:00Z', null),
      rec(4, '2026-11-15T10:00:00Z', ''),
    ])
    expect(points.map((p) => [p.id, p.kg])).toEqual([[1, 4.2], [3, 4.6]])
  })

  it('порожньо', () => {
    expect(weightPoints([rec(1, '2026-10-01T10:00:00Z', null)]).points).toEqual([])
  })

  it('одна точка — по центру', () => {
    const { points, low, high } = weightPoints([rec(1, '2026-10-01T10:00:00Z', '5')])
    expect(points[0].x).toBe(50)
    expect(points[0].y).toBeCloseTo(50)
    expect([low, high]).toEqual([4.5, 5.5])
  })

  it('x за часом: нерівні проміжки, крайні точки в межах полів', () => {
    const { points } = weightPoints([
      rec(1, '2026-01-01T00:00:00Z', '4'),
      rec(2, '2026-01-04T00:00:00Z', '4.5'),
      rec(3, '2026-01-13T00:00:00Z', '5'),
    ])
    expect(points[0].x).toBe(4)
    expect(points[2].x).toBe(96)
    expect(points[1].x).toBeCloseTo(4 + 92 * 0.25)
  })

  it('y: більша вага вище, усе в межах 0–100', () => {
    const { points } = weightPoints([rec(1, '2026-01-01T00:00:00Z', '3.1'), rec(2, '2026-02-01T00:00:00Z', '7.9')])
    expect(points[1].y).toBeLessThan(points[0].y)
    for (const p of points) expect(p.y).toBeGreaterThan(0), expect(p.y).toBeLessThan(100)
  })

  it('однакові значення не ламають шкалу', () => {
    const { points, low, high } = weightPoints([rec(1, '2026-01-01T00:00:00Z', '4.2'), rec(2, '2026-02-01T00:00:00Z', '4.2')])
    expect(high).toBeGreaterThan(low)
    expect(points.every((p) => Number.isFinite(p.y) && Math.abs(p.y - 50) < 1e-9)).toBe(true)
  })

  it('виміри одного часу — рівномірно, за id', () => {
    const { points } = weightPoints([rec(2, '2026-01-01T00:00:00Z', '4'), rec(1, '2026-01-01T00:00:00Z', '5')])
    expect(points.map((p) => [p.id, p.x])).toEqual([[1, 4], [2, 96]])
  })
})

describe('scale', () => {
  it('запас 15% і не нижче нуля', () => {
    expect(scale(4, 6)).toEqual([3.7, 6.3])
    expect(scale(0.2, 0.2)).toEqual([0, 0.7])
  })
})

describe('weightChange', () => {
  it('зміна від попереднього виміру', () => {
    expect(weightChange([{ kg: 4 }])).toBeNull()
    expect(weightChange([{ kg: 4 }, { kg: 4.8 }])).toBe('+0,8 кг')
    expect(weightChange([{ kg: 4.8 }, { kg: 4.5 }])).toBe('−0,3 кг')
    expect(weightChange([{ kg: 4.5 }, { kg: 4.5 }])).toBe('без змін')
    // похибка дробів: 4.1 − 3.9 = 0.19999…
    expect(weightChange([{ kg: 3.9 }, { kg: 4.1 }])).toBe('+0,2 кг')
    expect(kg(12.25)).toBe('12,25 кг')
  })
})

describe('axisLabel', () => {
  it('вузький діапазон — два знаки, щоб підписи не збігались', () => {
    const [low, high] = scale(4.8, 4.9)
    const labels = [high, (low + high) / 2, low].map((v) => axisLabel(v, low, high))
    expect(new Set(labels).size).toBe(3)
    expect(axisLabel(4, 3, 6)).toBe('4,0')
  })
})
