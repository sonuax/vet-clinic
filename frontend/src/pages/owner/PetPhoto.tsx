import cat from '../../assets/pet-cat.png'
import dog from '../../assets/pet-dog.png'
import parrot from '../../assets/pet-parrot.png'
import type { Pet } from '../../api/clinic'

// Якщо власного фото немає, беремо картинку з макета за видом тварини
const PHOTOS: [RegExp, string][] = [
  [/к[іи]т|к[іи]шк|кот/i, cat],
  [/соб|пес/i, dog],
  [/папуг|птах/i, parrot],
]

export function PetPhoto({ pet, size, radius }: { pet: Pick<Pet, 'name' | 'species' | 'photo_url'>; size: number; radius?: number }) {
  const photo = pet.photo_url ?? PHOTOS.find(([pattern]) => pattern.test(pet.species))?.[1]
  const style = { width: size, height: size, borderRadius: radius }
  if (photo) return <img className="pet-photo" src={photo} alt={pet.name} style={style} />
  return (
    <span className="pet-photo" style={style} role="img" aria-label={pet.name}>
      {pet.name[0]}
    </span>
  )
}
