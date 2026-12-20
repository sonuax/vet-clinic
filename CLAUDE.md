# CLAUDE.md

## Проєкт

Курсова робота: «Веб-орієнтована система управління ветеринарною клінікою з модулем
автоматизованих нагадувань та планування лікування». Монорепо: `backend/`, `frontend/`, `docs/`.

Стек: Python 3.12, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL (docker compose), JWT;
React, TypeScript, Vite. Нагадування — APScheduler у процесі API.

## Команди

Повний список у README.md. Порти: БД 5433, API 8001, фронтенд 5173, Mailpit 1025 (SMTP) і 8025 (веб).

- Backend (з `backend/`, venv `.venv`): `pytest`, `alembic check`, `uvicorn app.main:app --reload --port 8001`
- Frontend (з `frontend/`): `npm run dev`, `npm run build`

## Архітектура

- `routers/` — лише HTTP: розбір запиту, перевірка ролі, виклик сервісу, відповідь.
- `services/` — уся бізнес-логіка та запити до БД. Не залежать від FastAPI: кидають помилки з
  `services/errors.py`, а `main.py` перетворює їх на 404/403/409/422. Послуги клініки — `catalog.py`.
- `models/` — SQLAlchemy 2 (`Mapped`, `mapped_column`); переліки в `models/enums.py`.
- `schemas/` — Pydantic; моделі SQLAlchemy не віддаються назовні без схеми.
- `core/` — налаштування, паролі й JWT, залежності `CurrentUser`, `require_roles(...)`.
- Frontend: запити лише через `src/api/`, сесія в `context/AuthContext`, сторінки в `pages/<роль>/`.

## Фронтенд

Стиль і правила інтерфейсу — `docs/DESIGN.md` (обов'язково), макети — Figma за посиланням у ньому.
CSS-змінні в `src/index.css`, стилі екранів у `src/styles/`; без UI-бібліотек і Tailwind.

- `components/AppLayout.tsx` — верхній рядок, вкладки-теки, «аркуш»; вкладки за ролями в `components/navigation.ts`.
- Адаптивність: > 1024px вкладки-теки; 720–1024px неактивні вкладки лише з іконкою; < 720px нижня панель (короткий підпис — `Tab.short`), рядки списків стають картками (`.visit-side`, `.reminder-side`). Текстовим колонкам — `flex: 1 1 auto; min-width: 0; overflow-wrap: break-word` (не `anywhere`: ламає слова по літерах). Перевіряти на 390, 768, 1024, 1440.
- `pages/owner/` — кабінет власника: вкладки «Головна», «Мої тварини», «Записи», «Нагадування». Лікування окремої вкладки не має — воно на сторінці тварини.
  - `PetsPage` (`/owner/pets`, макет 08) — картки тварин; форма `components/owner/PetForm` відкривається лише бічною панеллю (`<dialog class="drawer">`) після «Додати тварину» / «Редагувати» (`?edit=id`).
  - `PetPage` (`/owner/pets/:petId`, макет 12) — профіль, активні курси з графіком на тиждень, завершені курси, щеплення, історія візитів.
  - `AppointmentsPage` (`/owner/appointments`, макет 11) — майбутні (зі скасуванням) і минулі (з висновком лікаря).
  - `BookingPage` (`/owner/appointments/new?pet=id`, макет 03) — форма запису.
  - `RemindersPage` (`/owner/reminders?tab=sent`, макет 09) — реальні дані: «Майбутні» (PENDING на 9 днів) і «Надіслані» (SENT/FAILED за місяць); канали події — значки зі статусом (✓/✕), «Прочитано» для IN_APP; праворуч канали (email, Telegram) і підключення бота. Дзвіночок у шапці (`useUnread`) показує непрочитані й веде в «Надіслані».
  - Поле «Що турбує?» у формі запису є лише для послуг із `requires_reason`.
- `pages/vet/` (макети 04, 05, 06, 10; стилі `styles/vet.css`):
  - `VetDashboard` — часова сітка дня (на телефоні список), статуси значками; обраний або поточний прийом у панелі з «Завершити» та «Неявка» (помилкову неявку можна повернути в розклад, поки день не минув).
  - `VetRemindersPage` — нагадування пацієнтів лікаря зі статусами, лише перегляд.
  - `PatientsPage` (`/vet/patients`) — пошук, фільтри, сторінки (усе на бекенді).
  - `RecordsPage`, `MedicalCardPage` (`/vet/records/:petId`) — історія, «Новий запис», «План лікування».
  - `PlansPage`, `PlanPage` (відмітки «Виконано»/«Пропущено»), `NewPlanPage` — зберегти можна лише після «Попереднього перегляду» тих самих призначень.
  - `components/vet/RecordForm` — бічна панель запису; «Завершити» відкриває її з прийомом. Щеплення — спільний `components/Vaccinations`.
  - Спільні `DoseRow`, `PetSwitch` — у `components/owner/`; стилі — `styles/pages.css`.
- `pages/admin/` (макет 07, стилі `styles/admin.css`, спільне — `components/admin/`: `Drawer`, `Pager`, `StatusTag`):
  - `AdminDashboard` — період «Тиждень/Місяць/Рік» (календарний), 5 ключових чисел, стовпчики прийомів по днях (для року — по місяцях), популярність послуг, завантаженість лікарів, останні прийоми; «Експорт звіту» веде на «Звіти» з тим самим періодом.
  - `UsersPage` — пошук, фільтр за роллю, «Додати лікаря» (панель), блокування/розблокування (себе заблокувати не можна).
  - `ServicesPage` — створення, зміна ціни/тривалості, «Вимкнути/Увімкнути» (видалення немає). Вимкнена послуга зникає в OWNER з `/services`, тож і з форми запису.
  - `AdminAppointmentsPage` — усі прийоми з фільтрами за датою, лікарем і статусом (`/reports/appointments`).
  - `ReportsPage` (`/admin/reports?from=&to=`) — звіт за період і «Завантажити CSV» (`api/client.download` додає токен).
  - Таблиці — `.a-row` зі стовпцями у `--cols`; нижче 900px рядок стає карткою, підписи беруться з `data-label`.
- Favicon — `public/favicon.svg` (логотип VetConnect).
- Списки з API читаються всіма сторінками (`list` в `api/clinic.ts`). Дати показуються за Europe/Kyiv.
- Дози відмічаються лише за сьогодні й минулі дні. Вільні слоти — з API (зайнятість тварини перевіряє POST).
- Фото тварини — `photo_url` з API; без нього картинка за видом (`PetPhoto.tsx`). Завантаження з прев'ю — у формі тварини.
- `src/assets/` — фото та іконки, експортовані з Figma.
- `VITE_API_TARGET` змінює адресу API для dev-сервера (типово http://localhost:8001).

## API

Усі шляхи під `/api`. Вхідні схеми наслідують `InputModel` (зайві поля → 422), PATCH — `PatchModel`.
Списки повертають `{items, total, limit, offset}` (`limit` 1–100, типово 20).

| Ресурс | Читання | Зміни | Фільтри |
|---|---|---|---|
| `/auth/register`, `/auth/login` | — | без токена; реєстрація створює лише OWNER | |
| `/users` | ADMIN | ADMIN: створення (типово VET), PATCH, деактивація (не себе) | role, is_active, search |
| `/users/vets` | усі | — (лише id та ім'я активних лікарів) | |
| `/pets` | OWNER свої; VET, ADMIN усі | створення й PATCH: OWNER свої, VET, ADMIN; видалення: OWNER своїх, ADMIN | owner_id, species, search |
| `/services` | усі (OWNER лише активні) | ADMIN | is_active, search |
| `/appointments` | OWNER своїх тварин; VET, ADMIN усі | створення: усі; PATCH: VET, ADMIN, OWNER лише скасовує SCHEDULED; видалення: ADMIN | pet_id, vet_id, status, date_from, date_to |
| `/appointments/available-slots` | усі | — | vet_id, date, service_id (усі обов'язкові) |
| `/medical-records` | як прийоми | створення: VET; PATCH: автор; видалення: автор або ADMIN | pet_id, vet_id, search |
| `/patients` | VET, ADMIN | — (тварини з останнім візитом і станом) | search (кличка, власник, чип, телефон), filter |
| `/treatment-plans/preview` | — | POST: VET, ADMIN; нічого не зберігає | |
| `/treatment-procedures` | як прийоми | PATCH (DONE/SKIPPED): OWNER своїх тварин, VET, ADMIN | date, pet_id, plan_id, plan_status |
| `/pets/{id}/photo` | статика `/media/pets/` (без токена) | POST: як PATCH тварини | |
| `/reminders` (+ `/test`, `/channels`, `/unread-count`, `/{id}/read`, `/read-all`) | OWNER свої; VET своїх пацієнтів; ADMIN усі | прочитано: лише OWNER, лише отримане IN_APP | status (повторюване), channel, pet_id, date_from, date_to (за `remind_at`), newest_first |
| `/auth/me` | усі | PATCH `notify_email`/`notify_telegram`, POST `/me/telegram/link`, DELETE `/me/telegram`: лише OWNER | |
| `/reports/dashboard`, `/reports/summary`, `/reports/summary.csv`, `/reports/appointments` | ADMIN | — | period; date_from, date_to; vet_id, status |
| `/treatment-plans` (+ `/{id}/prescriptions`) | як прийоми | створення: VET; PATCH і призначення: автор; видалення: автор або ADMIN | pet_id, vet_id, status |

Чужі для OWNER записи повертають 404, а не 403. Записи з пов'язаною історією не видаляються (409).

## Розклад прийомів (`services/scheduling.py`)

Налаштування: `CLINIC_TIMEZONE` (Europe/Kyiv), `CLINIC_OPEN` (09:00), `CLINIC_CLOSE` (18:00),
`SLOT_STEP_MINUTES` (15). `CLINIC_DAYS_OFF` ([7] — неділя).
Робочі години й дні — за місцевим часом клініки.

- Не можна записати в минуле (422); у вихідний, поза робочими годинами або не на сітці кроку (422).
- Накладка в лікаря або тварини (один прийом на один час) → 409 із зайнятим інтервалом. Прийоми впритул дозволені; CANCELLED час не займає.
- OWNER обов'язково вказує `service_id` і не задає `ends_at`; VET та ADMIN можуть задати `ends_at`.
- При зміні послуги тривалість перераховується; зміна лише статусу чи причини розклад не перевіряє.
- `available-slots` враховує лише зайнятість лікаря, бо не знає тварину.
- Перед перевіркою накладок блокуються рядки тварини та лікаря (захист від одночасних записів).
- Поточний час береться з `scheduling.now()`; тести його фіксують.

## Графік лікування (`services/treatment_schedule.py`)

Окремо від розкладу прийомів. Налаштування: `NIGHT_START` (23:00), `NIGHT_END` (07:00),
`PROCEDURE_MIN_GAP_MINUTES` (30), `MEDIA_DIR` (`backend/media`, не в git).

- Без `interval_hours` — одна процедура в `first_dose_at`; інакше `floor(duration_days × 24 / interval_hours)`
  (не менше однієї). Без тривалості — одна процедура й попередження. Понад 1000 на призначення → 422.
- Доза = вага × `dose_mg_per_kg`, до 0,1 мг; вага й норма зберігаються в процедурі. Без ваги — без дози.
  Зміна ваги тварини перераховує дози лише майбутніх PLANNED; виконані й прострочені не змінюються.
- Процедура вночі переноситься на кінець нічного вікна (`rescheduled`); збіги одного призначення зливаються.
- Перетини різних призначень (< N хв) і попередження повертає лише `preview`; час сам не змінюється.
- Процедури створюються разом із призначенням. При зміні назви, інтервалу, тривалості, першого прийому
  чи норми замінюються лише майбутні PLANNED. Призначення чи план з DONE/SKIPPED не видаляються (409).

## Прийом і медичний запис

- Запис: `complaints`, `examination`, `diagnosis` (обов'язковий), `weight_kg`, `recommendations`, `notes`.
- Запис з `appointment_id` переводить прийом у COMPLETED; не можна до початку прийому (422), для CANCELLED чи NO_SHOW (409).
- `weight_kg` при створенні стає вагою тварини й перераховує майбутні дози.
- COMPLETED і NO_SHOW — лише після початку прийому; NO_SHOW неможливий, якщо є запис.
- Помилкову неявку знімає VET/ADMIN: NO_SHOW → SCHEDULED, поки день прийому (за часом клініки) не минув; після — 422. Час початку при цьому в минулому, і це дозволено.

## Здоров'я тварини та послуги

- `Pet.allergies` (список рядків без повторів), `chronic_conditions`, `notes`; `PetRead.owner` — контакти власника (для лікаря).
- `preview` графіка попереджає, якщо алергія збігається з назвою призначення або є в ній окремим словом (без урахування регістру). Збереження плану не блокується.
- `Service.requires_reason`: без `Appointment.reason` запис на таку послугу → 422 (для всіх ролей). Seed вмикає його для «Прийом при захворюванні».
- Seed створює 7 послуг і деактивує старі демо-назви.

## Звіти (`services/reports.py`)

- Періоди — за місцевими датами клініки (`date_from`/`date_to` включно, 2000–2100); кінець раніше за початок → 422.
- «Прийоми» — усі, крім CANCELLED. Дохід — сума цін послуг лише COMPLETED. Частка неявок = NO_SHOW / (COMPLETED + NO_SHOW).
- `dashboard?period=week|month|year` — поточний календарний тиждень (пн–нд), місяць чи рік; зміна (%) порівнюється з попереднім таким самим періодом (`null`, якщо там було 0). «Нові пацієнти» — тварини, додані за період. `recent` — 6 останніх прийомів до кінця сьогодні.
- `summary.csv`: роздільник «;», десяткова кома, BOM для Excel; комірки, що починаються з `= + - @`, екрануються апострофом.
- `/reports/appointments` — прийоми з іменами тварини, власника, лікаря й послуги, новіші першими.

## Нагадування (`services/reminders.py`, `delivery.py`, `telegram.py`, `scheduler.py`)

- Один рядок `Reminder` = одна подія в одному каналі. Створює `sync_appointment` (за 24 год і за 2 год, лише SCHEDULED у майбутньому) і `sync_plan` (кожна PLANNED процедура активного плану — за 30 хв; щеплення — ще й за 3 дні). Виклики `sync_*` є в сервісах прийомів, медзаписів, плану й графіка; перенесення оновлює час, скасування/DONE/SKIPPED/завершений план → CANCELLED. Нагадування, час яких уже минув, не створюються; про той самий `event_at` вдруге не нагадують.
- Канали: IN_APP завжди; EMAIL, якщо `notify_email` і задано `SMTP_HOST`; TELEGRAM, якщо `notify_telegram`, чат підключено і є `TELEGRAM_BOT_TOKEN`. Зміна налаштувань, підключення чи відключення Telegram викликає `sync_owner`. Нагадування отримують лише OWNER.
- `process_due` (щохвилини з `scheduler.py`): PENDING з `remind_at <= now`, по одному з `FOR UPDATE SKIP LOCKED`, commit після кожного. Успіх → SENT (для IN_APP це просто позначка), помилка → `error`, `attempts`+1, до `REMINDER_MAX_RETRIES` (3) повторів із паузою `REMINDER_RETRY_MINUTES`×спроба; далі FAILED. Помилки без сенсу повторювати (`retry=False`) → FAILED одразу. Подія вже минула → CANCELLED, користувач заблокований → CANCELLED.
- Telegram: `/start <код>` у боті прив'язує чат (код одноразовий, 15 хв, у БД лише sha256); `/stop` відключає; один чат — один обліковий запис. Polling — потік у `telegram.Poller`; токен ніколи не потрапляє в тексти помилок.
- Без токена чи SMTP сервер запускається, канал вимкнено з попередженням. У тестах `SCHEDULER_ENABLED=false`, відправлення підмінюють (`delivery.send_email`, `telegram.send_message`).
- `POST /reminders/test` (OWNER): тестове повідомлення в усі ввімкнені канали (IN_APP, EMAIL, TELEGRAM) із результатом по кожному; не частіше разу на 30 с на користувача (429, ліміт у пам'яті процесу, рахується й після помилки). У списку нагадувань нічого не створює. У рядках списку біля часу — підпис «за 24 год / 2 год / 30 хв / 3 дні» (`LEAD` в `api/reminders.ts`).
- Дашборд адміна: `reminders_sent` (за `sent_at` у періоді), `reminders_failed`, `reminders_change`.
- Запускати один процес API: два процеси ділили б оновлення бота.

## Ролі та сутності

Ролі: ADMIN, VET, OWNER.

- User — користувач із роллю; `telegram_chat_id` для нагадувань у Telegram.
- Pet — тварина, належить OWNER; стать (MALE/FEMALE/UNKNOWN), унікальний мікрочип.
- Service — послуга клініки: назва, ціна, тривалість, `is_active`.
- Appointment — прийом тварини у VET, може посилатися на Service.
- MedicalRecord — запис у медичній картці (може стосуватися прийому).
- TreatmentPlan → TreatmentProcedure — план лікування та його процедури.
- Prescription — призначення в плані (MEDICATION/PROCEDURE/VACCINATION): доза, інтервал у годинах,
  тривалість у днях, час першого прийому. Процедури можуть посилатися на призначення
  (`prescription_id`, видаляються разом з ним).
- Reminder — нагадування власнику про прийом або процедуру; `kind` (APPOINTMENT_24H/APPOINTMENT_2H/PROCEDURE/VACCINATION), канал EMAIL/TELEGRAM/IN_APP,
  `event_at`, `attempts`, `retry_at`, `read_at`, `error` — текст помилки відправлення.

## Правила

- Кожна зміна моделей — нова міграція Alembic; застосовані міграції не редагуються.
- Переліки зберігаються як VARCHAR + CHECK. Autogenerate не помічає змін CHECK:
  після додавання значення переліку напишіть зміну обмеження в міграції вручну.
- Дати й час — `timestamptz`, у коді лише timezone-aware (UTC).
- Права доступу перевіряє бекенд (`require_roles` і перевірка власника даних у сервісах);
  `ProtectedRoute` на фронтенді лише для зручності.
- Сервіс робить `flush`, `commit` — той, хто викликає.
- Тексти інтерфейсу й повідомлення про помилки — українською.
- Секрети тільки в `backend/.env` (не в git).

## Стан

Готово: міграції 0001–0006, нагадування (APScheduler, IN_APP/EMAIL/Telegram, перегляд для лікаря, лічильник на дашборді адміна), звіти й кабінет адміністратора, графік лікування, фото тварин (API), seed, JWT і ролі, реєстрація власника, CRUD з таблиці вище з тестами
на кожен роутер, розклад прийомів і вільні слоти; на фронтенді каркас усіх кабінетів, вхід із реєстрацією, кабінет власника, кабінет лікаря (крім створення пацієнта).

Ще ні: створення пацієнта лікарем, нагадування для лікаря (вони лише дивляться), SMS.
