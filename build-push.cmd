@echo off
setlocal enabledelayedexpansion
REM Сборка и публикация образов на Docker Hub
REM Использование: build-push.cmd [--build-only]

set BUILD_ONLY=0
if "%1"=="--build-only" set BUILD_ONLY=1

if defined DOCKERHUB_USER goto :build
if exist .env (
    for /f "tokens=2 delims==" %%a in ('findstr /r "^DOCKERHUB_USER=" .env 2^>nul') do set DOCKERHUB_USER=%%a
    set DOCKERHUB_USER=!DOCKERHUB_USER: =!
)
if not defined DOCKERHUB_USER (
    echo Error: Add DOCKERHUB_USER=your_username to .env
    exit /b 1
)

:build
set TAG=%DOCKERHUB_USER%/entrepbot-fastapi:latest
set TAG_ADMIN=%DOCKERHUB_USER%/entrepbot-streamlit:latest

echo Building entrepbot-fastapi...
docker build -t %TAG% -f app/Dockerfile .

echo Building entrepbot-streamlit...
docker build -t %TAG_ADMIN% -f admin/Dockerfile .

if %BUILD_ONLY%==1 (
    echo Build complete. Images: %TAG%, %TAG_ADMIN%
    exit /b 0
)

echo Pushing to Docker Hub...
docker push %TAG%
docker push %TAG_ADMIN%
echo Done.
