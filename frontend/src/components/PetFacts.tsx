import type { Pet } from '../api/clinic'
import { age, number, orDash } from '../pages/owner/schedule'

const SEX = { MALE: 'Самець', FEMALE: 'Самка', UNKNOWN: 'Невідома' }

/** Смуга характеристик тварини (варіант B макета «05»): підпис над значенням, між колонками тонкі лінії. Порожнє — «—». */
export function PetFacts({ pet }: { pet: Pet }) {
  const facts: [string, string][] = [
    ['Вид', orDash(pet.species)],
    ['Порода', orDash(pet.breed)],
    ['Стать', SEX[pet.sex]],
    ['Вік', pet.birth_date ? age(pet.birth_date) : '—'],
    ['Вага', pet.weight_kg ? `${number(pet.weight_kg)} кг` : '—'],
    ['Чип', orDash(pet.microchip)],
  ]
  return (
    <div className="fact-box">
      <dl className="fact-strip">
        {facts.map(([label, value]) => (
          // порода й чип можуть бути довгими: обрізаються трьома крапками, повне значення — у title
          <div key={label} className={label === 'Порода' || label === 'Чип' ? 'fact-long' : undefined}>
            <dt>{label}</dt>
            <dd title={value}>{value}</dd>
          </div>
        ))}
      </dl>
    </div>
  )
}
