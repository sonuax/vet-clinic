import { useState, type KeyboardEvent } from 'react'
import * as api from '../../api/clinic'
import { plural } from '../../pages/owner/schedule'

/** Застосований шаблон → призначення форми плану (без службових полів відповіді) */
export function toPrescriptions(applied: api.AppliedPlan): api.PrescriptionInput[] {
  return applied.prescriptions.map((item) => ({
    kind: item.kind,
    name: item.name,
    drug_id: item.drug_id,
    dosage: item.dosage,
    dose_mg_per_kg: item.dose_mg_per_kg === null ? null : Number(item.dose_mg_per_kg),
    place: item.place,
    on_missed: item.on_missed,
    interval_hours: item.interval_hours,
    duration_days: item.duration_days,
    first_dose_at: item.first_dose_at,
    unmarked_alert: item.unmarked_alert,
    unmarked_threshold: item.unmarked_threshold,
    ...(item.notes && { notes: item.notes }),
  }))
}

/** Спершу для послуги цього запису, потім загальні, потім решта */
const rank = (template: api.PlanTemplate, serviceId: number | null) =>
  serviceId !== null && template.service_id === serviceId ? 0 : template.service_id === null ? 1 : 2

/** «З шаблону»: список шаблонів плану; вибір лише заповнює форму, план не створюється. */
export function PlanTemplatePicker({ serviceId, disabled, hasItems, onPick }: { serviceId: number | null; disabled: boolean; hasItems: boolean; onPick: (id: number) => void }) {
  const [open, setOpen] = useState(false)
  const [templates, setTemplates] = useState<api.PlanTemplate[] | null>(null)
  const [error, setError] = useState('')
  const [asking, setAsking] = useState<api.PlanTemplate | null>(null)

  function toggle() {
    if (!open && templates === null) {
      api.fetchPlanTemplates().then(setTemplates).catch((err) => setError(err instanceof Error ? err.message : 'Не вдалося завантажити шаблони'))
    }
    setOpen(!open)
    setAsking(null)
  }

  function pick(template: api.PlanTemplate) {
    // наявні призначення шаблон замінює — спершу питаємо
    if (hasItems && asking?.id !== template.id) return setAsking(template)
    setOpen(false)
    setAsking(null)
    onPick(template.id)
  }

  const sorted = [...(templates ?? [])].sort((a, b) => rank(a, serviceId) - rank(b, serviceId))
  return (
    <div className="plan-templates">
      <button type="button" className="btn btn-secondary a-small" aria-expanded={open} disabled={disabled} onClick={toggle}>
        З шаблону
      </button>
      {open && (
        <div className="plan-template-list">
          {error && <p className="small error" role="alert">{error}</p>}
          {templates === null && !error && <p className="small muted">Завантаження…</p>}
          {templates?.length === 0 && <p className="small muted">Шаблонів плану ще немає. Збережіть план як шаблон кнопкою внизу форми.</p>}
          <ul>
            {sorted.map((template) => (
              <li key={template.id}>
                <button type="button" className="plan-template-option" onClick={() => pick(template)}>
                  <strong>{template.name}</strong>
                  <span className="small muted">
                    {template.service_name ?? 'для всіх послуг'} · {template.items.length} {plural(template.items.length, 'призначення', 'призначення', 'призначень')}
                  </span>
                </button>
                {asking?.id === template.id && (
                  <div className="early-visit small" role="alert">
                    <p>Замінити поточні призначення шаблоном «{template.name}»?</p>
                    <div className="form-actions">
                      <button type="button" className="btn btn-secondary a-small" autoFocus onClick={() => setAsking(null)}>Ні</button>
                      <button type="button" className="btn btn-primary a-small" onClick={() => pick(template)}>Замінити</button>
                    </div>
                  </div>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}

/** «Зберегти як шаблон» з доданих призначень: дата першої дози стає годиною й зсувом у днях (на бекенді). */
export function SavePlanTemplate({ items, title, serviceId }: { items: api.PrescriptionInput[]; title: string; serviceId: number | null }) {
  const [form, setForm] = useState<{ name: string; busy: boolean; error: string } | null>(null)
  const [notice, setNotice] = useState('')

  async function save() {
    if (!form) return
    const name = form.name.trim()
    if (!name) return setForm({ ...form, error: 'Вкажіть назву шаблону' })
    setForm({ ...form, busy: true, error: '' })
    try {
      const created = await api.createPlanTemplate({ name, title: title.trim() || name, service_id: serviceId, prescriptions: items })
      setForm(null)
      setNotice(`Шаблон «${created.name}» збережено`)
    } catch (err) {
      setForm({ ...form, busy: false, error: err instanceof Error ? err.message : 'Не вдалося зберегти шаблон' })
    }
  }

  const onEnter = (event: KeyboardEvent) => {
    if (event.key === 'Enter') {
      event.preventDefault()
      save()
    }
  }

  if (!form) {
    return (
      <div className="plan-template-save">
        <button
          type="button"
          className="text-button small"
          disabled={!items.length}
          title={items.length ? undefined : 'Спершу додайте призначення'}
          onClick={() => (setForm({ name: title.trim(), busy: false, error: '' }), setNotice(''))}
        >
          Зберегти як шаблон
        </button>
        {notice && <span className="small muted" role="status">{notice}</span>}
      </div>
    )
  }
  return (
    <div className="template-save" role="group" aria-label="Зберегти план як шаблон" onKeyDown={onEnter}>
      <label className="field">
        Назва шаблону
        <input autoFocus maxLength={255} value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value, error: '' })} />
      </label>
      <span className="small muted">
        Збережуться {items.length} {plural(items.length, 'призначення', 'призначення', 'призначень')}: замість дати — година першої дози й «сьогодні / завтра / через N днів».
      </span>
      {form.error && <p className="small error" role="alert">{form.error}</p>}
      <div className="form-actions">
        <button type="button" className="btn btn-secondary" onClick={() => setForm(null)}>Скасувати</button>
        <button type="button" className="btn btn-primary" disabled={form.busy} onClick={save}>Зберегти шаблон</button>
      </div>
    </div>
  )
}
