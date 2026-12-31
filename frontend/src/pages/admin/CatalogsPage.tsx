import { useSearchParams } from 'react-router-dom'
import { DrugsSection } from '../../components/admin/DrugsSection'
import { TemplatesSection } from '../../components/admin/TemplatesSection'
import '../../styles/admin.css'
import '../../styles/owner.css'
import '../../styles/pages.css'

const VIEWS = { drugs: 'Препарати', templates: 'Шаблони' } as const
type View = keyof typeof VIEWS

/**
 * «Довідники»: препарати й шаблони висновку та плану. Обидва створюють лікарі з форм,
 * адміністратор переглядає, редагує препарати й деактивує. Вибір — у `?view=`, щоб посилання вело на потрібний.
 */
export default function CatalogsPage() {
  const [params, setParams] = useSearchParams()
  const view: View = params.get('view') === 'templates' ? 'templates' : 'drugs'

  return (
    <div className="page">
      <div className="block-head">
        <h1 className="display page-title">Довідники</h1>
      </div>
      <div className="filter-row catalog-switch" role="group" aria-label="Довідник">
        {(Object.keys(VIEWS) as View[]).map((value) => (
          <button
            key={value}
            type="button"
            className="filter"
            aria-pressed={view === value}
            onClick={() => setParams(value === 'drugs' ? {} : { view: value }, { replace: true })}
          >
            {VIEWS[value]}
          </button>
        ))}
      </div>
      {view === 'drugs' ? <DrugsSection /> : <TemplatesSection />}
    </div>
  )
}
