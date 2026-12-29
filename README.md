# Ветеринарна клініка

Курсова робота: «Веб-орієнтована система управління ветеринарною клінікою з модулем
автоматизованих нагадувань та планування лікування».

## Вимоги

- Python 3.12
- Node.js 20.19+ або 22.12+
- Docker Desktop (має бути запущений)

## Перший запуск (macOS)

Усі команди виконуються з теки `vet-clinic/`.

```bash
# 1. База даних (PostgreSQL на localhost:5433)
docker compose up -d --wait

# 2. Backend
cd backend
python3.12 -m venv .venv          # пропустіть, якщо .venv уже є
source .venv/bin/activate
pip install -r requirements.txt
[ -f .env ] || cp .env.example .env   # потім замініть JWT_SECRET
alembic upgrade head
python -m app.db.seed
uvicorn app.main:app --reload --port 8001
```

```bash
# 3. Frontend (в іншому терміналі)
cd frontend
npm ci
npm run dev
```

- Застосунок: http://localhost:5173
- Swagger: http://localhost:8001/docs

- Листи з нагадуваннями (Mailpit): http://localhost:8025

## Нагадування

Планувальник (APScheduler у процесі API) щохвилини надсилає нагадування, час яких настав.
Запускайте **один** процес сервера: Telegram-бот працює через polling, і два процеси ділитимуть його оновлення.
Канали (налаштування в `backend/.env`, зразок — `.env.example`); якщо налаштувань немає, сервер усе одно
запускається, а канал вимкнено з попередженням у журналі.

**Email — Mailpit.** `docker compose up -d --wait` піднімає і БД, і Mailpit (SMTP `localhost:1025`,
листи в браузері на http://localhost:8025). У `.env` потрібні `SMTP_HOST=localhost` і `SMTP_PORT=1025`.
Для справжньої пошти вкажіть свій SMTP: `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`,
`SMTP_FROM`, `SMTP_STARTTLS=true`.

**Mailpit без зміни `.env`.** Якщо в `.env` налаштована справжня пошта (наприклад, Gmail), а листи треба
побачити в Mailpit, запустіть API так — значення в команді переважають `.env`, сам файл не змінюється:

```bash
cd backend && source .venv/bin/activate
SMTP_HOST=localhost SMTP_PORT=1025 SMTP_USER= SMTP_PASSWORD= SMTP_STARTTLS=false uvicorn app.main:app --reload --port 8001
```

Поки API так запущено, усі листи (нагадування, «Надіслати тестове нагадування», відновлення пароля) потрапляють
лише в Mailpit на http://localhost:8025. Звичайний запуск без цих значень повертає пошту з `.env`.
Mailpit зберігає листи в пам'яті: після перезапуску контейнера скринька порожня.

**Посилання в повідомленнях.** `SITE_URL` — адреса сайту для «Обрати інший час» (типово
`http://localhost:5173`). У Telegram посилання стає кнопкою лише для публічної `https`-адреси.
Це саме значення `npm run build` підставляє в канонічне посилання та `og:image`, тож перед розгортанням
вкажіть справжній домен і перезберіть фронтенд.

**Скасування клінікою.** Власник одразу отримує сповіщення з посиланням «Обрати інший час» (форма запису з тією
самою твариною й послугою). Коли він уже записався на ту саму послугу, у «Нагадуваннях» і «Записах» замість кнопки
видно «Ви вже записалися», а форма, відкрита зі старого посилання з листа чи Telegram, попереджає про наявний запис
і показує його дату й час.

**Telegram-бот.**
1. У Telegram відкрийте @BotFather → `/newbot` → задайте назву й ім'я (на `bot`). Отримаєте токен.
2. Запишіть у `backend/.env`: `TELEGRAM_BOT_TOKEN=<токен>` (за потреби `TELEGRAM_BOT_USERNAME=<ім'я без @>`;
   інакше ім'я береться з Telegram автоматично). Токен не комітьте.
3. Перезапустіть API. У журналі не має бути попередження про Telegram.
4. Увійдіть власником → «Нагадування» → «Підключити Telegram». Відкриється бот із одноразовим кодом
   (діє 15 хвилин), натисніть Start — сторінка сама покаже «підключено». `/stop` у боті відключає чат.

## Відновлення пароля

«Забули пароль?» у формі входу надсилає лист із посиланням `SITE_URL/reset-password#token=…`
(діє `PASSWORD_RESET_MINUTES`, типово 30 хвилин, лише один раз; повторний лист на той самий акаунт — не частіше
ніж раз на хвилину). Лист іде тим самим SMTP, що й нагадування. Відповідь однакова, є такий акаунт чи ні.
Без `SMTP_HOST` сайт поводиться так само, а в журналі API з'являється попередження (без посилання).
Після нової міграції виконайте `alembic upgrade head` (у `backend/`).

Перевірка з Mailpit:
1. `docker compose up -d --wait`; API — з `SMTP_HOST=localhost`, `SMTP_PORT=1025` у `backend/.env`
   або командою з розділу «Mailpit без зміни `.env`».
2. На сайті «Увійти» → «Забули пароль?» → email власника (наприклад, `owner@example.com`) → «Надіслати посилання».
3. Відкрийте http://localhost:8025, у листі «VetConnect: відновлення пароля» перейдіть за посиланням,
   задайте новий пароль і увійдіть із ним. Повторне відкриття того самого посилання покаже «Посилання недійсне».

Перевірити нагадування без очікування: «Нагадування» → «Надіслати тестове нагадування» (лист приходить одразу)
або запишіть тварину на прийом, у БД зробіть `remind_at` нагадування
минулим — за хвилину воно піде в усі увімкнені канали.

## Наступні запуски

```bash
docker compose up -d --wait
cd backend && source .venv/bin/activate && uvicorn app.main:app --reload --port 8001
cd frontend && npm run dev        # в іншому терміналі
```

## Демо-користувачі

| Роль  | Email             | Пароль    |
|-------|-------------------|-----------|
| ADMIN | admin@example.com | Admin123! |
| VET   | vet@example.com   | Vet12345! |
| VET   | surgeon@example.com | Vet12345! |
| VET   | exotic@example.com  | Vet12345! |
| OWNER | owner@example.com | Owner123! |

Лікарі: `vet@` — Терапевт (кіт, собака), `surgeon@` — Хірург-стоматолог (чистка зубів, УЗД; кіт, собака), `exotic@` — Екзотолог (птах, гризун, інше). Лише для локальної розробки.

## Тести та перевірки

```bash
cd backend && source .venv/bin/activate
pytest            # потрібна запущена БД; тести створюють окрему базу vet_clinic_test; реальні листи й Telegram не надсилаються
alembic check     # чи відповідають моделі міграціям

cd ../frontend
npm run build     # перевірка типів і збірка
npm test          # модульні тести (Vitest): перенаправлення, сортування, правила пароля, графік ваги, розклад
```

## Діаграми

У `docs/diagrams/`: ER-діаграма (`er_diagram`), стани прийому (`appointment_states`) і процедури
(`procedure_states`) у форматах `.dot`, `.svg`, `.png`. Таблиці переходів і функції в коді — у `states.md`.
Рендер потребує Graphviz (`brew install graphviz`), команди — у `states.md`.

## Міграції

```bash
cd backend && source .venv/bin/activate
alembic revision --autogenerate -m "опис зміни"   # перегляньте створений файл
alembic upgrade head
alembic downgrade -1
```

## Зупинка

```bash
docker compose down       # дані зберігаються
docker compose down -v    # разом із даними
```
