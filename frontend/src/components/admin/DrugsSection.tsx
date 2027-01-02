import { useCallback, useEffect, useId, useState, type FormEvent } from 'react'
import * as api from '../../api/admin'
import { ApiError } from '../../api/client'
import { ALLERGEN_GROUPS, type AllergenGroup, type Drug } from '../../api/clinic'
import { Drawer } from './Drawer'
import { SortHeader, type SortColumn } from './SortHeader'
import { sortRows, type Sort } from './sorting'
import { groupsLabel } from '../vet/DrugPicker'
import { plural } from '../../pages/owner/schedule'

const COLUMNS = { '--cols': 'minmax(0,1.6fr) minmax(0,1.4fr) minmax(0,1.2fr) minmax(0,1fr) 140px 140px 230px' } as React.CSSProperties
type Key = 'name' | 'substance' | 'groups' | 'author' | 'verified' | 'status'
const SORT_COLUMNS: SortColumn<Key>[] = [
  { key: 'name', label: 'Назва' },
  { key: 'substance', label: 'Діюча речовина' },
  { key: 'groups', label: 'Групи алергенів' },
  { key: 'author', label: 'Автор' },
  { key: 'verified', label: 'Перевірено' },
  { key: 'status', label: 'Статус' },
  { label: '' },
]
const statusLabel = (drug: Drug) => (drug.is_active ? 'Активний' : 'Деактивований')
/** довідник невеликий і приходить увесь, тож сортуємо на клієнті */
const sortValue = (drug: Drug, key: Key) =>
  key === 'name' ? drug.name
    : key === 'substance' ? drug.active_substance
      : key === 'groups' ? groupsLabel(drug.allergen_groups)
        : key === 'author' ? drug.created_by_name
          : key === 'verified' ? (drug.verified ? 'так' : 'ні')
            : statusLabel(drug)

/** «Довідники» → «Препарати»: склад і групи алергенів для плану лікування; деактивація замість видалення. */
export function DrugsSection() {
  const [items, setItems] = useState<Drug[] | null>(null)
  const [error, setError] = useState('')
  // 'new' — порожня форма «Додати препарат»
  const [editing, setEditing] = useState<Drug | 'new' | null>(null)
  const [review, setReview] = useState(false)
  const [busy, setBusy] = useState<number | null>(null)
  const [sort, setSort] = useState<Sort<Key> | null>(null)

  const load = useCallback(
    () =>
      api
        .fetchAllDrugs()
        .then((list) => (setItems(list), setError('')))
        .catch((err) => setError(err.message)),
    [],
  )
  useEffect(() => {
    load()
  }, [load])

  async function change(drug: Drug, data: { is_active?: boolean; verified?: boolean }) {
    setBusy(drug.id)
    setError('')
    try {
      await api.updateDrug(drug.id, data)
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Не вдалося змінити препарат')
    } finally {
      setBusy(null)
    }
  }

  if (!items) return <p className={error ? 'error' : 'muted'}>{error || 'Завантаження…'}</p>
  const active = items.filter((item) => item.is_active).length
  const unverified = items.filter((item) => !item.verified).length
  const shown = review ? items.filter((item) => !item.verified) : items

  return (
    <section className="column" aria-labelledby="drugs-title">
      <div className="block-head">
        <h2 className="block-title" id="drugs-title">Препарати</h2>
        <button className="btn btn-primary" onClick={() => setEditing('new')}>Додати препарат</button>
      </div>
      <p className="muted small">
        {active} {plural(active, 'активний', 'активні', 'активних')} із {items.length}. Лікарі додають препарати з форми плану лікування.
        Деактивований препарат зникає з пошуку, але лишається в уже створених призначеннях.
        Склад препарату, доданого лікарем, позначено «не перевірено», доки ви його не підтвердите.
      </p>
      <div className="filter-row" role="group" aria-label="Перевірка складу">
        <button className="filter" aria-pressed={!review} onClick={() => setReview(false)}>Усі</button>
        <button className="filter" aria-pressed={review} onClick={() => setReview(true)}>Потребують перевірки · {unverified}</button>
      </div>
      {error && <p className="small error" role="alert">{error}</p>}
      <div>
        <SortHeader columns={SORT_COLUMNS} sort={sort} onSort={setSort} style={COLUMNS} />
        <ul className="lined">
          {review && shown.length === 0 && <li className="muted small">Усі препарати перевірено.</li>}
          {sortRows(shown, sort, sortValue).map((drug) => (
            <li key={drug.id} className={drug.is_active ? undefined : 'a-off'}>
              <div className="a-row" style={COLUMNS}>
                <strong>{drug.name}</strong>
                <span className="small" data-label="Діюча речовина">{drug.active_substance}</span>
                <span className="small" data-label="Групи алергенів">{groupsLabel(drug.allergen_groups) || '—'}</span>
                <span className="small" data-label="Автор">{drug.created_by_name}</span>
                <span className="a-verified" data-label="Перевірено">
                  {drug.verified ? (
                    <span className="small">Так</span>
                  ) : (
                    <>
                      <span className="status-tag st-UNVERIFIED">Не перевірено</span>
                      <button
                        className="btn btn-secondary a-small"
                        disabled={busy === drug.id}
                        aria-label={`Підтвердити склад: ${drug.name}`}
                        onClick={() => change(drug, { verified: true })}
                      >
                        Підтвердити
                      </button>
                    </>
                  )}
                </span>
                <span className="a-tags">
                  <span className={`status-tag ${drug.is_active ? 'st-COMPLETED' : 'st-CANCELLED'}`}>{statusLabel(drug)}</span>
                </span>
                <span className="a-actions">
                  <button className="btn btn-secondary a-small" onClick={() => setEditing(drug)}>Змінити</button>
                  <button className="btn btn-secondary a-small" disabled={busy === drug.id} onClick={() => change(drug, { is_active: !drug.is_active })}>
                    {drug.is_active ? 'Деактивувати' : 'Активувати'}
                  </button>
                </span>
              </div>
            </li>
          ))}
        </ul>
      </div>
      {editing && (
        <Drawer title={editing === 'new' ? 'Додати препарат' : 'Змінити препарат'} onClose={() => setEditing(null)}>
          {(close) => <DrugForm drug={editing === 'new' ? null : editing} close={close} onSaved={load} />}
        </Drawer>
      )}
    </section>
  )
}

/** drug = null — новий препарат (POST, від адміністратора одразу перевірений) */
function DrugForm({ drug, close, onSaved }: { drug: Drug | null; close: () => void; onSaved: () => void }) {
  const id = useId()
  const [error, setError] = useState('')
  // дубль назви (409) — біля поля «Назва»
  const [nameError, setNameError] = useState('')
  const [saving, setSaving] = useState(false)

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const text = (key: string) => String(form.get(key) ?? '').trim()
    const data = {
      name: text('name'),
      active_substance: text('active_substance'),
      excipients: text('excipients') || null,
      allergen_groups: form.getAll('groups').map(String) as AllergenGroup[],
      instruction_url: text('instruction_url') || null,
    }
    setSaving(true)
    setError('')
    setNameError('')
    try {
      await (drug ? api.updateDrug(drug.id, data) : api.createDrug(data))
      onSaved()
      close()
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) setNameError(err.message)
      else setError(err instanceof Error ? err.message : 'Не вдалося зберегти препарат')
      setSaving(false)
    }
  }

  return (
    <form className="column" onSubmit={submit}>
      <label className="field">
        Назва
        <input
          name="name"
          required
          maxLength={255}
          pattern=".*\S.*"
          defaultValue={drug?.name}
          aria-invalid={nameError ? true : undefined}
          aria-describedby={nameError ? `${id}-name-error` : undefined}
          onChange={() => setNameError('')}
        />
        {nameError && <span className="small error" id={`${id}-name-error`} role="alert">{nameError}</span>}
      </label>
      <label className="field">
        Діюча речовина
        <input name="active_substance" required maxLength={255} pattern=".*\S.*" defaultValue={drug?.active_substance} />
      </label>
      <label className="field">
        Допоміжні речовини
        <textarea name="excipients" rows={3} maxLength={5000} placeholder="Через кому" defaultValue={drug?.excipients ?? ''} />
      </label>
      <fieldset className="a-group">
        <legend>Групи алергенів</legend>
        {(Object.keys(ALLERGEN_GROUPS) as AllergenGroup[]).map((group) => (
          <label key={group} className="a-check">
            <input name="groups" type="checkbox" value={group} defaultChecked={drug?.allergen_groups.includes(group)} />
            <span>{ALLERGEN_GROUPS[group]}</span>
          </label>
        ))}
      </fieldset>
      <label className="field">
        Посилання на інструкцію
        <input name="instruction_url" type="url" maxLength={500} pattern="https?://\S+" placeholder="https://" defaultValue={drug?.instruction_url ?? ''} />
      </label>
      {error && <p className="small error" role="alert">{error}</p>}
      <div className="form-actions">
        <button type="button" className="btn btn-secondary" onClick={close}>Скасувати</button>
        <button className="btn btn-primary" disabled={saving}>Зберегти</button>
      </div>
    </form>
  )
}
