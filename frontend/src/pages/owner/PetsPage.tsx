import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import * as api from '../../api/clinic'
import alert from '../../assets/health-alert.svg'
import plusButton from '../../assets/plus.svg'
import scale from '../../assets/scale.svg'
import check from '../../assets/st-check.svg'
import pill from '../../assets/st-pill.svg'
import syringe from '../../assets/st-syringe.svg'
import plus from '../../assets/tile-plus.svg'
import { PetForm } from '../../components/owner/PetForm'
import '../../styles/owner.css'
import '../../styles/pages.css'
import { PetPhoto } from './PetPhoto'
import { age, courseProgress, courseStatus, dayKey, daysBetween, inDays, joinFilled, number, plural } from './schedule'

const SEX = { MALE: 'Самець', FEMALE: 'Самка', UNKNOWN: null }

function status(pet: api.Pet, plans: api.TreatmentPlan[]) {
  const items = plans.filter((plan) => plan.pet_id === pet.id).flatMap((plan) => plan.prescriptions)
  const now = new Date()
  const vaccination = items
    .filter((item) => item.kind === 'VACCINATION')
    .map((item) => new Date(item.first_dose_at))
    .filter((date) => date > now && daysBetween(dayKey(now), dayKey(date)) <= 30)
    .sort((a, b) => a.getTime() - b.getTime())[0]
  if (vaccination) return { icon: syringe, text: `Щеплення ${inDays(vaccination)}`, urgent: true }
  const course = courseProgress(items.filter((item) => item.kind !== 'VACCINATION'))
  if (course?.current) return { icon: pill, text: courseStatus(course), urgent: false }
  return { icon: check, text: 'Без активного лікування', urgent: false }
}

/** Модальне вікно браузера: затемнення, Esc і фокус усередині — без власного коду */
const openModal = (dialog: HTMLDialogElement | null) => {
  if (dialog && !dialog.open) dialog.showModal()
}

export default function PetsPage() {
  const [data, setData] = useState<{ pets: api.Pet[]; plans: api.TreatmentPlan[] } | null>(null)
  const [error, setError] = useState('')
  const [params, setParams] = useSearchParams()
  // id тварини, 'new' або null — форму закрито
  const [editing, setEditing] = useState<number | 'new' | null>(Number(params.get('edit')) || null)
  // ключ форми: кожне відкриття починається з чистого стану
  const [version, setVersion] = useState(0)

  useEffect(() => {
    Promise.all([api.fetchPets(), api.fetchActivePlans()])
      .then(([pets, plans]) => setData({ pets, plans }))
      .catch((err) => setError(err.message))
  }, [])

  if (error) return <p className="error" role="alert">{error}</p>
  if (!data) return <p className="muted">Завантаження…</p>

  const { pets, plans } = data
  const edited = pets.find((pet) => pet.id === editing) ?? null

  function open(target: number | 'new') {
    setEditing(target)
    setVersion((value) => value + 1)
  }

  function close() {
    setEditing(null)
    setParams({}, { replace: true })
  }

  const saved = (pet: api.Pet) =>
    setData(
      (current) =>
        current && {
          ...current,
          pets: current.pets.some((item) => item.id === pet.id)
            ? current.pets.map((item) => (item.id === pet.id ? pet : item))
            : [...current.pets, pet],
        },
    )

  return (
    <div className="page">
      <div className="column">
        <div className="page-head">
          <h1 className="display page-title">Мої тварини</h1>
          <strong className="muted">
            {pets.length} {plural(pets.length, 'улюбленець', 'улюбленці', 'улюбленців')}
          </strong>
          <button className="btn btn-accent push-right" onClick={() => open('new')}>
            <img src={plusButton} alt="" />
            Додати тварину
          </button>
        </div>
        <ul className="pet-cards">
          {pets.map((pet) => {
            const state = status(pet, plans)
            return (
              <li key={pet.id} className="pet-card tap">
                <PetPhoto pet={pet} size={220} radius={24} />
                <div className="pet-name">
                  <Link className="tap-link" to={`/owner/pets/${pet.id}`} title={pet.name}>
                    <PetName name={pet.name} />
                  </Link>
                  <button className="text-button" aria-label={`Редагувати: ${pet.name}`} onClick={() => open(pet.id)}>
                    Редагувати
                  </button>
                </div>
                <div className="card-body">
                  <span className="small muted">
                    {joinFilled([pet.species, pet.breed, pet.birth_date && age(pet.birth_date)])}
                  </span>
                  <span className="pills">
                    {pet.weight_kg && <span>{number(pet.weight_kg)} кг</span>}
                    {SEX[pet.sex] && <span>{SEX[pet.sex]}</span>}
                  </span>
                  <span className={state.urgent ? 'pet-state urgent' : 'pet-state'}>
                    <img src={state.icon} alt="" />
                    {state.text}
                  </span>
                  {pet.allergies.length > 0 && (
                    <span className="pet-state urgent">
                      <img src={alert} alt="" />
                      Алергія: {pet.allergies.join(', ')}
                    </span>
                  )}
                </div>
              </li>
            )
          })}
          <li>
            <button className="add-tile" onClick={() => open('new')}>
              <span>
                <img src={plus} alt="" />
              </span>
              Додати тварину
            </button>
          </li>
        </ul>
        <p className="hint small muted">
          <img src={scale} alt="" />
          Вага потрібна для розрахунку доз ліків, а алергії — щоб лікар не призначив небезпечний препарат
        </p>
      </div>

      {editing !== null && (editing === 'new' || edited) && (
        <dialog className="drawer" ref={openModal} onClose={close} aria-label="Форма тварини">
          <PetForm key={version} pet={edited} onSaved={saved} onPhotoFailed={(pet) => setEditing(pet.id)}
            onDeleted={(pet) => {
              setData((current) => current && { ...current, pets: current.pets.filter((item) => item.id !== pet.id) })
              close()
            }}
            onClose={close} />
        </dialog>
      )}
    </div>
  )
}

/** Ім'я переноситься цілими словами; останнє слово й «›» нерозривні, задовге слово обрізається з «…» */
function PetName({ name }: { name: string }) {
  const words = name.trim().split(/\s+/)
  const last = words.pop()
  return (
    <>
      {words.length > 0 && `${words.join(' ')} `}
      <span className="name-tail">
        <span className="name-last">{last}</span>
        <span className="chev" aria-hidden="true">›</span>
      </span>
    </>
  )
}
