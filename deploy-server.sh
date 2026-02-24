#!/bin/bash
# Скрипт для развёртывания на сервере — создаёт нужные файлы и запускает
# Использование: curl -sL <url> | bash   или   ./deploy-server.sh

set -e
DIR="${HOME}/entrepbot"
mkdir -p "$DIR" && cd "$DIR"

cat > docker-compose.prod.yml << 'COMPOSE'
services:
  postgres:
    image: postgres:15-alpine
    container_name: entrepbot_postgres
    env_file: .env
    environment:
      POSTGRES_DB: ${POSTGRES_DB:-entrepreneur_bot}
      POSTGRES_USER: ${POSTGRES_USER:-postgres}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:-postgres}
    volumes:
      - postgres_data:/var/lib/postgresql/data
    ports:
      - "5432:5432"
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U postgres"]
      interval: 5s
      timeout: 5s
      retries: 5

  qdrant:
    image: qdrant/qdrant:v1.7.4
    container_name: entrepbot_qdrant
    ports:
      - "6333:6333"
      - "6334:6334"
    volumes:
      - qdrant_data:/qdrant/storage

  fastapi:
    image: ${DOCKERHUB_USER:-entrepbot}/entrepbot-fastapi:latest
    container_name: entrepbot_fastapi
    env_file: .env
    environment:
      BOT_TOKEN: ${BOT_TOKEN:-}
      WEBHOOK_URL: ${WEBHOOK_URL:-}
      QDRANT_HOST: qdrant
      QDRANT_PORT: 6333
      POSTGRES_HOST: postgres
      POSTGRES_PORT: 5432
      POSTGRES_DB: ${POSTGRES_DB:-entrepreneur_bot}
      POSTGRES_USER: ${POSTGRES_USER:-postgres}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:-postgres}
      EMBEDDING_MODEL: ${EMBEDDING_MODEL:-intfloat/multilingual-e5-small}
    ports:
      - "8000:8000"
    healthcheck:
      test: ["CMD-SHELL", "curl -f http://localhost:8000/health || exit 1"]
      interval: 5s
      timeout: 5s
      retries: 30
      start_period: 60s
    depends_on:
      postgres:
        condition: service_healthy
      qdrant:
        condition: service_started

  streamlit:
    image: ${DOCKERHUB_USER:-entrepbot}/entrepbot-streamlit:latest
    container_name: entrepbot_streamlit
    environment:
      FASTAPI_URL: http://fastapi:8000
    ports:
      - "8501:8501"
    depends_on:
      fastapi:
        condition: service_healthy

volumes:
  postgres_data:
  qdrant_data:
COMPOSE

if [[ ! -f .env ]]; then
  cat > .env << 'ENV'
DOCKERHUB_USER=vlad606
BOT_TOKEN=
WEBHOOK_URL=
YANDEXGPT_API_KEY=
YANDEXGPT_FOLDER_ID=
POSTGRES_DB=entrepreneur_bot
POSTGRES_USER=postgres
POSTGRES_PASSWORD=postgres
EMBEDDING_MODEL=intfloat/multilingual-e5-small
SUPPORT_PHONE=+7 (34767) 5-00-00
SYSADMIN_PASSWORD=
ENV
  echo "Создан .env — отредактируйте: BOT_TOKEN, WEBHOOK_URL, POSTGRES_PASSWORD"
fi

echo "Файлы: $DIR/docker-compose.prod.yml, $DIR/.env"
echo "Запуск: docker compose -f docker-compose.prod.yml pull && docker compose -f docker-compose.prod.yml up -d"
