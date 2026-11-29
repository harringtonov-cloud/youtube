#!/data/data/com.termux/files/usr/bin/bash
# Запуск AI-редактора прямо на телефоне (Termux).
# Использование:  bash termux_run.sh "funny fails" 5
set -e
cd "$(dirname "$0")"
TOPIC="${1:-funny fails}"
COUNT="${2:-5}"

echo "== 1/4 Установка программ (первый раз долго, 3-5 минут)"
for c in python ffmpeg node git; do
  command -v "$c" >/dev/null 2>&1 || NEED=1
done
if [ -n "$NEED" ]; then
  pkg update -y
  pkg install -y python ffmpeg nodejs git
fi
python -c "import yt_dlp" 2>/dev/null || pip install -U yt-dlp yt-dlp-ejs

echo "== 2/4 Доступ к памяти телефона"
if [ ! -d "$HOME/storage/movies" ]; then
  termux-setup-storage
  echo "Нажми «Разрешить» во всплывающем окне, потом запусти команду ещё раз."
  sleep 8
  [ -d "$HOME/storage/movies" ] || exit 0
fi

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
python editor.py

STAMP="$(date +%Y%m%d-%H%M)"
cp out/video.mp4 "$HOME/storage/movies/ai-editor-$STAMP.mp4"
cp out/info.txt "$HOME/storage/movies/ai-editor-$STAMP.txt"
command -v termux-media-scan >/dev/null 2>&1 && termux-media-scan "$HOME/storage/movies/ai-editor-$STAMP.mp4" || true
echo
echo "ГОТОВО. Видео в галерее: Movies/ai-editor-$STAMP.mp4"
