import { Link } from 'react-router-dom'
import { CABINET } from '../../components/next'

/** Підвал лендингу й сторінки /privacy */
export function Footer() {
  return (
    <footer className="l-footer">
      <span>© 2027 VetConnect · ветеринарна клініка</span>
      <span>
        <Link to="/privacy">Політика конфіденційності</Link> · <Link to={CABINET}>Для лікарів — вхід у той самий кабінет</Link>
      </span>
    </footer>
  )
}
