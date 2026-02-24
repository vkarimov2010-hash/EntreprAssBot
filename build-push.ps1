# Сборка и публикация образов на Docker Hub
# Использование:
#   .\build-push.ps1                    # сборка и пуш (DOCKERHUB_USER из .env)
#   .\build-push.ps1 -BuildOnly         # только сборка
#   .\build-push.ps1 -User myusername    # указать пользователя явно

param(
    [switch]$BuildOnly,
    [string]$User = ""
)

if ($User) {
    $env:DOCKERHUB_USER = $User
} elseif (-not $env:DOCKERHUB_USER) {
    if (Test-Path .env) {
        Get-Content .env | ForEach-Object {
            if ($_ -match '^\s*DOCKERHUB_USER\s*=\s*(.+)$') {
                $env:DOCKERHUB_USER = $matches[1].Trim()
            }
        }
    }
}

if (-not $env:DOCKERHUB_USER) {
    Write-Error "Задайте DOCKERHUB_USER в .env или передайте -User myusername"
    exit 1
}

$tag = "${env:DOCKERHUB_USER}/entrepbot-fastapi:latest"
$tagAdmin = "${env:DOCKERHUB_USER}/entrepbot-streamlit:latest"

Write-Host "Building entrepbot-fastapi..." -ForegroundColor Cyan
docker build -t $tag -f app/Dockerfile .

Write-Host "Building entrepbot-streamlit..." -ForegroundColor Cyan
docker build -t $tagAdmin -f admin/Dockerfile .

if ($BuildOnly) {
    Write-Host "Build complete. Images: $tag, $tagAdmin" -ForegroundColor Green
    exit 0
}

Write-Host "Pushing to Docker Hub..." -ForegroundColor Cyan
docker push $tag
docker push $tagAdmin
Write-Host "Done." -ForegroundColor Green
