"""AI-редактор Shorts: ищет быстрорастущие Shorts, режет лучшие моменты и собирает подборку 9:16.

Переменные окружения:
  YT_API_KEY      необязательно. Ключ YouTube Data API v3. Без него поиск идёт через yt-dlp
  PEXELS_API_KEY  ключ Pexels (бесплатно). Нужен для SOURCE=pexels: стоковые видео без блокировок
  PIXABAY_API_KEY ключ Pixabay (бесплатно). Нужен для SOURCE=pixabay
  RANKING         "true" = номера #N на клипах (формат «рейтинг»)
  SOURCE          "pexels" | "pixabay" | "youtube" (по умолчанию: pexels или pixabay, смотря какой ключ задан)
  VIDEO_URLS      необязательно. Ссылки/ID через запятую: тогда поиск пропускается
  TOPIC           тема поиска (по умолчанию "funny moments")
  COUNT           сколько клипов склеить (по умолчанию 5)
  SEG             длина куска из каждого клипа, сек (по умолчанию 8)
  CC_ONLY         "true" = только видео с лицензией Creative Commons (по умолчанию true)
  GEMINI_API_KEY  необязательно. Бесплатный ключ Google AI Studio для придумывания заголовка
  YT_COOKIES      необязательно. Содержимое cookies.txt, если YouTube просит войти
"""
import datetime
import json
import os
import random
import re
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request

API_KEY = os.environ.get("YT_API_KEY", "")
TOPIC = os.environ.get("TOPIC", "funny moments").strip() or "funny moments"
COUNT = int(os.environ.get("COUNT", "5"))
SEG = float(os.environ.get("SEG", "8"))
CC_ONLY = os.environ.get("CC_ONLY", "true").lower() == "true"
VIDEO_URLS = [u.strip() for u in os.environ.get("VIDEO_URLS", "").replace("\n", ",").split(",") if u.strip()]
PEXELS_KEY = os.environ.get("PEXELS_API_KEY", "")
PIXABAY_KEY = os.environ.get("PIXABAY_API_KEY", "")
SOURCE = os.environ.get("SOURCE", "").strip().lower() or (
    "pexels" if PEXELS_KEY else "pixabay" if PIXABAY_KEY else "youtube")
GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.0-flash")


def find_font():
    for f in (os.environ.get("FONT", ""), "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
              "/system/fonts/Roboto-Bold.ttf", "/system/fonts/Roboto-Regular.ttf",
              "/system/fonts/DroidSans-Bold.ttf", "/system/fonts/DroidSans.ttf",
              "/data/data/com.termux/files/usr/share/fonts/TTF/DejaVuSans-Bold.ttf"):
        if f and os.path.exists(f):
            return f
    return None


FONT = find_font()
RANKING = os.environ.get("RANKING", "").lower() == "true"

WORK = "work"
OUT = "out"
os.makedirs(WORK, exist_ok=True)
os.makedirs(OUT, exist_ok=True)


def run(cmd, **kw):
    print("+", " ".join(str(c) for c in cmd), flush=True)
    return subprocess.run(cmd, check=True, **kw)


def api(endpoint, params):
    params = dict(params, key=API_KEY)
    url = f"https://www.googleapis.com/youtube/v3/{endpoint}?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(url, timeout=30) as r:
        return json.load(r)


def iso_to_sec(d):
    m = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", d)
    h, mi, s = (int(x) if x else 0 for x in m.groups())
    return h * 3600 + mi * 60 + s


def ytdlp_json(args):
    cmd = ["yt-dlp", "-J", "--no-warnings"] + args
    if os.path.exists("cookies.txt"):
        cmd += ["--cookies", "cookies.txt"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr[-600:])
        return None
    return json.loads(r.stdout)


def norm(e):
    return {"id": e["id"], "title": e.get("title") or e["id"],
            "channel": e.get("channel") or e.get("uploader") or "?",
            "duration": int(e.get("duration") or 60), "views": int(e.get("view_count") or 0), "vph": 0}


def videos_from_urls():
    """Режим без API: берём ссылки, которые ты дал сам."""
    result = []
    for u in VIDEO_URLS:
        info = ytdlp_json(["--no-playlist", u if u.startswith("http") else f"https://www.youtube.com/watch?v={u}"])
        if info:
            result.append(norm(info))
    return result


def search_ytdlp():
    """Режим без API: поиск через yt-dlp. Лицензию (Creative Commons) и дату этот режим не проверяет."""
    print("ВНИМАНИЕ: поиск без API, лицензия видео не проверяется.")
    info = ytdlp_json(["--flat-playlist", f"ytsearch30:{TOPIC} shorts"])
    entries = (info or {}).get("entries") or []
    result = [norm(e) for e in entries if e and e.get("id") and 5 <= int(e.get("duration") or 0) <= 60]
    result.sort(key=lambda x: x["views"], reverse=True)
    return result


def find_videos():
    """Ищем свежие короткие видео и сортируем по VPH (просмотры в час)."""
    since = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
    params = {
        "part": "snippet", "q": TOPIC + " shorts", "type": "video", "videoDuration": "short",
        "order": "viewCount", "publishedAfter": since, "maxResults": 50,
    }
    if CC_ONLY:
        params["videoLicense"] = "creativeCommon"
    ids = [i["id"]["videoId"] for i in api("search", params).get("items", [])]
    if not ids:
        sys.exit("Ничего не найдено. Попробуй другую тему или CC_ONLY=false.")
    items = api("videos", {"part": "contentDetails,statistics,snippet", "id": ",".join(ids)}).get("items", [])
    now = datetime.datetime.now(datetime.timezone.utc)
    result = []
    for v in items:
        dur = iso_to_sec(v["contentDetails"]["duration"])
        if dur > 60 or dur < 5:
            continue
        pub = datetime.datetime.fromisoformat(v["snippet"]["publishedAt"].replace("Z", "+00:00"))
        hours = max((now - pub).total_seconds() / 3600, 1)
        views = int(v["statistics"].get("viewCount", 0))
        result.append({
            "id": v["id"], "title": v["snippet"]["title"], "channel": v["snippet"]["channelTitle"],
            "duration": dur, "views": views, "vph": views / hours,
        })
    result.sort(key=lambda x: x["vph"], reverse=True)
    return result


def pexels_get(url):
    req = urllib.request.Request(url, headers={"Authorization": PEXELS_KEY, "User-Agent": "ai-editor"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def pexels_pick_file(files):
    """Выбираем вертикальный mp4 ближе всего к Full HD."""
    mp4 = [f for f in files if f.get("file_type") == "video/mp4" and f.get("link")]
    portrait = [f for f in mp4 if (f.get("height") or 0) > (f.get("width") or 0)] or mp4
    if not portrait:
        return None
    return min(portrait, key=lambda f: abs((f.get("height") or 0) - 1920))["link"]


def search_pexels():
    """Стоковые видео Pexels: бесплатные, лицензия разрешает использование без указания автора."""
    q = urllib.parse.urlencode({"query": TOPIC, "orientation": "portrait", "per_page": 40})
    data = pexels_get(f"https://api.pexels.com/videos/search?{q}")
    result = []
    for v in data.get("videos", []):
        link = pexels_pick_file(v.get("video_files", []))
        if not link or not (3 <= int(v.get("duration") or 0) <= 60):
            continue
        result.append({"id": f"px{v['id']}", "title": f"{TOPIC} #{v['id']}",
                       "channel": (v.get("user") or {}).get("name", "Pexels"),
                       "duration": int(v["duration"]), "views": 0, "vph": 0,
                       "file": link, "page": v.get("url", "https://www.pexels.com")})
    random.shuffle(result)  # каждый запуск даёт разную подборку
    return result


def pixabay_get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "ai-editor"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def search_pixabay():
    """Стоковые видео Pixabay: бесплатные, лицензия Pixabay разрешает использование."""
    q = urllib.parse.urlencode({"key": PIXABAY_KEY, "q": TOPIC, "per_page": 50, "safesearch": "true"})
    data = pixabay_get(f"https://pixabay.com/api/videos/?{q}")
    result = []
    for h in data.get("hits", []):
        sizes = h.get("videos") or {}
        pick = next((sizes[k] for k in ("large", "medium", "small") if sizes.get(k, {}).get("url")), None)
        if not pick or not (3 <= int(h.get("duration") or 0) <= 60):
            continue
        result.append({"id": f"pb{h['id']}", "title": f"{TOPIC} #{h['id']}", "channel": h.get("user", "Pixabay"),
                       "duration": int(h["duration"]), "views": 0, "vph": 0,
                       "file": pick["url"], "page": h.get("pageURL", "https://pixabay.com")})
    random.shuffle(result)
    return result


def download_file(video):
    out = f"{WORK}/{video['id']}.mp4"
    try:
        req = urllib.request.Request(video["file"], headers={"User-Agent": "ai-editor"})
        with urllib.request.urlopen(req, timeout=120) as r, open(out, "wb") as f:
            while True:
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                f.write(chunk)
    except Exception as e:
        print("Не скачалось:", e)
        return None
    return out


def cookies_report():
    """Показывает, какие куки загрузились (только имена, без значений)."""
    try:
        rows = [l.rstrip("\n") for l in open("cookies.txt", encoding="utf-8", errors="replace")]
    except OSError:
        print("cookies.txt: нет файла")
        return
    data = [l for l in rows if l.strip() and not l.startswith("#") or l.startswith("#HttpOnly_")]
    tabbed = [l for l in data if len(l.split("\t")) >= 7]
    print(f"cookies.txt: строк={len(rows)}, с данными={len(data)}, в формате Netscape (табы)={len(tabbed)}, "
          f"первая строка={rows[0][:40] if rows else ''!r}")
    names = {l.split("\t")[5] for l in tabbed}
    for need in ("SID", "HSID", "SSID", "SAPISID", "__Secure-1PSID", "__Secure-3PSID", "LOGIN_INFO", "YSC",
                 "VISITOR_INFO1_LIVE"):
        print(f"  {need}: {'есть' if need in names else 'НЕТ'}")


def download(video):
    if video.get("file"):
        return download_file(video)
    out = f"{WORK}/{video['id']}.mp4"
    cmd = ["yt-dlp", "-f", "bv*[height<=1080]+ba/b[height<=1080]/bv*+ba/b", "--merge-output-format", "mp4",
           "--write-info-json", "-o", f"{WORK}/{video['id']}.%(ext)s", "--no-playlist",
           "--js-runtimes", "node", "--remote-components", "ejs:github"]
    if os.path.exists("cookies.txt"):
        cmd += ["--cookies", "cookies.txt"]
    else:
        cmd += ["--extractor-args", "youtube:player_client=default,mweb"]
    cmd.append(f"https://www.youtube.com/watch?v={video['id']}")
    try:
        run(cmd)
    except subprocess.CalledProcessError:
        if not os.environ.get("_FORMATS_SHOWN"):  # один раз показываем, какие форматы вообще доступны
            os.environ["_FORMATS_SHOWN"] = "1"
            dbg = ["yt-dlp", "-F", "--js-runtimes", "node", "--remote-components", "ejs:github"]
            if os.path.exists("cookies.txt"):
                dbg += ["--cookies", "cookies.txt"]
            r = subprocess.run(dbg + [f"https://www.youtube.com/watch?v={video['id']}"], capture_output=True, text=True)
            print("--- yt-dlp -F ---\n" + (r.stdout + r.stderr)[-1500:])
        return None
    return out if os.path.exists(out) else None


def best_start(video, seg):
    """Если есть график 'Most replayed' берём его пик. Иначе None (тогда ищем самый громкий кусок)."""
    start = None
    try:
        with open(f"{WORK}/{video['id']}.info.json", encoding="utf-8") as f:
            heat = json.load(f).get("heatmap")
        if heat:
            peak = max(heat, key=lambda h: h["value"])
            start = (peak["start_time"] + peak["end_time"]) / 2 - seg / 2
    except Exception:
        pass
    if start is None:
        return None
    return max(0.0, min(start, max(0.0, video["duration"] - seg)))


def loudest_start(path, duration, seg):
    """Самый громкий кусок (смех, крик, реакция) считаем главным моментом."""
    cmd = ["ffmpeg", "-v", "error", "-i", path, "-vn", "-af",
           "aresample=8000,asetnsamples=n=4000:p=0,astats=metadata=1:reset=1,"
           "ametadata=print:key=lavfi.astats.Overall.RMS_level:file=-", "-f", "null", "-"]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=300).stdout
        levels = []
        for line in out.splitlines():
            if line.startswith("lavfi.astats.Overall.RMS_level="):
                v = line.split("=", 1)[1].strip()
                levels.append(-100.0 if "inf" in v or v == "nan" else float(v))
        n = max(1, int(seg * 2))
        if len(levels) <= n:
            return 0.0
        best = max(range(len(levels) - n + 1), key=lambda i: sum(levels[i:i + n]))
        return max(0.0, min(best / 2, duration - seg))
    except Exception as e:
        print("Громкость не посчитана:", e)
        return 0.0


def has_audio(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries",
                        "stream=index", "-of", "csv=p=0", path], capture_output=True, text=True)
    return bool(r.stdout.strip())


def cut(video, path, idx, label=None):
    seg = min(SEG, video["duration"])
    start = best_start(video, seg)
    if start is None:
        start = loudest_start(path, video["duration"], seg)
    out = f"{WORK}/clip{idx}.mp4"
    vf = "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1,fps=30,format=yuv420p"
    if label and FONT:
        with open(f"{WORK}/label{idx}.txt", "w") as f:
            f.write(label)
        vf += (f",drawtext=fontfile={FONT}:textfile={WORK}/label{idx}.txt:fontcolor=yellow:fontsize=150:"
               "borderw=8:bordercolor=black:x=60:y=h*0.30")
    if has_audio(path):
        cmd = ["ffmpeg", "-y", "-ss", f"{start:.2f}", "-t", f"{seg:.2f}", "-i", path, "-vf", vf,
               "-af", "aresample=44100", "-ac", "2"]
    else:
        cmd = ["ffmpeg", "-y", "-ss", f"{start:.2f}", "-t", f"{seg:.2f}", "-i", path,
               "-f", "lavfi", "-t", f"{seg:.2f}", "-i", "anullsrc=r=44100:cl=stereo",
               "-map", "0:v", "-map", "1:a", "-vf", vf]
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-c:a", "aac", "-b:a", "128k", out]
    run(cmd)
    return out


def make_title(clips):
    fallback = (("RANKING " if RANKING else "") + TOPIC.upper())[:40]
    if not GEMINI_KEY:
        return fallback
    names = "; ".join(c["title"] for c in clips)
    prompt = (f"Придумай один цепляющий заголовок для YouTube Shorts подборки на тему '{TOPIC}'. "
              f"Максимум 5 слов, только латиница, без эмодзи и кавычек. Клипы: {names}. Ответь только заголовком.")
    body = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode()
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent?key={GEMINI_KEY}"
    try:
        req = urllib.request.Request(url, body, {"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as r:
            text = json.load(r)["candidates"][0]["content"]["parts"][0]["text"]
        text = re.sub(r"[^\x20-\x7E]", "", text).strip().strip('"')
        return text[:50] or fallback
    except Exception as e:
        print("Gemini не сработал:", e)
        return fallback


def assemble(clip_files, title):
    with open(f"{WORK}/list.txt", "w") as f:
        for c in clip_files:
            f.write(f"file '{os.path.abspath(c)}'\n")
    joined = f"{WORK}/joined.mp4"
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", f"{WORK}/list.txt", "-c", "copy", joined])
    if not FONT:
        print("Шрифт не найден: заголовок пропускаю.")
        shutil.copy(joined, f"{OUT}/video.mp4")
        return
    with open(f"{WORK}/title.txt", "w") as f:
        f.write(title)
    draw = (f"drawtext=fontfile={FONT}:textfile={WORK}/title.txt:fontcolor=white:fontsize=84:"
            "borderw=6:bordercolor=black:x=(w-text_w)/2:y=h*0.12:enable='between(t,0,3.5)'")
    run(["ffmpeg", "-y", "-i", joined, "-vf", draw, "-c:v", "libx264", "-preset", "veryfast",
         "-crf", "23", "-c:a", "copy", f"{OUT}/video.mp4"])


def main():
    if os.environ.get("YT_COOKIES"):
        with open("cookies.txt", "w") as f:
            f.write(os.environ["YT_COOKIES"].replace("\r\n", "\n").strip() + "\n")
        cookies_report()

    if VIDEO_URLS:
        candidates = videos_from_urls()
    elif SOURCE == "pexels":
        if not PEXELS_KEY:
            sys.exit("Нет PEXELS_API_KEY (секрет репозитория).")
        candidates = search_pexels()
    elif SOURCE == "pixabay":
        if not PIXABAY_KEY:
            sys.exit("Нет PIXABAY_API_KEY (секрет репозитория).")
        candidates = search_pixabay()
    elif API_KEY:
        candidates = find_videos()
    else:
        candidates = search_ytdlp()
    if not candidates:
        sys.exit("Нет видео для работы (поиск ничего не вернул).")
    print(f"Найдено подходящих: {len(candidates)}")
    used, clip_files = [], []
    total = min(COUNT, len(candidates))
    for v in candidates:
        if len(clip_files) >= COUNT:
            break
        path = download(v)
        if not path:
            print("Пропускаю (не скачалось):", v["id"])
            continue
        try:
            label = f"#{total - len(clip_files)}" if RANKING else None
            clip_files.append(cut(v, path, len(clip_files), label))
            used.append(v)
        except subprocess.CalledProcessError:
            print("Пропускаю (ошибка ffmpeg):", v["id"])
    if not clip_files:
        sys.exit("Не удалось скачать ни одного видео (возможно, YouTube блокирует IP, добавь YT_COOKIES).")

    title = make_title(used)
    assemble(clip_files, title)

    lines = [f"Заголовок: {title}", f"Тема: {TOPIC}", "", "Источники (укажи в описании при публикации):"]
    for v in used:
        link = v.get("page") or f"https://youtu.be/{v['id']}"
        lines.append(f"- {v['title']} | {v['channel']} | {link}" + (f" | {v['views']} просм." if v["views"] else ""))
    with open(f"{OUT}/info.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("Готово: out/video.mp4")


if __name__ == "__main__":
    main()
