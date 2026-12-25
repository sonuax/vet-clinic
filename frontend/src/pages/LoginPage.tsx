import { useState } from 'react'
import { Link, Navigate, useLocation, useSearchParams } from 'react-router-dom'
import chipBell from '../assets/chip-bell.svg'
import chipCalendar from '../assets/chip-calendar.svg'
import chipPill from '../assets/chip-pill.svg'
import dog from '../assets/pet-dog.png'
import photo from '../assets/photo-cat-dog.webp'
import { LoginForm } from '../components/LoginForm'
import { Logo } from '../components/Logo'
import { afterLogin, nextPath } from '../components/next'
import { useAuth } from '../context/AuthContext'
import '../styles/layout.css'
import '../styles/login.css'

/** `?mode=register` відкриває реєстрацію, `?next=` (або сторінка, з якої перенаправило) — куди повернути після входу */
export default function LoginPage() {
  const { user, loading } = useAuth()
  const [params] = useSearchParams()
  const [registering, setRegistering] = useState(params.get('mode') === 'register')
  const from = (useLocation().state as { from?: string } | null)?.from

  if (loading) return <p className="center">Завантаження…</p>
  if (user) return <Navigate to={afterLogin(user.role, nextPath(params) ?? from)} replace />

  return (
    <main className="login">
      <div className="login-block">
        <div className="login-photo">
          <img src={photo} alt="Руде кошеня та цуценя" />
          <div className="login-fade" />
        </div>

        <div className="login-intro">
          <Link to="/" aria-label="VetConnect: на головну"><Logo /></Link>
          <h1 className="display">
            Турбота
            <br />
            про хвостатих
            <br />
            без клопотів
          </h1>
          <p className="lead">Записи до лікаря, графік лікування й нагадування про ліки та щеплення — в одному місці.</p>
          <ul className="login-chips">
            <li>
              <img src={chipCalendar} alt="" />
              Запис онлайн 24/7
            </li>
            <li>
              <img src={chipPill} alt="" />
              Графік лікування
            </li>
            <li>
              <img src={chipBell} alt="" />
              Нагадування про ліки
            </li>
          </ul>
        </div>

        <LoginForm
          registering={registering}
          className="appear"
          footer={
            <>
              <div className="login-switch">
                <img src={dog} alt="" />
                <div>
                  <strong>{registering ? 'Вже з нами?' : 'Вперше тут?'}</strong>
                  <span className="small">{registering ? 'тоді просто увійдіть' : 'за 1 хвилину'}</span>
                </div>
                <button type="button" className="btn btn-accent" onClick={() => setRegistering(!registering)}>
                  {registering ? 'Вхід' : 'Реєстрація'}
                </button>
              </div>
              <p className="small muted">Демо: owner@ / vet@ / admin@example.com</p>
            </>
          }
        >
          <h2 className="display">{registering ? 'Реєстрація' : 'Вітаємо знову!'}</h2>
          <p className="small muted">
            {registering
              ? 'Створіть кабінет власника, щоб записувати улюбленців на прийом'
              : 'Увійдіть, щоб керувати записами та лікуванням ваших улюбленців'}
          </p>
        </LoginForm>
      </div>
    </main>
  )
}
