# Помощник предпринимателя — Telegram-бот

Чат-бот-консультант для предпринимателей г. Октябрьский. Отвечает на вопросы на основе загруженных документов (постановления, условия грантов, регламенты) с использованием RAG-подхода.

## Технологический стек

- **Backend**: Python 3.11+, FastAPI
- **БД**: PostgreSQL, SQLAlchemy, Alembic
- **Векторная БД**: Qdrant
- **Эмбеддинги**: intfloat/multilingual-e5-small (sentence-transformers)
- **LLM**: YandexGPT API (с mock-режимом при отсутствии ключа)
- **Telegram**: aiogram 3.x
- **Админ-панель**: Streamlit
- **Контейнеризация**: Docker, docker-compose

## Быстрый старт

### 1. Клонирование и настройка

```bash
cd EntrepBot
cp .env.example .env
```

Отредактируйте `.env` и укажите:
- `BOT_TOKEN` — токен бота от @BotFather
- `WEBHOOK_URL` — публичный URL (ngrok и т.п.) или **оставьте пустым** для режима polling (без туннеля)
- `POSTGRES_PASSWORD` — пароль PostgreSQL
- `YANDEXGPT_API_KEY`, `YANDEXGPT_FOLDER_ID` — для полноценной работы LLM (опционально, есть mock)
- `SYSADMIN_PASSWORD` — пароль для вкладки «Настройки системы» (промпт, контакты). Оставьте пустым, чтобы скрыть вкладку.

### 2. Запуск через Docker

**Важно:** Запускайте из корня проекта, чтобы подхватился `.env`:

```bash
cd EntrepBot
docker compose --env-file .env up -d
```

Или просто `docker compose up -d` — compose автоматически загружает `.env` из текущей директории.

Сервисы:
- **PostgreSQL** — порт 5432
- **Qdrant** — порт 6333
- **FastAPI** — порт 8000
- **Streamlit (админка)** — порт 8501

### 3. Первый запуск

1. Дождитесь готовности сервисов (миграции выполняются автоматически).
2. Откройте админ-панель: http://localhost:8501
3. Загрузите документ (PDF/DOCX/TXT) через раздел «Загрузка документа» (дата в формате ДД.ММ.ГГГГ, можно указать папку).
4. Проверьте поиск в разделе «Поиск / Тестирование».
5. Настройте webhook для Telegram (указывается в `WEBHOOK_URL`). При старте FastAPI автоматически устанавливает webhook.

### Режим polling (без ngrok)

Если ngrok недоступен (блокировка IP, санкции и т.п.), используйте **режим polling** — туннель не нужен:

1. В `.env` оставьте `WEBHOOK_URL` пустым или закомментируйте строку
2. Перезапустите FastAPI: `docker compose restart fastapi`
3. Бот будет получать обновления через long polling

### Тестирование с ngrok (без перезапуска контейнеров)

При каждом новом запуске ngrok выдаёт новый URL. Чтобы не пересобирать контейнеры:

1. Запустите ngrok: `ngrok http 8000`
2. Скопируйте HTTPS-URL (например, `https://xxx.ngrok-free.app`)
3. Обновите webhook одним запросом:
   ```bash
   # Bash / PowerShell
   curl -X PUT http://localhost:8000/admin/webhook -H "Content-Type: application/json" -d "{\"url\": \"https://xxx.ngrok-free.app\"}"
   # PowerShell (альтернатива)
   Invoke-RestMethod -Uri http://localhost:8000/admin/webhook -Method Put -ContentType "application/json" -Body '{"url":"https://xxx.ngrok-free.app"}'
   ```
4. Проверьте статус: `curl http://localhost:8000/admin/webhook`

### 4. Локальный запуск (без Docker)

```bash
# Терминал 1: PostgreSQL и Qdrant (через Docker)
docker-compose up -d postgres qdrant

# Терминал 2: FastAPI
cd app && pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# Терминал 3: Streamlit
cd admin && pip install -r requirements.txt
streamlit run app.py --server.port 8501
```

Убедитесь, что в `.env` указаны `POSTGRES_HOST=localhost`, `QDRANT_HOST=localhost`.

## Структура проекта

```
├── app/                    # FastAPI приложение
│   ├── api/                # Эндпоинты (admin, bot, webhook)
│   ├── core/               # Конфиг, БД
│   ├── models/             # SQLAlchemy модели
│   ├── services/           # RAG, эмбеддинги, LLM, документы
│   ├── bot/                # aiogram handlers
│   └── migrations/         # Alembic
├── admin/                  # Streamlit админ-панель
├── docker-compose.yml
├── alembic.ini
└── .env.example
```

## API

| Метод | Путь | Описание |
|-------|------|----------|
| POST | `/webhook` | Telegram webhook |
| POST | `/admin/documents/upload` | Загрузка документа (дата ДД.ММ.ГГГГ, папка) |
| GET | `/admin/documents` | Список документов (`?folder=`, `?is_active=`) |
| GET | `/admin/folders` | Список папок |
| GET | `/admin/documents/check-similar?filename=...` | Проверка похожих имён перед загрузкой |
| PATCH | `/admin/documents/{id}/folder` | Изменить папку документа |
| PATCH | `/admin/documents/{id}/toggle` | Активация/деактивация |
| DELETE | `/admin/documents/{id}` | Удаление |
| GET | `/admin/search?query=...` | Поиск и тест |
| GET | `/admin/settings/status` | Включена ли вкладка сисадмина |
| POST | `/admin/settings/verify` | Проверка пароля сисадмина |
| GET | `/admin/settings` | Настройки (заголовок `X-Admin-Password`) |
| PUT | `/admin/settings` | Обновить промпт и контакты (заголовок `X-Admin-Password`) |
| PUT | `/admin/webhook` | Обновить webhook URL (без перезапуска) |
| GET | `/admin/webhook` | Текущий webhook |
| POST | `/chat/query` | Обработка запроса пользователя |

## Возможности админ-панели

- **Загрузка документа**: PDF, DOCX, TXT; дата ДД.ММ.ГГГГ; папка, категория, теги
- **Проверка дубликатов**: при выборе файла — предупреждение о похожих документах
- **Управление документами**: фильтр по папке, категории, тегам; перемещение между папками
- **Настройки системы** (при `SYSADMIN_PASSWORD`): редактирование промпта бота и телефона поддержки

## Критерии готовности

- [x] Загрузка PDF через Streamlit → документ в Qdrant и PostgreSQL
- [x] Деактивация документа → не участвует в поиске
- [x] Вопрос в Telegram → ответ на основе документов
- [x] Ответ содержит ссылку на документ
- [x] При отсутствии информации — вежливый отказ и контакты

## Устранение неполадок

**Страница localhost:8501 не открывается:**
1. Убедитесь, что все контейнеры запущены: `docker-compose ps`
2. Перезапустите стек: `docker-compose down && docker-compose up -d`
3. Попробуйте `http://127.0.0.1:8501` вместо `localhost`
4. Проверьте, что порт 8501 свободен: `netstat -an | findstr 8501` (Windows)

**Streamlit запускается отдельно (без FastAPI):**
```bash
cd admin && pip install -r requirements.txt && streamlit run app.py
```
Админка откроется на http://localhost:8501. API-запросы будут падать, пока FastAPI не запущен.

---

## Публикация на Docker Hub

### Подготовка

1. Создайте репозитории на [hub.docker.com](https://hub.docker.com): `entrepbot-fastapi`, `entrepbot-streamlit`
2. Добавьте в `.env`: `DOCKERHUB_USER=ваш_username`
3. Войдите: `docker login`

### Сборка и пуш

```cmd
REM Windows (CMD) — не требует изменения политики PowerShell
build-push.cmd
```

```powershell
# PowerShell (если разрешено выполнение скриптов)
.\build-push.ps1
```

```bash
# Bash / WSL
./build-push.sh
```

Только сборка (без пуша): `build-push.cmd --build-only` или `.\build-push.ps1 -BuildOnly` или `./build-push.sh --build-only`

### Развёртывание из Docker Hub

```bash
cp .env.example .env
# Отредактируйте .env, добавьте DOCKERHUB_USER=ваш_username
docker compose -f docker-compose.prod.yml pull
docker compose -f docker-compose.prod.yml up -d
```

---

## Переменные окружения

См. `.env.example`. Основные:
- `BOT_TOKEN`, `WEBHOOK_URL` — Telegram
- `DOCKERHUB_USER` — для Docker Hub (публикация и развёртывание из образов)
- `YANDEXGPT_API_KEY`, `YANDEXGPT_FOLDER_ID` — LLM (опционально)
- `QDRANT_HOST`, `QDRANT_PORT`
- `POSTGRES_*`
- `FASTAPI_URL` — для Streamlit (по умолчанию `http://localhost:8000`, в Docker — `http://fastapi:8000`)
- `SYSADMIN_PASSWORD` — пароль для вкладки «Настройки системы» (оставьте пустым, чтобы скрыть)
