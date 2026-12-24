import cat from '../../assets/pet-cat.png'
import dog from '../../assets/pet-dog.png'
import parrot from '../../assets/pet-parrot.png'
import type { Pet, SpeciesGroup } from '../../api/clinic'

// Якщо власного фото немає, беремо картинку з макета за видом тварини
const PHOTOS: Partial<Record<SpeciesGroup, string>> = { кіт: cat, собака: dog, птах: parrot }

export function PetPhoto({ pet, size, radius }: { pet: Pick<Pet, 'name' | 'species' | 'species_group' | 'photo_url'>; size: number; radius?: number }) {
  const photo = pet.photo_url ?? PHOTOS[pet.species_group]
  const style = { width: size, height: size, borderRadius: radius }
  if (photo) return <img className="pet-photo" src={photo} alt={pet.name} style={style} />
  return (
    <span className="pet-photo" style={style} role="img" aria-label={pet.name}>
      {pet.name[0]}
    </span>
  )
}
