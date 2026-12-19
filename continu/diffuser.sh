#!/usr/bin/env bash
# LE NON EN CONTINU — filme continu/page.html (Chromium dans un écran virtuel) et l'envoie en direct sur YouTube.
# Entrées : YOUTUBE_STREAM_KEY, FORMAT (h|v), DURATION_SECONDS. Arrêt : fin de durée, ou annulation du run (Termux).
set -uo pipefail
cd "$(dirname "$0")"
: "${YOUTUBE_STREAM_KEY:?clé de flux manquante}"
FORMAT="${FORMAT:-h}"; DUREE="${DURATION_SECONDS:-21000}"
if [ "$FORMAT" = v ]; then RES=1080x1920; BITRATE=5000k; else RES=1920x1080; BITRATE=5000k; fi
FPS=25; DISP=:99
PIDS=()
fin() { for p in "${PIDS[@]:-}"; do kill "$p" 2>/dev/null; done; pulseaudio --kill 2>/dev/null; }
trap fin EXIT INT TERM

python3 -m http.server 8765 --bind 127.0.0.1 >/tmp/http.log 2>&1 & PIDS+=($!)
Xvfb "$DISP" -screen 0 "${RES}x24" -nolisten tcp & PIDS+=($!)
export DISPLAY=$DISP; sleep 2

AUDIO=(-f lavfi -i "anullsrc=channel_layout=stereo:sample_rate=44100"); PULSE=0
if pulseaudio --start --exit-idle-time=-1 >/tmp/pulse.log 2>&1 && sleep 1 \
   && pactl load-module module-null-sink sink_name=flux >/dev/null 2>&1; then
  pactl set-default-sink flux; export PULSE_SINK=flux; AUDIO=(-f pulse -i flux.monitor); PULSE=1
  echo "Son : capturé (musique et effets de la page)."
else echo "::warning::Son indisponible : direct sans son."; fi

# MUSIQUE : TOUS les morceaux de ta release « music » (mp3, m4a, ogg, wav), mélangés et enchaînés sans fin par la page
# elle-même : elle ne baisse que pendant un effet (transition, coup, tic) puis remonte. Mets à jour la release quand tu veux :
# chaque direct reprend la liste du moment. Les bruitages (« disk drive », « insert »…) sont écartés.
MUSIQUE=1
rm -rf musique && mkdir -p musique
gh release download music -R "${GITHUB_REPOSITORY:-MaxMcNeil/liveYOUTUBE-AUTO}" -p "*.mp3" -p "*.m4a" -p "*.ogg" -p "*.wav" -D musique --clobber 2>/dev/null || true
python3 - <<'PY'
import json, os, re
l = sorted(f for f in os.listdir("musique") if re.search(r"\.(mp3|m4a|ogg|wav)$", f, re.I)
           and not re.search(r"disk.?drive|insert.and.spinning", f, re.I) and os.path.getsize(os.path.join("musique", f)) > 50000)
json.dump(l, open("musique/liste.json", "w"), ensure_ascii=False)
print(f"Musique : {len(l)} morceau(x) de la release « music », lecture aléatoire.")
PY
if [ "$PULSE" = 1 ] && [ "$(python3 -c 'import json;print(len(json.load(open("musique/liste.json"))))')" -gt 0 ]; then MUSIQUE=fichiers
else echo "Musique : aucun morceau → nappe douce de la page."; fi

CHROME="$(node -e "console.log(require('playwright').chromium.executablePath())")"
# jamais la bulle « Traduire cette page ? » à l'écran
mkdir -p /tmp/profil-continu/Default && echo '{"translate":{"enabled":false},"translate_blocked_languages":["fr"]}' > /tmp/profil-continu/Default/Preferences
"$CHROME" --kiosk --noerrdialogs --disable-infobars --autoplay-policy=no-user-gesture-required \
  --window-size="${RES/x/,}" --window-position=0,0 --no-sandbox --disable-dev-shm-usage --no-first-run \
  --lang=fr-FR --disable-features=Translate,TranslateUI,TranslateBubbleUI --user-data-dir=/tmp/profil-continu \
  "http://127.0.0.1:8765/page.html?f=$FORMAT&musique=$MUSIQUE" >/tmp/chrome.log 2>&1 & PIDS+=($!)
sleep 8

echo "🔴 Direct en cours (${RES}, ${DUREE}s max)…"
timeout "$DUREE" ffmpeg -hide_banner -loglevel warning \
  -thread_queue_size 1024 -f x11grab -draw_mouse 0 -video_size "$RES" -framerate $FPS -i "$DISP" \
  -thread_queue_size 1024 "${AUDIO[@]}" \
  -c:v libx264 -preset veryfast -tune zerolatency -b:v $BITRATE -maxrate $BITRATE -bufsize 10000k -pix_fmt yuv420p -g $((FPS*2)) \
  -c:a aac -b:a 128k -ar 44100 -map 0:v -map 1:a \
  -f flv "rtmp://a.rtmp.youtube.com/live2/${YOUTUBE_STREAM_KEY}" || true
echo "Direct terminé."
