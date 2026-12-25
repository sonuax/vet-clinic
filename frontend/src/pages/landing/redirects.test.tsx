// @vitest-environment jsdom
import { cleanup, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import App from '../../App'
import type { Role } from '../../api/auth'
import { afterLogin, bookingLogin, nextPath } from '../../components/next'
import { AuthProvider } from '../../context/AuthContext'

/** API підмінено: `/auth/me` віддає користувача обраної ролі, дані кабінетів «ще завантажуються» */
function session(role: Role | null) {
  localStorage.clear()
  sessionStorage.clear()
  if (role) localStorage.setItem('vet_clinic_token', 'test')
  const answers: Record<string, unknown> = {
    '/api/auth/me': { id: 1, email: 'a@example.com', full_name: 'Олена Коваль', role, phone: null, specialization: null },
    '/api/clinic/about': { services: [], vets: [], open_until: null, opens_at: null },
  }
  vi.stubGlobal('fetch', (url: string) =>
    url in answers ? Promise.resolve(new Response(JSON.stringify(answers[url]))) : new Promise(() => {}),
  )
}

function Address() {
  const { pathname, search } = useLocation()
  return <output data-testid="address">{pathname + search}</output>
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
})
afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

test.each<[Role, string]>([['OWNER', '/owner'], ['VET', '/vet'], ['ADMIN', '/admin']])('%s на / потрапляє у свій кабінет', async (role, home) => {
  session(role)
  open('/')
  await waitFor(() => expect(address()).toBe(home))
})

test('гість бачить лендинг, невідома адреса веде на нього', async () => {
  session(null)
  open('/nowhere')
  expect(address()).toBe('/')
  expect(screen.getAllByRole('heading', { level: 1 })).toHaveLength(1)
  await screen.findByText(/Пн–Сб 9:00–18:00/, { selector: '.l-badge span' })
})

test('mode=register відкриває реєстрацію', () => {
  session(null)
  open('/login?mode=register')
  expect(screen.getByRole('heading', { name: 'Реєстрація' })).toBeTruthy()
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
})

test('service і vet приймаються лише числами', () => {
  expect(nextPath(new URLSearchParams('next=/owner/appointments/new&vet=5&service=x'))).toBe('/owner/appointments/new?vet=5')
})
