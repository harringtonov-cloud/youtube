"""Веб-страница: вводишь тему, жмёшь кнопку, получаешь готовое видео.
Запускает GitHub Actions и показывает последние результаты из Releases.

Переменные окружения на Render:
  GH_TOKEN      fine-grained токен GitHub с правом Actions: Read and write для репозитория
  GH_REPO       например harringtonov-cloud/youtube
  APP_PASSWORD  пароль, чтобы чужие не тратили твои минуты
"""
import hmac
import html
import json
import os
import urllib.request

from flask import Flask, request

app = Flask(__name__)
REPO = os.environ.get("GH_REPO", "harringtonov-cloud/youtube")
TOKEN = os.environ.get("GH_TOKEN", "")
PASSWORD = os.environ.get("APP_PASSWORD", "")

PAGE = """<!doctype html><html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>AI Editor</title>
<style>body{{font-family:system-ui;max-width:560px;margin:0 auto;padding:16px;background:#111;color:#eee}}
input,select,button{{width:100%;padding:12px;margin:6px 0;font-size:16px;border-radius:8px;border:0;box-sizing:border-box}}
button{{background:#e53935;color:#fff;font-weight:700}}video{{width:100%;border-radius:8px}}
.card{{background:#1c1c1c;padding:12px;border-radius:10px;margin:12px 0}}a{{color:#6cf}}</style></head><body>
<h2>AI Editor</h2>{msg}
<form method="post" action="/run">
<input name="topic" placeholder="Тема: funny cats, football fails..." required>
<select name="count"><option>3</option><option selected>5</option><option>8</option></select>
<select name="source"><option value="pixabay">Источник: Pixabay</option>
<option value="pexels">Источник: Pexels</option></select>
<select name="cc_only" style="display:none"><option value="true">Только Creative Commons (безопасно)</option>
<option value="false">Любые видео (риск жалоб)</option></select>
<input name="password" type="password" placeholder="Пароль" required>
<button>Сделать видео</button></form>
<p>Сборка занимает 3–8 минут. Обнови страницу позже.</p>{videos}</body></html>"""


def gh(path, data=None, token=True):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "ai-editor"}
    if token and TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(f"https://api.github.com{path}", body, headers)
    with urllib.request.urlopen(req, timeout=20) as r:
        raw = r.read()
        return json.loads(raw) if raw else {}


def videos_html():
    try:
        releases = gh(f"/repos/{REPO}/releases?per_page=6", token=False)
    except Exception:
        return "<p>Не удалось загрузить список.</p>"
    out = []
    for rel in releases:
        mp4 = next((a["browser_download_url"] for a in rel.get("assets", []) if a["name"].endswith(".mp4")), None)
        if not mp4:
            continue
        out.append(f'<div class="card"><b>{html.escape(rel["name"] or rel["tag_name"])}</b>'
                   f'<video controls preload="metadata" src="{mp4}"></video>'
                   f'<p><a href="{mp4}">Скачать</a> · <a href="{rel["html_url"]}">Источники</a></p></div>')
    return "".join(out) or "<p>Пока нет готовых видео.</p>"


def render(msg=""):
    return PAGE.format(msg=msg, videos=videos_html())


@app.get("/api/health")
def health():
    return "ok"


@app.get("/")
def index():
    return render()


@app.post("/run")
def run_job():
    if not PASSWORD or not hmac.compare_digest(request.form.get("password", ""), PASSWORD):
        return render("<p>Неверный пароль.</p>"), 403
    topic = request.form.get("topic", "").strip()[:80]
    count = request.form.get("count", "5")
    cc_only = "false" if request.form.get("cc_only") == "false" else "true"
    if count not in {"3", "5", "8"}:
        count = "5"
    source = "pexels" if request.form.get("source") == "pexels" else "pixabay"
    try:
        gh(f"/repos/{REPO}/actions/workflows/ai-editor.yml/dispatches",
           {"ref": "main", "inputs": {"topic": topic, "count": count, "cc_only": cc_only, "source": source}})
    except Exception as e:
        return render(f"<p>Ошибка запуска: {html.escape(str(e))}</p>"), 500
    return render("<p>Запущено. Видео появится ниже через несколько минут.</p>")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
