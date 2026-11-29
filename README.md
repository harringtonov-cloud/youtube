# AI Editor (подборки Shorts)

Ищет свежие Shorts по теме, режет лучшие моменты, собирает подборку 9:16.
Работа идёт в GitHub Actions (`.github/workflows/ai-editor.yml`), готовое видео попадает в Releases.
`app.py` — страница с кнопкой для Render (Build: `pip install -r requirements.txt`, Start: `gunicorn app:app`).

Секреты репозитория: `YT_API_KEY` (обязательно), `GEMINI_API_KEY`, `YT_COOKIES` (необязательно).
Переменные Render: `GH_TOKEN`, `GH_REPO=harringtonov-cloud/youtube`, `APP_PASSWORD`.

## Запуск на телефоне (Termux или UserLAnd)

YouTube блокирует серверы GitHub/Render, но не мобильный интернет, поэтому видео из YouTube делаются на самом телефоне:

```
pkg update -y && pkg install -y git
termux-setup-storage
git clone https://github.com/harringtonov-cloud/youtube ai
cd ai
bash phone_run.sh "funny fails" 5
```
Готовое видео сохраняется в Movies (галерея), рядом лежит .txt со списком источников.
