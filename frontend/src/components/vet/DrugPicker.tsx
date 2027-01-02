import { useEffect, useId, useRef, useState, type KeyboardEvent } from 'react'
import * as api from '../../api/clinic'

const MIN_QUERY = 2
const sameName = (a: string, b: string) => a.trim().replace(/\s+/g, ' ').toLocaleLowerCase('uk') === b.trim().replace(/\s+/g, ' ').toLocaleLowerCase('uk')
export const groupsLabel = (groups: api.AllergenGroup[]) => groups.map((group) => api.ALLERGEN_GROUPS[group]).join(', ')
export const matchLine = (match: api.AllergenMatch) => `⚠ Містить: ${match.found} — алергія тварини: ${match.allergy}`

/** Склад препарату з довідника й збіги з алергіями тварини (червоним). */
export function DrugComposition({ drug, matches }: { drug: api.DrugBrief; matches: api.AllergenMatch[] }) {
  return (
    <div className="drug-card small" aria-label={`Склад: ${drug.name}`} role="group">
      <span className="drug-card-head">
        <strong>Склад</strong>
        {!drug.verified && <span className="status-tag st-UNVERIFIED">склад не перевірено адміністратором</span>}
      </span>
      <dl>
        <dt>Діюча речовина</dt>
        <dd>{drug.active_substance}</dd>
        <dt>Допоміжні речовини</dt>
        <dd>{drug.excipients || 'не вказано'}</dd>
        <dt>Групи алергенів</dt>
        <dd>{drug.allergen_groups.length ? groupsLabel(drug.allergen_groups) : 'не вказано'}</dd>
      </dl>
      {drug.instruction_url && (
        <a href={drug.instruction_url} target="_blank" rel="noopener noreferrer">Інструкція ↗</a>
      )}
      {matches.map((match) => (
        <p key={`${match.allergy}|${match.reason}`} className="drug-match">{matchLine(match)}</p>
      ))}
    </div>
  )
}

interface Props {
  label: string
  name: string
  drug: api.Drug | null
  petId: number
  onChange: (name: string, drug: api.Drug | null) => void
}

/**
 * «Назва препарату» з автодоповненням із довідника (combobox). Вибір необов'язковий: назва без
 * довідника працює як раніше, а для нової можна одразу «Додати в довідник».
 */
export function DrugPicker({ label, name, drug, petId, onChange }: Props) {
  const id = useId()
  const [options, setOptions] = useState<api.Drug[]>([])
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(-1)
  const [searched, setSearched] = useState('')
  const [adding, setAdding] = useState(false)
  const latest = useRef('')

  const query = name.trim()
  useEffect(() => {
    if (query.length < MIN_QUERY || drug) {
      setOptions([])
      return
    }
    latest.current = query
    const timer = window.setTimeout(() => {
      api
        .searchDrugs(query, petId)
        .then((found) => {
          if (latest.current !== query) return
          setOptions(found)
          setSearched(query)
          setActive(-1)
        })
        .catch(() => setOptions([]))
    }, 250)
    return () => window.clearTimeout(timer)
  }, [query, petId, drug])

  function choose(next: api.Drug) {
    onChange(next.name, next)
    setOpen(false)
    setAdding(false)
  }

  function onKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    const shown = open && options.length > 0
    if (event.key === 'ArrowDown' && options.length) {
      event.preventDefault()
      setOpen(true)
      setActive((index) => (index + 1) % options.length)
    } else if (event.key === 'ArrowUp' && shown) {
      event.preventDefault()
      setActive((index) => (index <= 0 ? options.length - 1 : index - 1))
    } else if (event.key === 'Enter' && shown && active >= 0) {
      event.preventDefault()
      choose(options[active])
    } else if (event.key === 'Escape' && shown) {
      event.preventDefault()
      setOpen(false)
    }
  }

  const listId = `${id}-list`
  const showList = open && options.length > 0 && !drug
  const known = options.some((option) => sameName(option.name, query))
  const canAdd = !drug && !adding && query.length >= MIN_QUERY && searched === query && !known

  return (
    <div className="drug-picker">
      <div className="field">
      <label htmlFor={`${id}-input`}>{label}</label>
      <div className="drug-combo">
        <input
          id={`${id}-input`}
          role="combobox"
          aria-autocomplete="list"
          aria-expanded={showList}
          aria-controls={listId}
          aria-activedescendant={showList && active >= 0 ? `${id}-option-${active}` : undefined}
          autoComplete="off"
          required
          pattern=".*\S.*"
          maxLength={255}
          value={name}
          onChange={(event) => {
            const value = event.target.value
            // інша назва — вже не вибраний препарат
            onChange(value, drug && sameName(drug.name, value) ? drug : null)
            setOpen(true)
          }}
          onFocus={() => setOpen(true)}
          onBlur={() => setOpen(false)}
          onKeyDown={onKeyDown}
        />
        {showList && (
          <ul id={listId} role="listbox" aria-label="Препарати з довідника" className="drug-options">
            {options.map((option, index) => (
              <li
                key={option.id}
                id={`${id}-option-${index}`}
                role="option"
                aria-selected={index === active}
                className={index === active ? 'active' : undefined}
                // mousedown, щоб вибір спрацював раніше за blur поля
                onMouseDown={(event) => (event.preventDefault(), choose(option))}
              >
                <strong>{option.name}</strong>
                <span className="small muted">{option.active_substance}</span>
                {option.matches.length > 0 && <span className="small drug-match">⚠ алергія тварини: {option.matches.map((m) => m.allergy).join(', ')}</span>}
              </li>
            ))}
          </ul>
        )}
      </div>
      </div>
      {drug && <DrugComposition drug={drug} matches={drug.matches} />}
      {canAdd && (
        <button type="button" className="text-button drug-add" onClick={() => setAdding(true)}>
          + Додати в довідник
        </button>
      )}
      {adding && (
        <NewDrugForm
          initialName={query}
          onCancel={() => setAdding(false)}
          onSaved={async (created) => {
            // збіги з алергіями цієї тварини — з пошуку з pet_id
            const found = await api.searchDrugs(created.name, petId).catch(() => [])
            choose(found.find((item) => item.id === created.id) ?? created)
          }}
        />
      )}
    </div>
  )
}

/**
 * Невелика форма «Додати в довідник». Не окремий <form>: вона всередині форми призначення,
 * тож перевіряє поля сама, а Enter у полях зберігає препарат, а не додає призначення.
 */
export function NewDrugForm({ initialName, onCancel, onSaved }: { initialName: string; onCancel: () => void; onSaved: (drug: api.Drug) => void | Promise<void> }) {
  const id = useId()
  const [values, setValues] = useState({ name: initialName, active_substance: '', excipients: '', instruction_url: '' })
  const [groups, setGroups] = useState<api.AllergenGroup[]>([])
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const set = (key: keyof typeof values) => (event: { target: { value: string } }) => setValues({ ...values, [key]: event.target.value })

  async function save() {
    const name = values.name.trim()
    const substance = values.active_substance.trim()
    const url = values.instruction_url.trim()
    if (!name || !substance) return setError('Вкажіть назву й діючу речовину')
    if (url && !/^https?:\/\/\S+$/.test(url)) return setError('Посилання на інструкцію має починатися з http:// або https://')
    setSaving(true)
    setError('')
    try {
      const created = await api.createDrug({
        name,
        active_substance: substance,
        excipients: values.excipients.trim() || null,
        allergen_groups: groups,
        instruction_url: url || null,
      })
      await onSaved(created)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Не вдалося додати препарат')
      setSaving(false)
    }
  }

  const onEnter = (event: KeyboardEvent) => {
    if (event.key === 'Enter' && !(event.target instanceof HTMLTextAreaElement)) {
      event.preventDefault()
      save()
    }
  }

  return (
    <div className="drug-new" role="group" aria-labelledby={`${id}-title`} onKeyDown={onEnter}>
      <strong id={`${id}-title`}>Новий препарат у довіднику</strong>
      <label className="field">
        Назва
        <input maxLength={255} value={values.name} onChange={set('name')} />
      </label>
      <label className="field">
        Діюча речовина
        <input maxLength={255} value={values.active_substance} onChange={set('active_substance')} />
      </label>
      <label className="field">
        Допоміжні речовини
        <textarea rows={2} maxLength={5000} placeholder="Через кому" value={values.excipients} onChange={set('excipients')} />
      </label>
      <fieldset className="drug-groups">
        <legend>Групи алергенів</legend>
        {(Object.keys(api.ALLERGEN_GROUPS) as api.AllergenGroup[]).map((group) => (
          <label key={group} className="drug-check">
            <input
              type="checkbox"
              checked={groups.includes(group)}
              onChange={(event) => setGroups(event.target.checked ? [...groups, group] : groups.filter((item) => item !== group))}
            />
            <span>{api.ALLERGEN_GROUPS[group]}</span>
          </label>
        ))}
      </fieldset>
      <label className="field">
        Посилання на інструкцію
        <input inputMode="url" maxLength={500} placeholder="https://" value={values.instruction_url} onChange={set('instruction_url')} />
      </label>
      {error && <p className="small error" role="alert">{error}</p>}
      <div className="form-actions">
        <button type="button" className="btn btn-secondary" onClick={onCancel}>Скасувати</button>
        <button type="button" className="btn btn-primary" disabled={saving} onClick={save}>Зберегти в довідник</button>
      </div>
    </div>
  )
}
