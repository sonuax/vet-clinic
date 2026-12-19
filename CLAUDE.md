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
- `services/` — уся бізнес-логіка та запити до БД. Не залежать від FastAPI.
- `models/` — SQLAlchemy 2 (`Mapped`, `mapped_column`); переліки в `models/enums.py`.
- `schemas/` — Pydantic; моделі SQLAlchemy не віддаються назовні без схеми.
- `core/` — налаштування, паролі й JWT, залежності `CurrentUser`, `require_roles(...)`.
- Frontend: запити лише через `src/api/`, сесія в `context/AuthContext`, сторінки в `pages/<роль>/`.

## Ролі та сутності

Ролі: ADMIN, VET, OWNER.

- User — користувач із роллю.
- Pet — тварина, належить OWNER.
- Appointment — прийом тварини у VET.
- MedicalRecord — запис у медичній картці (може стосуватися прийому).
- TreatmentPlan → TreatmentProcedure — план лікування та його процедури.
- Reminder — нагадування користувачу про прийом або процедуру.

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

Готово: моделі, міграція 0001, seed, вхід за JWT, перевірка ролей, `GET /api/users` (ADMIN),
сторінка входу, три порожні кабінети.

Ще ні: CRUD для тварин, прийомів, карток і планів лікування (роутери порожні),
`services/scheduling.py`, `services/reminders.py` з APScheduler, звіти.
