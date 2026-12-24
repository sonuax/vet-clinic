import { useEffect, useState, type ChangeEvent, type KeyboardEvent, type SubmitEvent } from 'react'
import * as api from '../../api/clinic'
import check from '../../assets/confirm-check.svg'
import heart from '../../assets/health-heart.svg'
import photoPlus from '../../assets/photo-plus.svg'

const MAX_PHOTO = 5 * 1024 * 1024
const SPECIES: Record<api.SpeciesGroup, string> = { кіт: 'Кіт', собака: 'Собака', птах: 'Птах', гризун: 'Гризун', інше: 'Інше' }

interface Props {
  pet: api.Pet | null
  onSaved: (pet: api.Pet) => void
  /** дані збережені, а фото ні */
  onPhotoFailed: (pet: api.Pet) => void
  /** тварину видалено (лише для наявної) */
  onDeleted?: (pet: api.Pet) => void
  onClose: () => void
}

export function PetForm({ pet, onSaved, onPhotoFailed, onDeleted, onClose }: Props) {
  const [form, setForm] = useState({
    name: pet?.name ?? '',
    species_group: pet?.species_group ?? ('кіт' as api.SpeciesGroup),
    // уточнення: порожнє, якщо збігається з назвою групи
    species: pet && pet.species !== SPECIES[pet.species_group] ? pet.species : '',
    breed: pet?.breed ?? '',
    sex: pet?.sex ?? ('UNKNOWN' as api.Pet['sex']),
    birth_date: pet?.birth_date ?? '',
    weight_kg: pet?.weight_kg ?? '',
    microchip: pet?.microchip ?? '',
    chronic_conditions: pet?.chronic_conditions ?? '',
    notes: pet?.notes ?? '',
  })
  const [allergies, setAllergies] = useState(pet?.allergies ?? [])
  const [allergy, setAllergy] = useState('')
  const [photo, setPhoto] = useState<File | null>(null)
  const [preview, setPreview] = useState('')
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const [confirmDelete, setConfirmDelete] = useState(false)
  const [photoRemoved, setPhotoRemoved] = useState(false)

  useEffect(() => () => URL.revokeObjectURL(preview), [preview])

  const field = (name: 'name' | 'species' | 'breed' | 'birth_date' | 'weight_kg' | 'microchip' | 'chronic_conditions' | 'notes') => ({
    value: form[name],
    onChange: (e: ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => setForm({ ...form, [name]: e.target.value }),
  })

  /** Список з тим, що вже набрано в полі */
  function withTyped() {
    const value = allergy.trim()
    const known = allergies.some((item) => item.toLowerCase() === value.toLowerCase())
    return value && !known ? [...allergies, value] : allergies
  }

  function addAllergy() {
    setAllergies(withTyped())
    setAllergy('')
  }

  function allergyKey(e: KeyboardEvent<HTMLInputElement>) {
    if (e.key !== 'Enter' && e.key !== ',') return
    e.preventDefault()
    addAllergy()
  }

  function choosePhoto(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0]
    setError('')
    if (!file) return
    if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type) || file.size > MAX_PHOTO) {
      e.target.value = ''
      setError('Оберіть фото JPEG, PNG або WebP до 5 МБ')
      return
    }
    setPhoto(file)
    setPreview(URL.createObjectURL(file))
  }

  async function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault()
    setError('')
    setSaving(true)
    const data: api.PetInput = {
      name: form.name,
      species_group: form.species_group,
      species: form.species.trim() || SPECIES[form.species_group],
      breed: form.breed.trim() || null,
      sex: form.sex,
      birth_date: form.birth_date || null,
      weight_kg: form.weight_kg ? Number(form.weight_kg) : null,
      microchip: form.microchip.trim() || null,
      allergies: withTyped(),
      chronic_conditions: form.chronic_conditions.trim() || null,
      notes: form.notes.trim() || null,
    }
    try {
      let result = pet ? await api.updatePet(pet.id, data) : await api.createPet(data)
      onSaved(result)
      if (photo) {
        try {
          result = await api.uploadPetPhoto(result.id, photo)
          onSaved(result)
        } catch (err) {
          // далі це редагування, щоб повторна спроба не створила дубль
          if (!pet) onPhotoFailed(result)
          throw err
        }
      }
      onClose()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Не вдалося зберегти')
      setSaving(false)
    }
  }

  // через dialog.close(), щоб фокус повернувся на кнопку, якою форму відкрили
  function close(e: { currentTarget: HTMLElement }) {
    e.currentTarget.closest('dialog')?.close()
  }

  const shown = preview || (photoRemoved ? null : pet?.photo_url)

  /** Прибрати фото: не вибране в формі — просто скидається, збережене — видаляється на сервері */
  async function removePhoto() {
    setError('')
    if (preview) {
      setPhoto(null)
      setPreview('')
      return
    }
    if (!pet) return
    setSaving(true)
    try {
      onSaved(await api.removePetPhoto(pet.id))
      setPhotoRemoved(true)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Не вдалося прибрати фото')
    } finally {
      setSaving(false)
    }
  }

  async function remove() {
    if (!pet) return
    setError('')
    setSaving(true)
    try {
      await api.deletePet(pet.id)
      onDeleted?.(pet)
    } catch (err) {
      // наприклад, 409 «Тварина має медичну історію або прийоми, видалення неможливе»
      setError(err instanceof Error ? err.message : 'Не вдалося видалити')
      setSaving(false)
      setConfirmDelete(false)
    }
  }

  return (
    <form className="pet-form" onSubmit={submit}>
      <div className="drawer-head">
        <h2>{pet ? `Редагувати: ${pet.name}` : 'Нова тварина'}</h2>
        <button type="button" className="drawer-close" aria-label="Закрити" onClick={close}>✕</button>
      </div>
      <label className="photo-pick">
        <span className="photo-circle">{shown ? <img className="preview" src={shown} alt="Прев'ю фото" /> : <img src={photoPlus} alt="" />}</span>
        <span>
          <strong>{shown ? 'Замінити фото' : 'Завантажити фото'}</strong>
          <span className="small">JPEG, PNG або WebP, до 5 МБ</span>
        </span>
        <input type="file" accept="image/jpeg,image/png,image/webp" onChange={choosePhoto} />
      </label>
      {shown && (
        <button type="button" className="text-button danger photo-remove" onClick={removePhoto} disabled={saving}>
          Прибрати фото
        </button>
      )}
      <div className="field-pair">
        <label className="field">
          Кличка
          <input required maxLength={100} {...field('name')} />
        </label>
        <label className="field">
          Порода
          <input maxLength={100} {...field('breed')} />
        </label>
      </div>
      <div className="field-pair">
        <label className="field">
          Вид
          <select value={form.species_group} onChange={(e) => setForm({ ...form, species_group: e.target.value as api.SpeciesGroup, species: '' })}>
            {api.SPECIES_GROUPS.map((group) => <option key={group} value={group}>{SPECIES[group]}</option>)}
          </select>
        </label>
        <label className="field">
          Уточнення (необов’язково)
          <input maxLength={50} placeholder="Наприклад, хом’як" {...field('species')} />
        </label>
      </div>
      <div className="field-pair">
        <div className="field">
          Стать
          <div className="segmented">
            {([['MALE', 'Самець'], ['FEMALE', 'Самка']] as const).map(([value, label]) => (
              <button
                key={value}
                type="button"
                aria-pressed={form.sex === value}
                // повторний клік знімає вибір: стать може бути невідома
                onClick={() => setForm({ ...form, sex: form.sex === value ? 'UNKNOWN' : value })}
              >
                {label}
              </button>
            ))}
          </div>
        </div>
        <label className="field">
          Дата народження
          <input type="date" max={new Date().toLocaleDateString('en-CA')} {...field('birth_date')} />
        </label>
      </div>
      <div className="field-pair">
        <label className="field">
          Вага, кг
          <input type="number" min="0.01" max="999.99" step="0.01" {...field('weight_kg')} />
        </label>
        <label className="field">
          Чип (необов’язково)
          <input maxLength={32} {...field('microchip')} />
        </label>
      </div>
      <h3 className="health-title">
        <img src={heart} alt="" />
        Здоров’я
      </h3>
      <div className="field">
        <label htmlFor="allergy">Алергії</label>
        <div className="tags">
          {allergies.map((item) => (
            <span key={item}>
              {item}
              <button type="button" aria-label={`Прибрати алергію: ${item}`} onClick={() => setAllergies(allergies.filter((other) => other !== item))}>✕</button>
            </span>
          ))}
          <input id="allergy" maxLength={100} placeholder="+ додати алергію" value={allergy}
            onChange={(e) => setAllergy(e.target.value)} onKeyDown={allergyKey} onBlur={addAllergy} />
        </div>
      </div>
      <label className="field">
        Хронічні захворювання
        <input maxLength={5000} {...field('chronic_conditions')} />
      </label>
      <label className="field">
        Особливості
        <textarea rows={3} maxLength={5000} {...field('notes')} />
      </label>
      {error && <p className="small error" role="alert">{error}</p>}
      {pet && (
        <div className="delete-zone">
          {confirmDelete ? (
            <>
              <p className="small" role="alert">
                Видалити «{pet.name}»? Це незворотно. Тварину з історією прийомів чи лікування видалити не вдасться.
              </p>
              <div className="form-actions">
                <button type="button" className="btn btn-secondary" onClick={() => setConfirmDelete(false)} disabled={saving}>
                  Ні, залишити
                </button>
                <button type="button" className="btn btn-accent" onClick={remove} disabled={saving}>
                  Так, видалити
                </button>
              </div>
            </>
          ) : (
            <button type="button" className="text-button danger" onClick={() => setConfirmDelete(true)} disabled={saving}>
              Видалити тварину
            </button>
          )}
        </div>
      )}
      <div className="form-actions">
        <button type="button" className="btn btn-secondary" onClick={close}>
          Скасувати
        </button>
        <button type="submit" className="btn btn-primary" disabled={saving}>
          <img src={check} alt="" />
          {saving ? 'Зачекайте…' : 'Зберегти'}
        </button>
      </div>
    </form>
  )
}
