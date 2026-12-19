import type { Pet } from '../../api/clinic'
import allPaw from '../../assets/all-pets-paw.svg'
import { PetPhoto } from '../../pages/owner/PetPhoto'
import '../../styles/owner.css'

/** Круглі фото тварин; null — усі. */
export function PetSwitch({ pets, selected, onSelect }: { pets: Pet[]; selected: number | null; onSelect: (id: number | null) => void }) {
  return (
    <div className="pet-switch">
      <span className="small muted">Показати для</span>
      <div className="pet-list">
        <button className="pet-option" aria-pressed={selected === null} onClick={() => onSelect(null)}>
          <span className="pet-ring">
            <span className="pet-all">
              <img src={allPaw} alt="" />
            </span>
          </span>
          Усі
        </button>
        {pets.map((pet) => (
          <button key={pet.id} className="pet-option" aria-pressed={selected === pet.id} onClick={() => onSelect(pet.id)}>
            <span className="pet-ring">
              <PetPhoto pet={pet} size={58} />
            </span>
            {pet.name}
          </button>
        ))}
      </div>
    </div>
  )
}
