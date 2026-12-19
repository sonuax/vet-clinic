import cat from '../../assets/pet-cat.png'
import dog from '../../assets/pet-dog.png'
import parrot from '../../assets/pet-parrot.png'
import type { Pet } from '../../api/clinic'

// У Pet поки немає фото, тому беремо фото з макета за видом тварини
const PHOTOS: [RegExp, string][] = [
  [/к[іи]т|к[іи]шк|кот/i, cat],
  [/соб|пес/i, dog],
  [/папуг/i, parrot],
]

export function PetPhoto({ pet, size, radius }: { pet: Pet; size: number; radius?: number }) {
  const photo = PHOTOS.find(([pattern]) => pattern.test(pet.species))?.[1]
  const style = { width: size, height: size, borderRadius: radius }
  if (photo) return <img className="pet-photo" src={photo} alt={pet.name} style={style} />
  return (
    <span className="pet-photo" style={style} role="img" aria-label={pet.name}>
      {pet.name[0]}
    </span>
  )
}
