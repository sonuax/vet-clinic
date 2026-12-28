import type { MedicalRecord } from '../../api/clinic'

export interface WeightPoint {
  id: number
  date: Date
  kg: number
  /** положення на графіку у відсотках: x — зліва, y — згори */
  x: number
  y: number
}

export interface WeightChart {
  points: WeightPoint[]
  /** межі шкали, кг */
  low: number
  high: number
}

// поля всередині графіка, щоб крайні точки не обрізались
const PAD_X = 4
const PAD_Y = 10

/** Записи з вагою за зростанням дати (уся історія тварини, без фільтра й пагінації) */
export function weightPoints(records: Pick<MedicalRecord, 'id' | 'weight_kg' | 'created_at'>[]): WeightChart {
  const measured = records
    .filter((record) => record.weight_kg !== null && record.weight_kg !== '' && Number.isFinite(Number(record.weight_kg)))
    .map((record) => ({ id: record.id, date: new Date(record.created_at), kg: Number(record.weight_kg) }))
    .sort((a, b) => a.date.getTime() - b.date.getTime() || a.id - b.id)
  if (!measured.length) return { points: [], low: 0, high: 0 }

  const kgs = measured.map((point) => point.kg)
  const [low, high] = scale(Math.min(...kgs), Math.max(...kgs))
  const first = measured[0].date.getTime()
  const span = measured[measured.length - 1].date.getTime() - first
  const points = measured.map((point, index) => ({
    ...point,
    // за часом; якщо всі виміри одного дня (чи один вимір) — рівномірно або по центру
    x: measured.length === 1 ? 50 : PAD_X + (100 - 2 * PAD_X) * (span ? (point.date.getTime() - first) / span : index / (measured.length - 1)),
    y: PAD_Y + (100 - 2 * PAD_Y) * ((high - point.kg) / (high - low)),
  }))
  return { points, low, high }
}

/** Шкала з запасом; однакові значення не дають нульового діапазону */
export function scale(min: number, max: number): [number, number] {
  if (max - min < 0.05) return [Math.max(0, min - 0.5), max + 0.5]
  const pad = (max - min) * 0.15
  return [Math.max(0, min - pad), max + pad]
}

/** Підписи шкали: при вузькому діапазоні — сотні грама, інакше десяті, щоб сусідні підписи не збігались */
export function axisLabel(value: number, low: number, high: number) {
  const digits = high - low < 1 ? 2 : 1
  return value.toLocaleString('uk-UA', { minimumFractionDigits: digits, maximumFractionDigits: digits })
}

export const kg = (value: number) => `${value.toLocaleString('uk-UA', { maximumFractionDigits: 2 })} кг`

/** Зміна від попереднього виміру: «+0,8 кг», «−0,3 кг», «без змін»; null — порівнювати нема з чим */
export function weightChange(points: Pick<WeightPoint, 'kg'>[]): string | null {
  if (points.length < 2) return null
  const diff = Math.round((points[points.length - 1].kg - points[points.length - 2].kg) * 100) / 100
  if (diff === 0) return 'без змін'
  return `${diff > 0 ? '+' : '−'}${kg(Math.abs(diff))}`
}
