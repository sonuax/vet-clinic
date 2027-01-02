import type { Place, Prescription, UnmarkedThreshold } from '../../api/clinic'
import { plural } from '../../pages/owner/schedule'

export const THRESHOLDS: UnmarkedThreshold[] = [1, 2, 3]

/** У формі: для препарату правило за замовчуванням увімкнене, для процедури — вимкнене (для вакцинації його немає) */
export const defaultUnmarkedAlert = (kind: Prescription['kind']) => kind === 'MEDICATION'

/** «після 2 невідмічених доз поспіль» — для select і короткого опису */
export const thresholdLabel = (count: number) =>
  count === 1 ? 'після 1 невідміченої дози' : `після ${count} невідмічених доз поспіль`

/** Короткий опис правила в списку призначень, перегляді й на сторінці плану; null — правило не діє */
export function unmarkedRule(item: { place: Place; kind?: Prescription['kind']; unmarked_alert: boolean; unmarked_threshold: number }) {
  // щеплення відмічає лікар — власнику про нього не нагадуємо
  if (item.place !== 'HOME' || item.kind === 'VACCINATION' || !item.unmarked_alert) return null
  return `нагадати власнику ${thresholdLabel(item.unmarked_threshold)}`
}

/** Текст банера на головній власника: «Барсик: 2 дози «Паста» без відмітки» */
export const unmarkedBannerText = (alert: { pet_name: string; name: string; count: number }) =>
  `${alert.pet_name}: ${alert.count} ${plural(alert.count, 'доза', 'дози', 'доз')} «${alert.name}» без відмітки`
