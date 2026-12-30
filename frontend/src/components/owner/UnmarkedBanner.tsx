import { Link } from 'react-router-dom'
import type { UnmarkedAlert } from '../../api/clinic'
import alertIcon from '../../assets/plan-alert.svg'
import { unmarkedBannerText } from '../vet/unmarkedRule'

/** Головна власника: серія невідмічених доз «вдома» досягла порогу з призначення. Зникає, щойно дози відмічено. */
export function UnmarkedBanner({ alerts }: { alerts: UnmarkedAlert[] }) {
  if (!alerts.length) return null
  return (
    <div className="unmarked-banners">
      {alerts.map((alert) => (
        <div key={alert.prescription_id} className="unmarked-banner" role="status">
          <img src={alertIcon} alt="" />
          <span className="row-body">
            <strong>{unmarkedBannerText(alert)}</strong>
            <span className="small">Лікар бачить ваші відмітки — від них залежить оцінка лікування.</span>
          </span>
          <Link className="btn btn-secondary" to={`/owner/pets/${alert.pet_id}#course-${alert.plan_id}`}>Відмітити</Link>
        </div>
      ))}
    </div>
  )
}
