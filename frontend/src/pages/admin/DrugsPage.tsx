import { useCallback, useEffect, useState, type FormEvent } from 'react'
import * as api from '../../api/admin'
import { ALLERGEN_GROUPS, type AllergenGroup, type Drug } from '../../api/clinic'
import { Drawer } from '../../components/admin/Drawer'
import { SortHeader, type SortColumn } from '../../components/admin/SortHeader'
import { sortRows, type Sort } from '../../components/admin/sorting'
import { groupsLabel } from '../../components/vet/DrugPicker'
import '../../styles/admin.css'
import '../../styles/owner.css'
import '../../styles/pages.css'
import { plural } from '../owner/schedule'

const COLUMNS = { '--cols': 'minmax(0,1.6fr) minmax(0,1.4fr) minmax(0,1.2fr) minmax(0,1fr) 110px 230px' } as React.CSSProperties
type Key = 'name' | 'substance' | 'groups' | 'author' | 'status'
const SORT_COLUMNS: SortColumn<Key>[] = [
  { key: 'name', label: 'Назва' },
  { key: 'substance', label: 'Діюча речовина' },
  { key: 'groups', label: 'Групи алергенів' },
  { key: 'author', label: 'Автор' },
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
          : statusLabel(drug)

/** «Препарати»: довідник для плану лікування — склад, групи алергенів; деактивація замість видалення. */
export default function DrugsPage() {
  const [items, setItems] = useState<Drug[] | null>(null)
  const [error, setError] = useState('')
  const [editing, setEditing] = useState<Drug | null>(null)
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

  async function toggle(drug: Drug) {
    setBusy(drug.id)
    setError('')
    try {
      await api.updateDrug(drug.id, { is_active: !drug.is_active })
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Не вдалося змінити препарат')
    } finally {
      setBusy(null)
    }
  }

  if (!items) return <p className={error ? 'error' : 'muted'}>{error || 'Завантаження…'}</p>
  const active = items.filter((item) => item.is_active).length

  return (
    <div className="page">
      <div className="block-head">
        <h1 className="display page-title">Препарати</h1>
      </div>
      <p className="muted">
        {active} {plural(active, 'активний', 'активні', 'активних')} із {items.length}. Лікарі додають препарати з форми плану лікування.
        Деактивований препарат зникає з пошуку, але лишається в уже створених призначеннях.
      </p>
      {error && <p className="small error" role="alert">{error}</p>}
      <div>
        <SortHeader columns={SORT_COLUMNS} sort={sort} onSort={setSort} style={COLUMNS} />
        <ul className="lined">
          {sortRows(items, sort, sortValue).map((drug) => (
            <li key={drug.id} className={drug.is_active ? undefined : 'a-off'}>
              <div className="a-row" style={COLUMNS}>
                <strong>{drug.name}</strong>
                <span className="small" data-label="Діюча речовина">{drug.active_substance}</span>
                <span className="small" data-label="Групи алергенів">{groupsLabel(drug.allergen_groups) || '—'}</span>
                <span className="small" data-label="Автор">{drug.created_by_name}</span>
                <span className="a-tags">
                  <span className={`status-tag ${drug.is_active ? 'st-COMPLETED' : 'st-CANCELLED'}`}>{statusLabel(drug)}</span>
                </span>
                <span className="a-actions">
                  <button className="btn btn-secondary a-small" onClick={() => setEditing(drug)}>Змінити</button>
                  <button className="btn btn-secondary a-small" disabled={busy === drug.id} onClick={() => toggle(drug)}>
                    {drug.is_active ? 'Деактивувати' : 'Активувати'}
                  </button>
                </span>
              </div>
            </li>
          ))}
        </ul>
      </div>
      {editing && (
        <Drawer title="Змінити препарат" onClose={() => setEditing(null)}>
          {(close) => <DrugForm drug={editing} close={close} onSaved={load} />}
        </Drawer>
      )}
    </div>
  )
}

function DrugForm({ drug, close, onSaved }: { drug: Drug; close: () => void; onSaved: () => void }) {
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const text = (key: string) => String(form.get(key) ?? '').trim()
    setSaving(true)
    setError('')
    try {
      await api.updateDrug(drug.id, {
        name: text('name'),
        active_substance: text('active_substance'),
        excipients: text('excipients') || null,
        allergen_groups: form.getAll('groups').map(String) as AllergenGroup[],
        instruction_url: text('instruction_url') || null,
      })
      onSaved()
      close()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Не вдалося зберегти препарат')
      setSaving(false)
    }
  }

  return (
    <form className="column" onSubmit={submit}>
      <label className="field">
        Назва
        <input name="name" required maxLength={255} pattern=".*\S.*" defaultValue={drug.name} />
      </label>
      <label className="field">
        Діюча речовина
        <input name="active_substance" required maxLength={255} pattern=".*\S.*" defaultValue={drug.active_substance} />
      </label>
      <label className="field">
        Допоміжні речовини
        <textarea name="excipients" rows={3} maxLength={5000} placeholder="Через кому" defaultValue={drug.excipients ?? ''} />
      </label>
      <fieldset className="a-group">
        <legend>Групи алергенів</legend>
        {(Object.keys(ALLERGEN_GROUPS) as AllergenGroup[]).map((group) => (
          <label key={group} className="a-check">
            <input name="groups" type="checkbox" value={group} defaultChecked={drug.allergen_groups.includes(group)} />
            <span>{ALLERGEN_GROUPS[group]}</span>
          </label>
        ))}
      </fieldset>
      <label className="field">
        Посилання на інструкцію
        <input name="instruction_url" type="url" maxLength={500} pattern="https?://\S+" placeholder="https://" defaultValue={drug.instruction_url ?? ''} />
      </label>
      {error && <p className="small error" role="alert">{error}</p>}
      <div className="form-actions">
        <button type="button" className="btn btn-secondary" onClick={close}>Скасувати</button>
        <button className="btn btn-primary" disabled={saving}>Зберегти</button>
      </div>
    </form>
  )
}
