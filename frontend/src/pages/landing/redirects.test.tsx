// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import App from '../../App'
import type { Role } from '../../api/auth'
import { afterLogin, bookingLogin, nextPath } from '../../components/next'
import { AuthProvider } from '../../context/AuthContext'

// у jsdom немає ResizeObserver, а бокова панель (SidePanel) ним міряє свою висоту
globalThis.ResizeObserver ??= class {
  observe() {}
  unobserve() {}
  disconnect() {}
}

/** API підмінено: `/auth/me` віддає користувача обраної ролі, дані кабінетів «ще завантажуються» */
function session(role: Role | null, about: object = {}) {
  localStorage.clear()
  sessionStorage.clear()
  if (role) localStorage.setItem('vet_clinic_token', 'test')
  const answers: Record<string, unknown> = {
    '/api/auth/me': { id: 1, email: 'a@example.com', full_name: 'Олена Коваль', role, phone: null, specialization: null },
    '/api/auth/login': { access_token: 'test' },
    '/api/auth/register': {},
    '/api/clinic/about': { services: [], vets: [], open_until: null, opens_at: null, next_free_at: null, ...about },
  }
  vi.stubGlobal('fetch', (url: string) =>
    url in answers ? Promise.resolve(new Response(JSON.stringify(answers[url]))) : new Promise(() => {}),
  )
}

function Address() {
  const { pathname, search, hash } = useLocation()
  return <output data-testid="address">{pathname + search + hash}</output>
}

const open = (path: string) =>
  render(
    <MemoryRouter initialEntries={[path]}>
      <AuthProvider>
        <App />
        <Address />
      </AuthProvider>
    </MemoryRouter>,
  )
const address = () => screen.getByTestId('address').textContent

beforeEach(() => {
  window.scrollTo = vi.fn() as unknown as typeof window.scrollTo
  Element.prototype.scrollIntoView = vi.fn()
})
afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

test.each<[Role, string]>([['OWNER', '/owner'], ['VET', '/vet'], ['ADMIN', '/admin/analytics']])('%s на / потрапляє у свій кабінет', async (role, home) => {
  session(role)
  open('/')
  await waitFor(() => expect(address()).toBe(home))
})

test('гість бачить лендинг, невідома адреса веде на нього', async () => {
  session(null)
  open('/nowhere')
  expect(address()).toBe('/')
  expect(screen.getAllByRole('heading', { level: 1 })).toHaveLength(1)
  // вільного часу немає (next_free_at: null) — лише назва клініки
  await waitFor(() => expect(document.querySelector('.l-badge span')!.textContent).toBe('Ветеринарна клініка у Львові'))
})

const logIn = () => {
  fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'a@example.com' } })
  fireEvent.change(screen.getByLabelText('Пароль'), { target: { value: 'Owner123!' } })
  fireEvent.click(document.querySelector('form button[type=submit]')!)
}

test('/login і /login?mode=register ведуть у блок входу', () => {
  session(null)
  open('/login')
  expect(address()).toBe('/#kabinet')
  expect(screen.getByRole('heading', { name: 'Вітаємо знову!' })).toBeTruthy()
  expect(document.activeElement).toBe(screen.getByLabelText('Email'))
  cleanup()
  open('/login?mode=register')
  expect(address()).toBe('/#kabinet?mode=register')
  expect(screen.getByRole('heading', { name: 'Реєстрація' })).toBeTruthy()
})

test('захищена адреса без входу запам’ятовується і відкривається після входу', async () => {
  session(null)
  open('/owner/reminders?tab=sent')
  expect(address()).toBe('/#kabinet?next=%2Fowner%2Freminders%3Ftab%3Dsent')
  session('OWNER')
  localStorage.clear()
  logIn()
  await waitFor(() => expect(address()).toBe('/owner/reminders?tab=sent'))
})

test('обрана послуга не губиться, якщо потім відкрити реєстрацію', async () => {
  session(null, { services: [{ id: 3, name: 'Вакцинація', price: '600.00', duration_minutes: 20 }] })
  open('/')
  fireEvent.click(await screen.findByRole('link', { name: /Вакцинація/ }))
  expect(address()).toBe('/#kabinet?next=/owner/appointments/new&service=3')
  fireEvent.click(screen.getByRole('button', { name: 'Зареєструватися' }))
  expect(screen.getByRole('button', { name: 'Увійти' })).toBeTruthy()
  session('OWNER')
  localStorage.clear()
  fireEvent.change(screen.getByLabelText('Ім’я та прізвище'), { target: { value: 'Олена Коваль' } })
  logIn()
  await waitFor(() => expect(address()).toBe('/owner/appointments/new?service=3'))
})

test('політика конфіденційності відкривається з підвалу й має свій заголовок', () => {
  session(null)
  open('/')
  fireEvent.click(screen.getByRole('link', { name: 'Політика конфіденційності' }))
  expect(address()).toBe('/privacy')
  expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('Політика конфіденційності')
  expect(document.title).toBe('Політика конфіденційності — VetConnect')
  expect(screen.getByRole('link', { name: /Про захист персональних даних/ }).getAttribute('href')).toContain('zakon.rada.gov.ua')
})

test('помилки входу й реєстрації показуються біля свого поля', async () => {
  session(null)
  open('/login?mode=register')
  const errorOf = (label: string) => {
    const id = screen.getByLabelText(label).getAttribute('aria-describedby')
    return id && document.getElementById(id)!.textContent
  }
  fireEvent.click(screen.getByRole('button', { name: 'Створити кабінет' }))
  expect(errorOf('Ім’я та прізвище')).toBe('Вкажіть ім’я та прізвище')
  fireEvent.change(screen.getByLabelText('Ім’я та прізвище'), { target: { value: 'Олена' } })
  fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'a@example.com' } })
  fireEvent.change(screen.getByLabelText('Пароль'), { target: { value: '123' } })
  fireEvent.click(screen.getByRole('button', { name: 'Створити кабінет' }))
  expect(errorOf('Пароль')).toMatch(/щонайменше 8/)
  expect(errorOf('Email')).toBeNull()

  const reply = (status: number, detail: string) => vi.stubGlobal('fetch', () => Promise.resolve(new Response(JSON.stringify({ detail }), { status })))
  reply(409, 'Користувач із таким email уже існує')
  fireEvent.change(screen.getByLabelText('Пароль'), { target: { value: 'Owner123!' } })
  fireEvent.click(screen.getByRole('button', { name: 'Створити кабінет' }))
  await waitFor(() => expect(errorOf('Email')).toMatch(/уже існує/))

  fireEvent.click(screen.getByRole('button', { name: 'Увійти' }))
  expect(errorOf('Email')).toBeNull()
  reply(401, 'Неправильний email або пароль')
  logIn()
  await waitFor(() => expect(errorOf('Пароль')).toMatch(/Неправильний/))
})

test('«Вийти» веде на головну сторінку', async () => {
  session('OWNER')
  open('/owner')
  fireEvent.click(await screen.findByRole('button', { name: /меню користувача$/ }))
  fireEvent.click(screen.getByRole('button', { name: 'Вийти' }))
  await waitFor(() => expect(address()).toBe('/'))
})

test('числа вгорі збігаються зі списками, екзотолог — лише якщо він є', async () => {
  const services = [1, 2].map((id) => ({ id, name: `Послуга ${id}`, price: '100.00', duration_minutes: 20 }))
  const vet = { id: 1, full_name: 'Андрій Мельник', specialization: 'Терапевт', vet_species: [], service_ids: [1] }
  session(null, { services, vets: [vet] })
  open('/')
  await screen.findByText('Послуга 1', { selector: 'h3' })
  const stats = () => document.querySelector('.l-stats')!.textContent
  expect(document.querySelectorAll('.l-service')).toHaveLength(2)
  expect(stats()).toBe('2послуги1лікар24/7онлайн-запис')
  cleanup()
  session(null, { services, vets: [vet, { ...vet, id: 2, specialization: 'Екзотолог' }] })
  open('/')
  await waitFor(() => expect(stats()).toContain('2лікарі, зокрема екзотолог'))
})

test('рядок над заголовком: найближчий вільний час з API або лише назва клініки', async () => {
  const badge = () => document.querySelector('.l-badge')!
  const soon = new Date(Date.now() + 26 * 3_600_000).toISOString()
  session(null, { services: [{ id: 1, name: 'Огляд', price: '100.00', duration_minutes: 20 }], next_free_at: soon })
  open('/')
  await waitFor(() => expect(badge().textContent).toMatch(/^Ветеринарна клініка у Львові · найближчий вільний час: .+ з \d{1,2}:\d{2}$/))
  expect(badge().textContent).not.toContain('наступний прийом')
  cleanup()
  session(null, { services: [{ id: 1, name: 'Огляд', price: '100.00', duration_minutes: 20 }], next_free_at: null })
  open('/')
  await screen.findByText('Огляд', { selector: 'h3' })
  expect(badge().textContent).toBe('Ветеринарна клініка у Львові')
  expect(badge().classList.contains('closed')).toBe(true)
})

test('меню закривається по Esc, кліку поза ним і після вибору пункту', () => {
  session(null)
  open('/')
  const burger = screen.getByRole('button', { name: 'Меню' })
  const expanded = () => burger.getAttribute('aria-expanded')
  for (const close of [
    () => fireEvent.keyDown(document, { key: 'Escape' }),
    () => fireEvent.pointerDown(document.querySelector('main')!),
    () => fireEvent.click(document.querySelector('.l-nav a')!),
  ]) {
    fireEvent.click(burger)
    expect(expanded()).toBe('true')
    close()
    expect(expanded()).toBe('false')
  }
})

test('після входу повертає на next із послугою', async () => {
  session('OWNER')
  open(bookingLogin({ service: 3 }))
  await waitFor(() => expect(address()).toBe('/owner/appointments/new?service=3'))
})

test.each(['https://evil.example/owner', '//evil.example/owner', '/\\evil.example', '/\t/evil.example', 'javascript:alert(1)', 'owner'])(
  'next «%s» ігнорується',
  async (next) => {
    expect(nextPath(new URLSearchParams({ next }))).toBeNull()
    session('OWNER')
    open(`/login?next=${encodeURIComponent(next)}`)
    await waitFor(() => expect(address()).toBe('/owner'))
  },
)

test('next з чужого кабінету веде на головну своєї ролі', () => {
  expect(afterLogin('VET', '/owner/appointments/new')).toBe('/vet')
  expect(afterLogin('OWNER', '/ownerx')).toBe('/owner')
  expect(afterLogin('OWNER', '/owner/pets')).toBe('/owner/pets')
  // у адміністратора головної вкладки немає: стартова — «Аналітика»
  expect(afterLogin('ADMIN')).toBe('/admin/analytics')
  expect(afterLogin('ADMIN', '/vet')).toBe('/admin/analytics')
  expect(afterLogin('ADMIN', '/admin/users')).toBe('/admin/users')
})

test('service і vet приймаються лише числами', () => {
  expect(nextPath(new URLSearchParams('next=/owner/appointments/new&vet=5&service=x'))).toBe('/owner/appointments/new?vet=5')
})

test.each([
  ['/admin', '/admin/analytics'],
  ['/admin/reports', '/admin/analytics'],
  ['/admin/reports?from=2026-11-01&to=2026-11-30', '/admin/analytics?from=2026-11-01&to=2026-11-30'],
])('колишні «Дашборд» і «Звіти»: %s → %s', async (from, to) => {
  session('ADMIN')
  open(from)
  await waitFor(() => expect(address()).toBe(to))
})
