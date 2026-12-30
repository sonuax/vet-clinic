import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import * as auth from '../../api/auth'
import * as clinic from '../../api/clinic'
import * as api from '../../api/reminders'
import hintSend from '../../assets/hint-send.svg'
import setMail from '../../assets/set-mail.svg'
import setSend from '../../assets/set-send.svg'
import summaryBell from '../../assets/summary-bell.svg'
import { ReminderGroups } from '../../components/reminders/ReminderList'
import { useAuth } from '../../context/AuthContext'
import { SidePanel } from '../../components/SidePanel'
import { notifyRemindersChanged } from '../../components/useUnread'
import { bookAgainUrl, followUpUrl } from './schedule'
import '../../styles/owner.css'
import '../../styles/pages.css'

const WHEN = ['Прийом: за 24 год і за 2 год', 'Процедура: за 30 хв, а вдома — ще й у її час', 'Щеплення й повторний огляд: за 3 дні']
const POLL_MS = 3000
const CHANNEL_NAME = { TELEGRAM: 'Telegram', EMAIL: 'Email', IN_APP: 'На сайті' }

export default function RemindersPage() {
  const { user, setUser } = useAuth()
  // вкладка живе в адресі, щоб дзвіночок вів одразу до надісланих
  const [params, setParams] = useSearchParams()
  const tab = params.get('tab') === 'sent' ? 'sent' : 'upcoming'
  const setTab = (value: 'upcoming' | 'sent') => setParams(value === 'sent' ? { tab: 'sent' } : {}, { replace: true })
  const [items, setItems] = useState<api.Reminder[] | null>(null)
  const [channels, setChannels] = useState<{ email: boolean; telegram: boolean } | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [link, setLink] = useState<string | null>(null)
  const waiting = useRef(false)
  const [test, setTest] = useState<api.TestResult['results'] | null>(null)
  const [cooldown, setCooldown] = useState(0)

  // кнопка тесту розблокується через 30 секунд після натискання
  useEffect(() => {
    if (cooldown <= 0) return
    const timer = setTimeout(() => setCooldown(cooldown - 1), 1000)
    return () => clearTimeout(timer)
  }, [cooldown])

  const load = useCallback(() => {
    setItems(null)
    return (tab === 'upcoming' ? api.fetchUpcoming() : api.fetchSent()).then(setItems).catch((err) => setError(err.message))
  }, [tab])

  useEffect(() => {
    load()
  }, [load])
  useEffect(() => {
    api.fetchChannels().then(setChannels).catch(() => setChannels(null))
  }, [])

  // після «Підключити» чекаємо, поки власник натисне Start у боті
  useEffect(() => {
    if (!link || user?.telegram_connected) return
    waiting.current = true
    const timer = setInterval(() => {
      auth.fetchMe().then((fresh) => {
        if (fresh.telegram_connected && waiting.current) {
          setUser(fresh)
          setLink(null)
          // у запланованих нагадувань з'являється канал Telegram
          load()
        }
      }).catch(() => undefined)
    }, POLL_MS)
    return () => {
      waiting.current = false
      clearInterval(timer)
    }
  }, [link, user?.telegram_connected, setUser, load])

  if (!user) return null

  async function run(action: () => Promise<void>) {
    setBusy(true)
    setError('')
    try {
      await action()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Не вдалося виконати дію')
    } finally {
      setBusy(false)
    }
  }

  const toggle = (name: 'notify_email' | 'notify_telegram') =>
    run(async () => {
      setUser(await auth.updateNotifications({ [name]: !user[name] }))
      await load()
    })

  const connect = () =>
    run(async () => {
      const { url } = await auth.telegramLink()
      setLink(url)
      window.open(url, '_blank', 'noopener')
    })

  const disconnect = () =>
    run(async () => {
      setUser(await auth.telegramDisconnect())
      setLink(null)
      await load()
    })

  const sendTest = async () => {
    setBusy(true)
    setError('')
    try {
      const response = await api.sendTest()
      setTest(response.results)
      setCooldown(response.retry_after)
    } catch (err) {
      setTest(null)
      setError(err instanceof Error ? err.message : 'Не вдалося надіслати тест')
      // сервер каже, скільки лишилося: «зачекайте ще N с»
      const left = err instanceof Error ? Number(err.message.match(/ще (\d+) с/)?.[1]) : NaN
      if (left) setCooldown(left)
    } finally {
      setBusy(false)
    }
  }

  const read = (id?: number) =>
    run(async () => {
      await (id === undefined ? api.markAllRead() : api.markRead(id))
      notifyRemindersChanged()
      await load()
    })

  const mark = (id: number, status: 'DONE' | 'SKIPPED') =>
    run(async () => {
      await clinic.markProcedure(id, status)
      await load()
    })

  const events = items ? api.groupEvents(items) : []
  const unread = items?.some((item) => item.channel === 'IN_APP' && item.status === 'SENT' && !item.read_at) ?? false
  const telegramReady = channels?.telegram ?? true
  const emailReady = channels?.email ?? true

  return (
    <div className="split reminders">
      <div className="column">
        <div className="page-head">
          <h1 className="display page-title">Нагадування</h1>
          <div className="segmented tabs-switch">
            <button aria-pressed={tab === 'upcoming'} onClick={() => setTab('upcoming')}>Майбутні</button>
            <button aria-pressed={tab === 'sent'} onClick={() => setTab('sent')}>Надіслані</button>
          </div>
        </div>
        {error && <p className="small error" role="alert">{error}</p>}
        {tab === 'sent' && unread && (
          <button className="btn btn-secondary read-all" disabled={busy} onClick={() => read()}>Позначити все прочитаним</button>
        )}
        {items === null && !error && <p className="muted">Завантаження…</p>}
        {items !== null && events.length === 0 && (
          <p className="muted">
            {tab === 'upcoming' ? 'Найближчими днями нагадувати нема про що.' : 'За останній місяць нічого не надсилалось.'}
          </p>
        )}
        {events.length > 0 && (
          <ReminderGroups
            events={events}
            direction={tab}
            action={(event) => {
              const mine = event.channels.find((item) => item.channel === 'IN_APP' && item.status === 'SENT' && !item.read_at)
              return (
                <>
                  {event.kind === 'UNMARKED_DOSES' && (
                    <Link className="btn btn-primary a-small" to={`/owner/pets/${event.petId}`}>Відмітити</Link>
                  )}
                  {event.kind === 'FOLLOW_UP' && (
                    <Link className="btn btn-primary a-small" to={followUpUrl(event.petId, event.vetId)}>Записатися</Link>
                  )}
                  {event.kind === 'VISIT_CANCELLED' &&
                    (event.rebooked ? (
                      <span className="small muted rebooked">
                        Ви вже записалися · <Link className="inline-link" to="/owner/appointments">Записи</Link>
                      </span>
                    ) : (
                      <Link className="btn btn-primary a-small" to={bookAgainUrl(event.petId, event.serviceId)}>Обрати інший час</Link>
                    ))}
                  {mine && <button className="text-button small" disabled={busy} onClick={() => read(mine.id)}>Прочитано</button>}
                  {tab === 'sent' && event.canMark && event.procedureId !== null && (
                    <span className="mark-buttons">
                      <button className="dose-done" disabled={busy} onClick={() => mark(event.procedureId!, 'DONE')}>✓ Виконано</button>
                      <button className="text-button small" disabled={busy} onClick={() => mark(event.procedureId!, 'SKIPPED')}>Пропущено</button>
                    </span>
                  )}
                </>
              )
            }}
          />
        )}
      </div>

      <SidePanel className="reminder-panels">
        <section className="summary channels-panel">
          <h2>Куди надсилати</h2>
          <Channel
            icon={setSend}
            title="Telegram"
            note={
              user.telegram_connected
                ? `підключено${user.telegram_username ? ` · @${user.telegram_username}` : ''}`
                : telegramReady ? 'не підключено' : 'недоступно на сервері'
            }
            on={user.telegram_connected && user.notify_telegram}
            onToggle={user.telegram_connected ? () => toggle('notify_telegram') : undefined}
            busy={busy}
          />
          <Channel
            icon={setMail}
            title="Email"
            note={emailReady ? user.email : 'недоступно на сервері'}
            on={emailReady && user.notify_email}
            onToggle={emailReady ? () => toggle('notify_email') : undefined}
            busy={busy}
          />
          <Channel icon={summaryBell} title="На сайті" note="завжди увімкнено" on busy={busy} />
          <button className="btn btn-secondary test-send" disabled={busy || cooldown > 0} onClick={sendTest}>
            {cooldown > 0 ? `Надіслати ще раз через ${cooldown} с` : 'Надіслати тестове нагадування'}
          </button>
          {test && (
            <ul className="test-results small" aria-live="polite">
              {test.map((item) => (
                <li key={item.channel} className={item.ok ? 'ok' : 'bad'}>
                  <b aria-hidden>{item.ok ? '✓' : '✕'}</b>
                  <span>
                    <strong>{CHANNEL_NAME[item.channel]}</strong>: {item.ok ? 'надіслано' : (item.error ?? 'помилка').replace(/^Telegram:\s*/, '')}
                  </span>
                </li>
              ))}
            </ul>
          )}
          <div className="telegram-hint small">
            <strong><img src={hintSend} alt="" />{user.telegram_connected ? 'Telegram підключено' : 'Як підключити Telegram'}</strong>
            {user.telegram_connected ? (
              <>
                <p>Нагадування надходитимуть у цей чат. Відключити можна й командою /stop в боті.</p>
                <button className="btn btn-secondary" disabled={busy} onClick={disconnect}>Відключити</button>
              </>
            ) : (
              <>
                <p>Натисніть «Підключити», відкриється бот — тисніть Start, і готово.</p>
                <button className="btn btn-primary" disabled={busy || !telegramReady} onClick={connect}>Підключити Telegram</button>
                {link && (
                  <p>
                    Чекаємо підтвердження в боті… Якщо Telegram не відкрився, <a href={link} target="_blank" rel="noreferrer">відкрийте бота</a>.
                  </p>
                )}
              </>
            )}
          </div>
        </section>
        <section className="when-panel small">
          <h2>Коли нагадуємо</h2>
          {WHEN.map((label) => <p key={label}>{label}</p>)}
        </section>
      </SidePanel>
    </div>
  )
}

function Channel({ icon, title, note, on, onToggle, busy }: { icon: string; title: string; note: string; on: boolean; onToggle?: () => void; busy: boolean }) {
  return (
    <div className="summary-line">
      <span><img src={icon} alt="" /></span>
      <div>
        <strong>{title}</strong>
        <small>{note}</small>
      </div>
      {/* без onToggle канал не перемикається: Telegram ще не підключено, «на сайті» завжди є */}
      <button role="switch" aria-checked={on} aria-label={title} className="toggle" disabled={!onToggle || busy} onClick={onToggle} />
    </div>
  )
}
