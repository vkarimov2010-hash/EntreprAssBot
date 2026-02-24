# Выгрузка проекта на GitHub

## 1. Создайте репозиторий на GitHub

1. Откройте https://github.com/new
2. Название: `EntrepBot` (или другое)
3. Описание: `Помощник предпринимателя — Telegram-бот для г. Октябрьский`
4. Выберите **Public**
5. **Не** ставьте галочки "Add README", "Add .gitignore" — репозиторий должен быть пустым
6. Нажмите **Create repository**

## 2. Выполните команды в терминале

Откройте PowerShell в папке проекта и выполните:

```powershell
cd C:\MyCursorProjects\EntrepBot

# Инициализация (если ещё не сделано)
git init

# Добавить все файлы
git add .

# Первый коммит
git commit -m "Initial commit: EntrepBot — помощник предпринимателя"

# Переименовать ветку в main (если нужно)
git branch -M main

# Добавить удалённый репозиторий (замените YOUR_USERNAME на ваш GitHub username)
git remote add origin https://github.com/YOUR_USERNAME/EntrepBot.git

# Отправить на GitHub
git push -u origin main
```

## 3. Если репозиторий уже создан с README

```powershell
git pull origin main --allow-unrelated-histories
git push -u origin main
```

## 4. Проверка .gitignore

Убедитесь, что в репозиторий **не** попадут:
- `.env` (секреты)
- `postgres_backup.sql` (дамп БД)
- `__pycache__/`, `venv/` и т.п.
