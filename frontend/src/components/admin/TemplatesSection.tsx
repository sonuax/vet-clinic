import { useCallback, useEffect, useState } from 'react'
import * as api from '../../api/admin'
import { MISSED, type PlanTemplate, type RecordTemplate, type TemplateField } from '../../api/clinic'
import { durationLabel, intervalLabel, number, plural } from '../../pages/owner/schedule'
import { Drawer } from './Drawer'
import { SortHeader, type SortColumn } from './SortHeader'
import { sortRows, type Sort } from './sorting'

const COLUMNS = { '--cols': 'minmax(0,1.6fr) 110px minmax(0,1.2fr) minmax(0,1fr) 120px 250px' } as React.CSSProperties
type Key = 'name' | 'kind' | 'service' | 'author' | 'status'
const SORT_COLUMNS: SortColumn<Key>[] = [
  { key: 'name', label: 'Назва' },
  { key: 'kind', label: 'Тип' },
  { key: 'service', label: 'Послуга' },
  { key: 'author', label: 'Автор' },
  { key: 'status', label: 'Статус' },
  { label: '' },
]
const FIELD_LABELS: Record<TemplateField, string> = {
  complaints: 'Скарги', examination: 'Огляд', diagnosis: 'Діагноз або висновок', recommendations: 'Рекомендації',
  notes: 'Примітки', vaccine_name: 'Вакцина', vaccine_batch: 'Серія',
}
const PLACES = { HOME: 'вдома', CLINIC: 'у клініці' }
const DAY = ['сьогодні', 'завтра']

type Row = { kind: 'record'; template: RecordTemplate } | { kind: 'plan'; template: PlanTemplate }
const KIND_LABEL = { record: 'Висновок', plan: 'План' }
const statusLabel = (row: Row) => (row.template.is_active ? 'Активний' : 'Деактивований')
const sortValue = (row: Row, key: Key) =>
  key === 'name' ? row.template.name
    : key === 'kind' ? KIND_LABEL[row.kind]
      : key === 'service' ? row.template.service_name ?? ''
        : key === 'author' ? row.template.created_by_name
          : statusLabel(row)

/** «Довідники» → «Шаблони»: шаблони висновку й плану від лікарів — перегляд і деактивація. */
export function TemplatesSection() {
  const [rows, setRows] = useState<Row[] | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState<string | null>(null)
  const [sort, setSort] = useState<Sort<Key> | null>(null)
  const [viewing, setViewing] = useState<Row | null>(null)

  const load = useCallback(
    () =>
      Promise.all([api.fetchAllRecordTemplates(), api.fetchAllPlanTemplates()])
        .then(([records, plans]) => {
          setRows([
            ...records.map((template): Row => ({ kind: 'record', template })),
            ...plans.map((template): Row => ({ kind: 'plan', template })),
          ])
          setError('')
        })
        .catch((err) => setError(err.message)),
    [],
  )
  useEffect(() => {
    load()
  }, [load])

  async function toggle(row: Row) {
    const key = `${row.kind}${row.template.id}`
    setBusy(key)
    setError('')
    try {
      const change = { is_active: !row.template.is_active }
      await (row.kind === 'record' ? api.updateRecordTemplate(row.template.id, change) : api.updatePlanTemplate(row.template.id, change))
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Не вдалося змінити шаблон')
    } finally {
      setBusy(null)
    }
  }

  return (
    <section className="column" aria-labelledby="templates-title">
      <h2 className="block-title" id="templates-title">Шаблони</h2>
      <p className="muted small">
        Шаблони висновку прийому й плану лікування створюють лікарі з форм «Завершити прийом» і «Новий план лікування»; вони спільні для всіх лікарів.
        Деактивований шаблон більше не пропонується, але вже заповнені записи й плани не змінюються.
      </p>
      {error && <p className="small error" role="alert">{error}</p>}
      {!rows ? (
        <p className="muted">{error ? '' : 'Завантаження…'}</p>
      ) : rows.length === 0 ? (
        <p className="muted">Шаблонів ще немає.</p>
      ) : (
        <div>
          <SortHeader columns={SORT_COLUMNS} sort={sort} onSort={setSort} style={COLUMNS} />
          <ul className="lined">
            {sortRows(rows, sort, sortValue).map((row) => (
              <li key={`${row.kind}${row.template.id}`} className={row.template.is_active ? undefined : 'a-off'}>
                <div className="a-row" style={COLUMNS}>
                  <strong>{row.template.name}</strong>
                  <span className="small" data-label="Тип">{KIND_LABEL[row.kind]}</span>
                  <span className="small" data-label="Послуга">{row.template.service_name ?? 'для всіх послуг'}</span>
                  <span className="small" data-label="Автор">{row.template.created_by_name}</span>
                  <span className="a-tags">
                    <span className={`status-tag ${row.template.is_active ? 'st-COMPLETED' : 'st-CANCELLED'}`}>{statusLabel(row)}</span>
                  </span>
                  <span className="a-actions">
                    <button className="btn btn-secondary a-small" onClick={() => setViewing(row)}>Переглянути</button>
                    <button className="btn btn-secondary a-small" disabled={busy === `${row.kind}${row.template.id}`} onClick={() => toggle(row)}>
                      {row.template.is_active ? 'Деактивувати' : 'Активувати'}
                    </button>
                  </span>
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}
      {viewing && (
        <Drawer title={`${KIND_LABEL[viewing.kind]}: ${viewing.template.name}`} onClose={() => setViewing(null)}>
          {viewing.kind === 'record' ? <RecordTemplateView template={viewing.template} /> : <PlanTemplateView template={viewing.template} />}
        </Drawer>
      )}
    </section>
  )
}

function RecordTemplateView({ template }: { template: RecordTemplate }) {
  return (
    <dl className="template-view">
      {(Object.keys(FIELD_LABELS) as TemplateField[]).filter((name) => template.fields[name]).map((name) => (
        <div key={name}>
          <dt>{FIELD_LABELS[name]}</dt>
          <dd>{template.fields[name]}</dd>
        </div>
      ))}
      <div>
        <dt>Подальші дії</dt>
        <dd>
          {template.needs_treatment_plan ? 'Потрібен план лікування' : 'План лікування не потрібен'}
          {template.plan_template_name && ` · шаблон плану «${template.plan_template_name}»`}
        </dd>
      </div>
      <div>
        <dt>Автор</dt>
        <dd>{template.created_by_name} · {template.service_name ?? 'для всіх послуг'}</dd>
      </div>
    </dl>
  )
}

function PlanTemplateView({ template }: { template: PlanTemplate }) {
  return (
    <div className="column">
      <p><strong>Назва плану:</strong> {template.title}</p>
      <ul className="lined">
        {template.items.map((item) => {
          const dose = item.dose_mg_per_kg ? `${number(item.dose_mg_per_kg)} мг/кг` : item.dosage
          const every = item.interval_hours && item.duration_days ? `${intervalLabel(item.interval_hours)} · ${durationLabel(item.duration_days)}` : 'одноразово'
          const first = `${DAY[item.first_dose_day_offset] ?? `через ${item.first_dose_day_offset} ${plural(item.first_dose_day_offset, 'день', 'дні', 'днів')}`} о ${item.first_dose_time.slice(0, 5)}`
          return (
            <li key={item.position} className="small">
              <strong>{item.name}</strong>
              <br />
              <span className="muted">
                {[dose, PLACES[item.place], every, `перша доза ${first}`, item.on_missed === 'APPEND' && `пропущене — ${MISSED.APPEND}`, item.unmarked_alert && item.place === 'HOME' && `нагадати після ${item.unmarked_threshold} невідмічених`].filter(Boolean).join(' · ')}
              </span>
            </li>
          )
        })}
      </ul>
      <p className="small muted">Автор: {template.created_by_name} · {template.service_name ?? 'для всіх послуг'}</p>
    </div>
  )
}
