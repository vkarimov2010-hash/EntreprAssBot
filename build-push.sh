#!/bin/bash
# Сборка и публикация образов на Docker Hub
# Использование:
#   ./build-push.sh              # сборка и пуш (DOCKERHUB_USER из .env)
#   ./build-push.sh --build-only # только сборка
#   DOCKERHUB_USER=myuser ./build-push.sh

set -e

BUILD_ONLY=false
if [[ "$1" == "--build-only" ]]; then
    BUILD_ONLY=true
fi

if [[ -z "$DOCKERHUB_USER" ]] && [[ -f .env ]]; then
    export DOCKERHUB_USER=$(grep -E '^\s*DOCKERHUB_USER\s*=' .env | cut -d= -f2 | tr -d ' ')
fi

if [[ -z "$DOCKERHUB_USER" ]]; then
    echo "Error: Set DOCKERHUB_USER in .env or: DOCKERHUB_USER=your_username ./build-push.sh"
    exit 1
fi

TAG="${DOCKERHUB_USER}/entrepbot-fastapi:latest"
TAG_ADMIN="${DOCKERHUB_USER}/entrepbot-streamlit:latest"

echo "Building entrepbot-fastapi..."
docker build -t "$TAG" -f app/Dockerfile .

echo "Building entrepbot-streamlit..."
docker build -t "$TAG_ADMIN" -f admin/Dockerfile .

if $BUILD_ONLY; then
    echo "Build complete. Images: $TAG, $TAG_ADMIN"
    exit 0
fi

echo "Pushing to Docker Hub..."
docker push "$TAG"
docker push "$TAG_ADMIN"
echo "Done."
