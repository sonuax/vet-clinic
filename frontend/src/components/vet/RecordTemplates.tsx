import { useEffect, useId, useState, type KeyboardEvent, type RefObject } from 'react'
import * as api from '../../api/clinic'

/** Поля форми «Завершити прийом», які заповнює шаблон: вага й дати — ні */
const LABELS: Record<api.TemplateField, string> = {
  complaints: 'Скарги',
  examination: 'Огляд',
  diagnosis: 'Діагноз',
  recommendations: 'Рекомендації',
  notes: 'Реакція',
  vaccine_name: 'Вакцина',
  vaccine_batch: 'Серія',
}
const FIELDS = Object.keys(LABELS) as api.TemplateField[]
type Field = HTMLInputElement | HTMLTextAreaElement

const label = (name: api.TemplateField, type: api.RecordType) =>
  name === 'diagnosis' && type === 'PROCEDURE' ? 'Результат або висновок' : LABELS[name]

function element(form: HTMLFormElement | null, name: string): Field | null {
  const found = form?.elements.namedItem(name)
  return found instanceof HTMLInputElement || found instanceof HTMLTextAreaElement ? found : null
}

/** Порожні поля заповнюються одразу; заповнені іншим текстом — лише після «Замінити». */
export function templateChanges(form: HTMLFormElement | null, fields: api.RecordTemplate['fields']) {
  const fill: [Field, string][] = []
  const replace: [Field, string, api.TemplateField][] = []
  for (const name of FIELDS) {
    const value = fields[name]
    const target = element(form, name)
    if (!value || !target) continue
    if (!target.value.trim()) fill.push([target, value])
    else if (target.value.trim() !== value.trim()) replace.push([target, value, name])
  }
  return { fill, replace }
}

interface Props {
  form: RefObject<HTMLFormElement | null>
  type: api.RecordType
  serviceId: number | null
  needsPlan: boolean
  onApply: (template: api.RecordTemplate) => void
}

/**
 * Чипи шаблонів висновку над полями «Завершити прийом» і «Зберегти як шаблон».
 * Питання «Замінити текст?» — у самій формі, як «Завершити зараз?» (не вікно браузера).
 */
export function RecordTemplates({ form, type, serviceId, needsPlan, onApply }: Props) {
  const id = useId()
  const [templates, setTemplates] = useState<api.RecordTemplate[]>([])
  const [ask, setAsk] = useState<{ template: api.RecordTemplate; replace: [Field, string, api.TemplateField][] } | null>(null)
  const [saving, setSaving] = useState<{ name: string; busy: boolean; error: string } | null>(null)
  const [notice, setNotice] = useState('')

  useEffect(() => {
    api.fetchRecordTemplates(serviceId).then(setTemplates).catch(() => setTemplates([]))
  }, [serviceId])

  function apply(template: api.RecordTemplate) {
    const { fill, replace } = templateChanges(form.current, template.fields)
    for (const [target, value] of fill) target.value = value
    onApply(template)
    setSaving(null)
    if (replace.length) {
      setAsk({ template, replace })
      setNotice('')
    } else {
      setAsk(null)
      setNotice(`Шаблон «${template.name}» застосовано`)
    }
  }

  function answer(replaceText: boolean) {
    if (!ask) return
    if (replaceText) for (const [target, value] of ask.replace) target.value = value
    setNotice(`Шаблон «${ask.template.name}» застосовано${replaceText ? '' : ', ваш текст залишено'}`)
    setAsk(null)
  }

  async function save() {
    if (!saving) return
    const name = saving.name.trim()
    if (!name) return setSaving({ ...saving, error: 'Вкажіть назву шаблону' })
    const fields: api.RecordTemplateInput['fields'] = {}
    for (const field of FIELDS) {
      const value = element(form.current, field)?.value.trim()
      if (value) fields[field] = value
    }
    setSaving({ ...saving, busy: true, error: '' })
    try {
      const created = await api.createRecordTemplate({
        name,
        service_id: serviceId,
        fields,
        needs_treatment_plan: type !== 'VACCINATION' && needsPlan,
      })
      setTemplates([...templates, created])
      setSaving(null)
      setNotice(`Шаблон «${created.name}» збережено`)
    } catch (err) {
      setSaving({ ...saving, busy: false, error: err instanceof Error ? err.message : 'Не вдалося зберегти шаблон' })
    }
  }

  // Enter у назві зберігає шаблон, а не надсилає форму запису
  const onEnter = (event: KeyboardEvent) => {
    if (event.key === 'Enter') {
      event.preventDefault()
      save()
    }
  }

  return (
    <div className="record-templates">
      <div className="record-templates-row">
        <span className="small muted" id={`${id}-title`}>Шаблони</span>
        {templates.length > 0 && (
          <div className="template-chips" role="group" aria-labelledby={`${id}-title`}>
            {templates.map((template) => (
              <button key={template.id} type="button" className="filter" title={template.service_name ?? 'Для всіх послуг'} onClick={() => apply(template)}>
                {template.name}
              </button>
            ))}
          </div>
        )}
        {!saving && (
          <button type="button" className="text-button small" onClick={() => (setSaving({ name: '', busy: false, error: '' }), setNotice(''))}>
            Зберегти як шаблон
          </button>
        )}
      </div>
      {ask && (
        <div className="early-visit" role="alert">
          <p>
            Замінити текст? Ці поля вже заповнені: {ask.replace.map(([, , name]) => label(name, type)).join(', ')}.
          </p>
          <div className="form-actions">
            <button type="button" className="btn btn-secondary" autoFocus onClick={() => answer(false)}>Залишити мій текст</button>
            <button type="button" className="btn btn-primary" onClick={() => answer(true)}>Замінити</button>
          </div>
        </div>
      )}
      {saving && (
        <div className="template-save" role="group" aria-label="Зберегти як шаблон" onKeyDown={onEnter}>
          <label className="field">
            Назва шаблону
            <input autoFocus maxLength={255} value={saving.name} onChange={(event) => setSaving({ ...saving, name: event.target.value, error: '' })} />
          </label>
          <span className="small muted">Збережуться поточні значення полів (без ваги й дат){type !== 'VACCINATION' && needsPlan ? ' і «Потрібен план лікування»' : ''}.</span>
          {saving.error && <p className="small error" role="alert">{saving.error}</p>}
          <div className="form-actions">
            <button type="button" className="btn btn-secondary" onClick={() => setSaving(null)}>Скасувати</button>
            <button type="button" className="btn btn-primary" disabled={saving.busy} onClick={save}>Зберегти шаблон</button>
          </div>
        </div>
      )}
      {notice && <p className="small muted" role="status">{notice}</p>}
    </div>
  )
}
