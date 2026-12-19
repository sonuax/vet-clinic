# CLAUDE.md

## Проєкт

Курсова робота: «Веб-орієнтована система управління ветеринарною клінікою з модулем
автоматизованих нагадувань та планування лікування». Монорепо: `backend/`, `frontend/`, `docs/`.

Стек: Python 3.12, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL (docker compose), JWT;
React, TypeScript, Vite. APScheduler буде додано пізніше для нагадувань.

## Команди

Повний список у README.md. Порти: БД 5433, API 8001, фронтенд 5173.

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
- `pages/owner/` — головна власника. Дози «Сьогодні» — з `/treatment-procedures`, кнопка «Виконано».
- Фото тварини — `photo_url` з API; без нього картинка за видом (`PetPhoto.tsx`). Завантаження в UI ще немає.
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
| `/treatment-plans/preview` | — | POST: VET, ADMIN; нічого не зберігає | |
| `/treatment-procedures` | як прийоми | PATCH (DONE/SKIPPED): OWNER своїх тварин, VET, ADMIN | date, pet_id, plan_id, plan_status |
| `/pets/{id}/photo` | статика `/media/pets/` (без токена) | POST: як PATCH тварини | |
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
- Reminder — нагадування користувачу про прийом або процедуру; канал EMAIL/TELEGRAM/IN_APP
  (типово IN_APP), `error` — текст помилки відправлення.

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

Готово: міграції 0001–0003, графік лікування, фото тварин (API), seed, JWT і ролі, реєстрація власника, CRUD з таблиці вище з тестами
на кожен роутер, розклад прийомів і вільні слоти; на фронтенді каркас усіх кабінетів, вхід із реєстрацією, головна власника.

Ще ні: нагадування з APScheduler (`services/reminders.py`), звіти (роутери `reminders` і `reports` порожні),
решта вкладок (зараз заглушки), кабінети лікаря й адміністратора.
