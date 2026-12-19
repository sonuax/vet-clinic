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
| OWNER | owner@example.com | Owner123! |

Лише для локальної розробки.

## Тести та перевірки

```bash
cd backend && source .venv/bin/activate
pytest            # потрібна запущена БД; тести створюють окрему базу vet_clinic_test
alembic check     # чи відповідають моделі міграціям

cd ../frontend
npm run build     # перевірка типів і збірка
```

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
