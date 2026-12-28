import type { Prescription } from '../../api/clinic'

/** Склад цих призначень звіряють з алергіями тварини (як `DRUG_KINDS` у бекенді) */
const DRUG_KINDS: Prescription['kind'][] = ['MEDICATION', 'VACCINATION']

/** Чи потрібне підтвердження «Я перевірив(ла) склад призначених препаратів» */
export function needsCompositionCheck(allergies: string[] | undefined, items: Pick<Prescription, 'kind'>[]) {
  return Boolean(allergies?.length) && items.some((item) => DRUG_KINDS.includes(item.kind))
}
