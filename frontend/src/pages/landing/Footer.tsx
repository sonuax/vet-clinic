import { Link } from 'react-router-dom'

/** Підвал лендингу й сторінок /privacy, /reset-password; рік — за датою відкриття сторінки */
export function Footer() {
  return (
    <footer className="l-footer">
      <span>© {new Date().getFullYear()} VetConnect · ветеринарна клініка</span>
      <Link to="/privacy">Політика конфіденційності</Link>
    </footer>
  )
}
