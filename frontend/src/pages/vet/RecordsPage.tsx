import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import * as api from '../../api/clinic'
import '../../styles/owner.css'
import '../../styles/pages.css'
import chevron from '../../assets/patient-chevron.svg'
import { PetPhoto } from '../owner/PetPhoto'

/** Вибір медкартки: пошук за кличкою, власником або чипом. */
export default function RecordsPage() {
  const [pets, setPets] = useState<api.Pet[] | null>(null)
  const [search, setSearch] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    api.fetchPets().then(setPets).catch((err) => setError(err.message))
  }, [])

  if (!pets) return <p className={error ? 'error' : 'muted'}>{error || 'Завантаження…'}</p>

  const query = search.trim().toLowerCase()
  const found = pets.filter((pet) => `${pet.name} ${pet.owner.full_name} ${pet.microchip ?? ''}`.toLowerCase().includes(query))

  return (
    <div className="page">
      <h1 className="display page-title">Медкартки</h1>
      <input className="search" type="search" aria-label="Пошук тварини" placeholder="Кличка, власник або чип" value={search} onChange={(e) => setSearch(e.target.value)} />
      {found.length === 0 && <p className="muted">Нікого не знайдено.</p>}
      <ul className="lined">
        {found.map((pet) => (
          <li key={pet.id}>
            <Link className="record-link tap" to={`/vet/records/${pet.id}`}>
              <PetPhoto pet={pet} size={56} radius={999} />
              <span>
                <strong>{pet.name}</strong>
                <span className="small muted">{pet.species} · {pet.owner.full_name}</span>
              </span>
              {pet.allergies.length > 0 && <span className="allergy-pill">Алергія: {pet.allergies.join(', ')}</span>}
              <img className="chev record-chevron" src={chevron} alt="" />
            </Link>
          </li>
        ))}
      </ul>
    </div>
  )
}
