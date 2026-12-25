import { useEffect, useLayoutEffect, useState, type ReactNode } from 'react'
import { Link, Navigate } from 'react-router-dom'
import { fetchAbout, type ClinicAbout } from '../../api/clinic'
import cabCheck from '../../assets/landing/cab-check.svg'
import conBell from '../../assets/landing/con-bell.svg'
import conClock from '../../assets/landing/con-clock.svg'
import conHome from '../../assets/landing/con-home.svg'
import conPaw from '../../assets/landing/con-paw.svg'
import demoCheck from '../../assets/landing/demo-check.svg'
import demoClock from '../../assets/landing/demo-clock.svg'
import demoSteth from '../../assets/landing/demo-steth.svg'
import heroCalendar from '../../assets/landing/hero-calendar.svg'
import heroDot from '../../assets/landing/hero-dot.svg'
import heroSend from '../../assets/landing/hero-send.svg'
import ownCheck from '../../assets/landing/own-check.svg'
import ownClipboard from '../../assets/landing/own-clipboard.svg'
import ownPill from '../../assets/landing/own-pill.svg'
import ownSyringe from '../../assets/landing/own-syringe.svg'
import srvCalendar from '../../assets/landing/srv-calendar.svg'
import srvCheck from '../../assets/landing/srv-check.svg'
import srvChevron from '../../assets/landing/srv-chevron.svg'
import srvClipboard from '../../assets/landing/srv-clipboard.svg'
import srvHeart from '../../assets/landing/srv-heart.svg'
import srvPaw from '../../assets/landing/srv-paw.svg'
import srvSearch from '../../assets/landing/srv-search.svg'
import srvSteth from '../../assets/landing/srv-steth.svg'
import srvSyringe from '../../assets/landing/srv-syringe.svg'
import stepBell from '../../assets/landing/step-bell.svg'
import stepCalendar from '../../assets/landing/step-calendar.svg'
import stepPaw from '../../assets/landing/step-paw.svg'
import cat from '../../assets/pet-cat.png'
import dog from '../../assets/pet-dog.png'
import photo from '../../assets/photo-cat-dog.webp'
import { ADDRESS, EMAIL, HOURS, inServiceOrder, MAP_URL, PHONE, PHONE_HREF } from '../../components/clinicInfo'
import { LoginForm } from '../../components/LoginForm'
import { Logo } from '../../components/Logo'
import { bookingLogin } from '../../components/next'
import { HOME_BY_ROLE } from '../../components/roles'
import { useAuth } from '../../context/AuthContext'
import '../../styles/landing.css'
import '../../styles/layout.css'
import { addDays, dayKey, initials, longDate, plural, price, timeLabel } from '../owner/schedule'

const REGISTER = '/login?mode=register'
const ANCHORS = [
  ['#steps', 'Як це працює'],
  ['#services', 'Послуги й ціни'],
  ['#vets', 'Лікарі'],
  ['#contacts', 'Контакти'],
]
const SPECIES: Record<string, string> = { кіт: 'коти', собака: 'собаки', птах: 'птахи', гризун: 'гризуни', інше: 'інші' }

const SERVICE_ICONS: [RegExp, string][] = [
  [/захвор/i, srvHeart],
  [/вакцин|щеплен/i, srvSyringe],
  [/аналіз/i, srvClipboard],
  [/узд|рентген|діагност/i, srvSearch],
  [/зуб|стомат/i, srvCheck],
  [/паразит|грумінг|стрижк/i, srvPaw],
]
const serviceIcon = (name: string) => SERVICE_ICONS.find(([pattern]) => pattern.test(name))?.[1] ?? srvSteth

/** «приймаємо сьогодні до 18:00» або «наступний прийом: завтра з 9:00» */
function openingLabel({ open_until, opens_at }: ClinicAbout) {
  const clock = (iso: string) => timeLabel(new Date(iso)).replace(/^0/, '')
  if (open_until) return `приймаємо сьогодні до ${clock(open_until)}`
  if (!opens_at) return HOURS
  const [day, today] = [dayKey(new Date(opens_at)), dayKey(new Date())]
  const when = day === today ? 'сьогодні' : day === addDays(today, 1) ? 'завтра' : longDate(new Date(opens_at))
  return `наступний прийом: ${when} з ${clock(opens_at)}`
}

/** «Профілактичний огляд, вакцинація, УЗД»: з малої літери всі, крім першої та абревіатур */
const listNames = (names: string[]) =>
  names.map((name, index) => (index && name[1] !== name[1]?.toUpperCase() ? name[0].toLowerCase() + name.slice(1) : name)).join(', ')

/** Публічна сторінка клініки (макет «Лендинг клініки»). Користувача з сесією одразу веде в його кабінет. */
export default function LandingPage() {
  const { user, loading } = useAuth()
  if (loading) return <p className="center">Завантаження…</p>
  if (user) return <Navigate to={HOME_BY_ROLE[user.role]} replace />
  return <Landing />
}

function Landing() {
  const [about, setAbout] = useState<ClinicAbout | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    fetchAbout().then(setAbout).catch(() => setFailed(true))
  }, [])

  // наступна сторінка відкривається згори, а не там, де гортали лендинг
  useLayoutEffect(() => () => window.scrollTo({ top: 0, behavior: 'instant' }), [])

  return (
    <div className="landing">
      <Header />
      <main>
        <Hero about={about} />
        <Steps />
        <Owners />
        <Services about={about} failed={failed} />
        <Vets about={about} failed={failed} />
        <Cabinet />
        <Contacts />
      </main>
      <footer className="l-footer">
        <span>© 2027 VetConnect · ветеринарна клініка</span>
        <span>
          Політика конфіденційності · <Link to="/login">Для лікарів — вхід у той самий кабінет</Link>
        </span>
      </footer>
    </div>
  )
}

function Header() {
  const [scrolled, setScrolled] = useState(false)
  const [open, setOpen] = useState(false)

  useEffect(() => {
    const update = () => setScrolled(window.scrollY > 8)
    update()
    window.addEventListener('scroll', update, { passive: true })
    return () => window.removeEventListener('scroll', update)
  }, [])

  useEffect(() => {
    if (!open) return
    const close = (event: KeyboardEvent) => event.key === 'Escape' && setOpen(false)
    window.addEventListener('keydown', close)
    return () => window.removeEventListener('keydown', close)
  }, [open])

  return (
    <header className={`l-header${scrolled || open ? ' solid' : ''}`}>
      <a href="#top" className="l-logo" aria-label="VetConnect: на початок сторінки"><Logo accent /></a>
      <nav id="landing-menu" className={open ? 'l-nav open' : 'l-nav'} aria-label="Розділи сторінки">
        {ANCHORS.map(([href, label]) => (
          <a key={href} href={href} onClick={() => setOpen(false)}>{label}</a>
        ))}
        <a className="only-menu" href={PHONE_HREF}>{PHONE}</a>
        <Link className="only-menu only-phone" to="/login">Увійти</Link>
      </nav>
      <a className="l-phone" href={PHONE_HREF}>{PHONE}</a>
      <a className="l-round l-call" href={PHONE_HREF} aria-label={`Зателефонувати: ${PHONE}`}>
        <svg viewBox="0 0 24 24" aria-hidden>
          <path d="M7 3.5h2.6l1.5 4-2 1.6a12 12 0 0 0 5.8 5.8l1.6-2 4 1.5V17a3 3 0 0 1-3.2 3A15.8 15.8 0 0 1 4 6.7A3 3 0 0 1 7 3.5Z" />
        </svg>
      </a>
      <Link className="btn l-outline l-enter" to="/login">Увійти</Link>
      <Link className="btn btn-accent" to={bookingLogin()}>Записатися</Link>
      <button type="button" className="l-round l-menu" aria-expanded={open} aria-controls="landing-menu" aria-label={open ? 'Закрити меню' : 'Меню'} onClick={() => setOpen(!open)}>
        <svg viewBox="0 0 24 24" aria-hidden>
          <path d={open ? 'M6 6l12 12M18 6L6 18' : 'M4 7h16M4 12h16M4 17h16'} />
        </svg>
      </button>
    </header>
  )
}

function Hero({ about }: { about: ClinicAbout | null }) {
  const vets = about?.vets.length ?? 0
  const services = about?.services.length ?? 0
  const exotic = about?.vets.some((vet) => /екзот/i.test(vet.specialization ?? ''))
  return (
    <section className="l-hero" id="top">
      <div className="l-photo">
        <img src={photo} alt="Рудий кіт і цуценя золотистого ретривера" />
        <div className="l-telegram" role="img" aria-label="Приклад нагадування в Telegram: через 30 хвилин Мелоксикам 0,27 мг для Барсика, кнопки «Виконано» і «Пропущено»">
          <span className="l-telegram-head">
            <span><img src={heroSend} alt="" /></span>
            VetConnect · Telegram
          </span>
          <strong>Через 30 хв: Мелоксикам 0,27 мг для Барсика</strong>
          <span className="l-telegram-actions">
            <span>✓ Виконано</span>
            <span>Пропущено</span>
          </span>
        </div>
      </div>
      <div className="l-hero-text">
        <p className="l-badge">
          <img className={about && !about.open_until ? 'closed' : undefined} src={heroDot} alt="" />
          <span>Ветеринарна клініка у Львові{about && ` · ${openingLabel(about)}`}</span>
        </p>
        <h1 className="display">Турбота про хвостатих <br />без клопотів</h1>
        <p className="l-lead">
          Записуйтеся до лікаря онлайн, тримайте медкартку улюбленця під рукою й отримуйте нагадування про ліки та щеплення в Telegram або на пошту.
        </p>
        <div className="l-actions">
          <Link className="btn btn-accent" to={bookingLogin()}>
            <img src={heroCalendar} alt="" />
            Записатися на прийом
          </Link>
          <a className="btn l-white" href="#steps">Як це працює</a>
        </div>
        <ul className="l-stats">
          {services > 0 && <li><b className="display">{services}</b>{plural(services, 'послуга', 'послуги', 'послуг')}</li>}
          {vets > 0 && <li><b className="display">{vets}</b>{plural(vets, 'лікар', 'лікарі', 'лікарів')}{exotic && ', зокрема екзотолог'}</li>}
          <li><b className="display">24/7</b>онлайн-запис</li>
        </ul>
      </div>
    </section>
  )
}

function Head({ label, title, children }: { label: string; title: string; children: ReactNode }) {
  return (
    <div className="l-head">
      <div>
        <p className="l-label">{label}</p>
        <h2 className="display">{title}</h2>
      </div>
      <p className="l-note">{children}</p>
    </div>
  )
}

function Steps() {
  return (
    <section className="l-section white" id="steps">
      <Head label="Як це працює" title="Три кроки до спокою">Без дзвінків і черг — <br />усе з телефона чи комп’ютера.</Head>
      <div className="l-steps">
        <Link className="lift l-step" to={REGISTER}>
          <StepBody number="01" icon={stepPaw} title="Зареєструйтесь">Створіть кабінет і додайте улюбленця: вид, вагу, алергії, фото.</StepBody>
        </Link>
        <Link className="lift l-step" to={bookingLogin()}>
          <StepBody number="02" icon={stepCalendar} title="Запишіться">Оберіть послугу, лікаря й вільний час. Система сама підбере лікаря для вашої тварини.</StepBody>
        </Link>
        <a className="lift l-step" href="#owners">
          <StepBody number="03" icon={stepBell} title="Отримуйте нагадування">Про прийом, щеплення й кожну дозу ліків — у Telegram, на пошту й на сайті.</StepBody>
        </a>
      </div>
    </section>
  )
}

function StepBody({ number, icon, title, children }: { number: string; icon: string; title: string; children: ReactNode }) {
  return (
    <>
      <span className="l-step-head">
        <span className="display">{number}</span>
        <span className="l-tile"><img src={icon} alt="" /></span>
      </span>
      <h3>{title}</h3>
      <p>{children}</p>
    </>
  )
}

const BENEFITS = [
  [ownClipboard, 'Медкартка завжди під рукою', 'Діагнози, щеплення, аналізи й рекомендації лікаря після кожного візиту.'],
  [ownPill, 'Графік лікування з дозами', 'Лікар призначає курс — ви бачите кожну процедуру й дозу, розраховану за вагою.'],
  [ownCheck, 'Відмітка «виконано» з телефона', 'Дали ліки — натисніть кнопку в Telegram, і лікар побачить, що курс іде за планом.'],
  [ownSyringe, 'Щеплення не загубляться', 'Система нагадає про наступну вакцинацію за три дні.'],
]
const DEMO_WEEK = [['пн', 21], ['вт', 22], ['ср', 23], ['чт', 24], ['пт', 25], ['сб', 26], ['нд', 27]] as const
const DEMO_TODAY = 24

function Owners() {
  return (
    <section className="l-section l-owners" id="owners">
      <div>
        <p className="l-label">Для власників</p>
        <h2 className="display">Усе про здоров’я <br />улюбленця в одному місці</h2>
        <ul className="l-benefits">
          {BENEFITS.map(([icon, title, text]) => (
            <li key={title}>
              <span className="l-tile"><img src={icon} alt="" /></span>
              <div>
                <h3>{title}</h3>
                <p>{text}</p>
              </div>
            </li>
          ))}
        </ul>
      </div>
      {/* статичний приклад: дані вигадані, кнопок немає */}
      <figure className="lift lift--static l-demo" aria-label="Приклад кабінету власника">
        <div className="l-demo-pet">
          <img src={cat} alt="" />
          <div>
            <strong className="display">Барсик</strong>
            <span>кіт · 5 років · 5,4 кг</span>
          </div>
        </div>
        <ol className="l-demo-week">
          {DEMO_WEEK.map(([name, day]) => (
            <li key={day} className={day < DEMO_TODAY ? 'past' : day === DEMO_TODAY ? 'today' : undefined}>
              {name}
              <b className="display">{day}</b>
            </li>
          ))}
        </ol>
        <p className="l-demo-dose"><img src={demoCheck} alt="виконано" /><b className="display">09:00</b><span>Паста · 3 см</span></p>
        <p className="l-demo-dose next"><img src={demoClock} alt="наступна" /><b className="display">20:00</b><span>Мелоксикам · 5,4 кг × 0,05 = 0,27 мг</span></p>
        <p className="l-demo-visit"><img src={demoSteth} alt="" /><span>Повторний огляд рекомендовано 7 січня</span></p>
      </figure>
    </section>
  )
}

const LOAD_ERROR = 'Не вдалося завантажити дані. Оновіть сторінку трохи згодом.'

function Services({ about, failed }: { about: ClinicAbout | null; failed: boolean }) {
  return (
    <section className="l-section white" id="services">
      <Head label="Послуги й ціни" title="Що ми робимо">Ціни фіксовані — ви бачите суму <br />ще до запису.</Head>
      {failed && <p className="muted" role="status">{LOAD_ERROR}</p>}
      <div className="l-services">
        {about && inServiceOrder(about.services).map((service) => (
          <Link key={service.id} className="lift l-service" to={bookingLogin({ service: service.id })}>
            <span className="l-tile"><img src={serviceIcon(service.name)} alt="" /></span>
            <span className="l-service-name">
              <h3>{service.name}</h3>
              {service.duration_minutes} хв
            </span>
            <b className="display">{price(service.price)}</b>
          </Link>
        ))}
        <Link className="lift l-service-all" to={bookingLogin()}>
          <img src={srvCalendar} alt="" />
          Обрати час онлайн
          <img className="chev" src={srvChevron} alt="" />
        </Link>
      </div>
    </section>
  )
}

function Vets({ about, failed }: { about: ClinicAbout | null; failed: boolean }) {
  const services = about ? inServiceOrder(about.services) : []
  return (
    <section className="l-section" id="vets">
      <Head label="Команда" title="Наші лікарі">Система сама запропонує лікаря, <br />який працює з вашою твариною.</Head>
      {failed && <p className="muted" role="status">{LOAD_ERROR}</p>}
      <div className="l-vets">
        {about?.vets.map((vet) => {
          const provided = services.filter((service) => vet.service_ids.includes(service.id)).map((service) => service.name)
          return (
            <Link key={vet.id} className="lift l-vet" to={bookingLogin({ vet: vet.id })}>
              <span className="l-initials display" aria-hidden>{initials(vet.full_name)}</span>
              <h3>{vet.full_name}</h3>
              <span className="l-spec">{vet.specialization ?? 'Лікар'}</span>
              {provided.length > 0 && <p>{listNames(provided)}</p>}
              <span className="l-species">
                {vet.vet_species.length ? vet.vet_species.map((item) => <span key={item}>{SPECIES[item] ?? item}</span>) : <span>усі види тварин</span>}
              </span>
            </Link>
          )
        })}
      </div>
    </section>
  )
}

const ROLES = ['Власники: записи, медкартки, лікування, нагадування', 'Лікарі: розклад, пацієнти, плани лікування', 'Адміністратор: послуги, розклад клініки, звіти']

function Cabinet() {
  return (
    <section className="l-section l-cabinet" id="cabinet">
      <div className="l-cabinet-text">
        <p className="l-label">Кабінет</p>
        <h2 className="display">Ваш кабінет <br />вже чекає</h2>
        <p>Один вхід для власників тварин, лікарів і адміністратора клініки — кожен бачить своє.</p>
        <ul>
          {ROLES.map((role) => (
            <li key={role}><img src={cabCheck} alt="" />{role}</li>
          ))}
        </ul>
      </div>
      <LoginForm className="lift lift--static">
        <h3 className="display">Вітаємо знову!</h3>
        <p className="small muted">Увійдіть, щоб керувати записами та лікуванням</p>
      </LoginForm>
      <Link className="lift l-new" to={REGISTER}>
        <img src={dog} alt="" />
        <h3 className="display">Вперше тут?</h3>
        <p>Реєстрація займає хвилину. Додайте улюбленця — і можна записуватись.</p>
        <span className="btn btn-accent">Зареєструватися</span>
      </Link>
    </section>
  )
}

function Contacts() {
  return (
    <section className="l-section white l-contacts" id="contacts">
      <div>
        <p className="l-label">Контакти</p>
        <h2 className="display">Чекаємо на вас</h2>
        <ul>
          <li>
            <span className="l-tile"><img src={conHome} alt="" /></span>
            <strong>{ADDRESS}</strong>
          </li>
          <li>
            <span className="l-tile"><img src={conClock} alt="" /></span>
            <span><strong>{HOURS}</strong>неділя — вихідний</span>
          </li>
          <li>
            <span className="l-tile"><img src={conBell} alt="" /></span>
            <span><strong><a href={PHONE_HREF}>{PHONE}</a></strong><a href={`mailto:${EMAIL}`}>{EMAIL}</a></span>
          </li>
        </ul>
      </div>
      <div className="l-map">
        {/* схематичні вулиці з макета, не справжня карта */}
        <svg viewBox="0 0 620 320" preserveAspectRatio="xMidYMid slice" aria-hidden>
          {[0, 1, 2, 3, 4].map((step) => (
            <rect key={step} x="-450" y="-7" width="900" height="14" transform={`translate(${288.700 + step * 60} ${100.400 + step * 80}) rotate(12)`} />
          ))}
          {[0, 1, 2, 3].map((step) => (
            <rect key={step} x="-450" y="-7" width="900" height="14" transform={`translate(${280.600 + step * 60} ${-165.100 + step * 80}) rotate(-28)`} />
          ))}
        </svg>
        <span className="l-pin">
          <span><img src={conPaw} alt="" /></span>
          <b>VetConnect</b>
        </span>
        <a className="btn btn-secondary" href={MAP_URL} target="_blank" rel="noreferrer">Відкрити на мапі</a>
      </div>
    </section>
  )
}
