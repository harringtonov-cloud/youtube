#!/usr/bin/env bash
# Запуск AI-редактора на телефоне: Termux или UserLAnd (Ubuntu).
# Использование:  bash phone_run.sh "funny fails" 5
set -e
cd "$(dirname "$0")"
TOPIC="${1:-funny fails}"
COUNT="${2:-5}"

if [ -d /data/data/com.termux/files/usr ]; then ENVNAME=termux; else ENVNAME=linux; fi

echo "== 1/4 Установка программ (первый раз долго, 5-10 минут)"
if [ "$ENVNAME" = termux ]; then
  for c in python ffmpeg node git; do command -v "$c" >/dev/null 2>&1 || NEED=1; done
  [ -n "$NEED" ] && { pkg update -y; pkg install -y python ffmpeg nodejs git; }
  python -c "import yt_dlp" 2>/dev/null || pip install -U yt-dlp yt-dlp-ejs
  PY=python
else
  SUDO=""; [ "$(id -u)" != 0 ] && SUDO="sudo"
  if ! command -v ffmpeg >/dev/null 2>&1 || [ ! -d "$HOME/venv" ]; then
    $SUDO apt-get update -y
    $SUDO apt-get install -y python3 python3-pip python3-venv ffmpeg git curl ca-certificates fonts-dejavu-core
  fi
  NODEV=0; command -v node >/dev/null 2>&1 && NODEV="$(node -p 'process.versions.node.split(".")[0]')"
  if [ "$NODEV" -lt 20 ]; then
    curl -fsSL https://deb.nodesource.com/setup_20.x | $SUDO -E bash -
    $SUDO apt-get install -y nodejs
  fi
  [ -d "$HOME/venv" ] || python3 -m venv "$HOME/venv"
  "$HOME/venv/bin/pip" install -q -U yt-dlp yt-dlp-ejs
  export PATH="$HOME/venv/bin:$PATH"
  PY="$HOME/venv/bin/python"
fi

echo "== 2/4 Куда сохранять видео"
if [ "$ENVNAME" = termux ]; then
  if [ ! -d "$HOME/storage/movies" ]; then
    termux-setup-storage
    echo "Нажми «Разрешить», потом запусти команду ещё раз."
    sleep 8
    [ -d "$HOME/storage/movies" ] || exit 0
  fi
  DEST="$HOME/storage/movies"
elif [ -d /storage/internal ]; then
  mkdir -p /storage/internal/Movies 2>/dev/null || true
  DEST=/storage/internal/Movies
else
  DEST="$HOME"
fi
echo "Видео будет в: $DEST"

echo "== 3/4 Ключ YouTube API"
KEYFILE="$HOME/.yt_api_key"
if [ ! -s "$KEYFILE" ]; then
  printf "Вставь ключ YouTube API и нажми Enter: "
  read -r KEY
  printf "%s" "$KEY" > "$KEYFILE"
  chmod 600 "$KEYFILE"
fi

echo "== 4/4 Делаю видео: $TOPIC ($COUNT клипов)"
export YT_API_KEY="$(cat "$KEYFILE")"
export TOPIC COUNT SOURCE=youtube CC_ONLY=false RANKING=true
rm -rf work out
"$PY" editor.py

STAMP="$(date +%Y%m%d-%H%M)"
cp out/video.mp4 "$DEST/ai-editor-$STAMP.mp4"
cp out/info.txt "$DEST/ai-editor-$STAMP.txt"
command -v termux-media-scan >/dev/null 2>&1 && termux-media-scan "$DEST/ai-editor-$STAMP.mp4" || true
echo
echo "ГОТОВО: $DEST/ai-editor-$STAMP.mp4"
