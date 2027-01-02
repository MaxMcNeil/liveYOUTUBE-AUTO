#!/usr/bin/env bash
# Récupère et vérifie les vidéos du direct dans Prerecorded_lives/ (source : release prerecorded-lives de ce dépôt, ou
# dernier résultat « Faceless live arabic » de Push-overlay, ou dernier résultat de Montage LV final — version VERTICALE). Utilisé par le direct immédiat ET
# par la programmation d'un direct. Variables : SOURCE, OWNER, THIS_REPO, GH_TOKEN.
cd "$(dirname "$0")"
set -euo pipefail
mkdir -p Prerecorded_lives
find Prerecorded_lives -maxdepth 1 -type f ! -iname "input_METADATA*" ! -iname "README*" -delete
rm -f Prerecorded_lives/input_METADATA_miniature.jpg   # miniature du direct : toujours celle de la vidéo choisie ci-dessous
if [[ "$SOURCE" == *Faceless* ]]; then
  REPO="${OWNER}/Push-overlay"
  names=$(gh release view out-explainer --repo "$REPO" --json assets -q '.assets[].name' 2>/dev/null || true)
  [ -n "$names" ] || { echo "::error::Aucun résultat Faceless trouvé (release out-explainer de $REPO). Lance d'abord « Faceless live arabic » et vérifie la vidéo."; exit 1; }
  # le direct est TOUJOURS la version verticale (l'horizontale est pour la première YouTube)
  f=$(grep -E "^explainer-vertical-.*\.mp4$" <<<"$names" | sort | tail -n1 || true)
  [ -n "$f" ] || { echo "::error::Le dernier résultat Faceless n'a pas de version VERTICALE (le direct est toujours vertical). Relance Faceless avec format = « les deux » ou « vertical »."; exit 1; }
  echo "Résultat Faceless diffusé : $f"
  # garde-fous contre « la mauvaise vidéo part en direct » : résultat ancien, ou montage Faceless encore en cours
  pub=$(gh release view out-explainer --repo "$REPO" --json publishedAt -q .publishedAt 2>/dev/null || true)
  if [ -n "$pub" ]; then
    age=$(( ( $(date -u +%s) - $(date -u -d "$pub" +%s) ) / 3600 ))
    echo "Résultat publié le $pub (il y a ${age} h)."
    [ "$age" -lt 48 ] || echo "::warning::Ce résultat Faceless date de plus de 2 jours : vérifie que c'est bien la vidéo voulue."
  fi
  busy=$(gh api "repos/$REPO/actions/workflows/faceless-live-arabic.yml/runs?per_page=5" -q '[.workflow_runs[]|select(.status!="completed")]|length' 2>/dev/null || echo 0)
  [ "$busy" = "0" ] || echo "::warning::Un montage Faceless est en cours dans Push-overlay : la vidéo diffusée est celle du résultat PRÉCÉDENT ($f)."
  gh release download out-explainer --repo "$REPO" --pattern "$f" --dir Prerecorded_lives --clobber
  # miniature du DIRECT (16:9) faite par Faceless : posée sur le direct
  mv_=$(grep -E "^miniature-direct.*\.jpg$" <<<"$names" | sort | tail -n1 || true)
  [ -n "$mv_" ] && gh release download out-explainer --repo "$REPO" --pattern "$mv_" --dir /tmp/minid --clobber \
    && mv "/tmp/minid/$mv_" Prerecorded_lives/input_METADATA_miniature.jpg && echo "Miniature du direct : $mv_"
  # fiche YouTube écrite par Faceless (titre, description, tags, hashtags) : posée telle quelle sur le direct
  rm -f Prerecorded_lives/input_METADATA_faceless.txt
  if grep -qx "youtube-metadata.txt" <<<"$names"; then
    gh release download out-explainer --repo "$REPO" --pattern "youtube-metadata.txt" --dir /tmp/ytmeta --clobber \
      && mv /tmp/ytmeta/youtube-metadata.txt Prerecorded_lives/input_METADATA_faceless.txt \
      && echo "Titre du direct : $(grep -m1 -i '^Titre' Prerecorded_lives/input_METADATA_faceless.txt | cut -c1-120)"
  else echo "::warning::Pas de fiche YouTube dans le résultat Faceless : titre habituel conservé."; fi
elif [[ "$SOURCE" == *Montage* ]]; then
  REPO="${OWNER}/Montage-LV-final"
  # dernière release touchée de Montage LV final qui contient une vidéo finale (A-PUBLIER-…mp4) — aucun nom à retenir
  rel=$(gh api "repos/$REPO/releases?per_page=30" -q '[.[]|select(any(.assets[];.name|test("^A-PUBLIER-.*\\.mp4$")))]|sort_by(.published_at)|last|.tag_name // empty' 2>/dev/null || true)
  [ -n "$rel" ] || { echo "::error::Aucun résultat Montage LV final trouvé (aucune release de $REPO avec une vidéo A-PUBLIER). Lance d'abord Montage LV final et vérifie la vidéo."; exit 1; }
  names=$(gh api "repos/$REPO/releases/tags/$rel" -q '.assets[].name')
  # le direct est TOUJOURS la version verticale
  f=$(grep -E "^A-PUBLIER-.*VERTICAL.*\.mp4$" <<<"$names" | sort | tail -n1 || true)
  [ -n "$f" ] || { echo "::error::Le dernier résultat Montage LV final ($rel) n'a pas de version VERTICALE (le direct est toujours vertical) : $(grep -E '\.mp4$' <<<"$names" | tr '\n' ' ')"; exit 1; }
  echo "Résultat Montage LV final diffusé : $f (release $rel)"
  pub=$(gh api "repos/$REPO/releases/tags/$rel" -q .published_at 2>/dev/null || true)
  if [ -n "$pub" ]; then
    age=$(( ( $(date -u +%s) - $(date -u -d "$pub" +%s) ) / 3600 ))
    echo "Résultat publié le $pub (il y a ${age} h)."
    [ "$age" -lt 48 ] || echo "::warning::Ce résultat Montage LV final date de plus de 2 jours : vérifie que c'est bien la vidéo voulue."
  fi
  busy=$(gh api "repos/$REPO/actions/runs?per_page=10" -q '[.workflow_runs[]|select(.status!="completed")]|length' 2>/dev/null || echo 0)
  [ "$busy" = "0" ] || echo "::warning::Un montage est en cours dans Montage LV final : la vidéo diffusée est celle du résultat PRÉCÉDENT ($f)."
  gh release download "$rel" --repo "$REPO" --pattern "$f" --dir Prerecorded_lives --clobber
  # miniature du DIRECT (16:9) faite par le montage : posée sur le direct
  mv_=$(grep -E "MINIATURE-DIRECT.*\.jpg$" <<<"$names" | sort | tail -n1 || true)
  [ -n "$mv_" ] && gh release download "$rel" --repo "$REPO" --pattern "$mv_" --dir /tmp/minid --clobber \
    && mv "/tmp/minid/$mv_" Prerecorded_lives/input_METADATA_miniature.jpg && echo "Miniature du direct : $mv_"
  # titre + description + chapitres du plan de montage, posés sur le direct (même fichier que pour Faceless)
  rm -f Prerecorded_lives/input_METADATA_faceless.txt
  if grep -qx "PLAN.md" <<<"$names" && gh release download "$rel" --repo "$REPO" --pattern PLAN.md --dir /tmp/mlvplan --clobber; then
    node -e '
      const fs=require("fs"); const md=fs.readFileSync("/tmp/mlvplan/PLAN.md","utf8");
      const yt=(md.split(/^## Pour YouTube\s*$/m)[1]||"").split(/^## /m)[0];
      const titre=((yt.match(/\*\*Titre conseillé\*\*\s*:\s*(.+)/)||[])[1]||"").trim().slice(0,100);
      if(!titre){process.exit(0)}
      const tags=((yt.match(/\*\*Mots-clés YouTube\*\*[ \t]*:[ \t]*(.+)/)||[])[1]||"").trim();
      const langue=((yt.match(/\*\*Langue\*\*[ \t]*:[ \t]*(\w+)/)||[])[1]||"").trim();
      // description = le texte seul : jamais les lignes de service du plan (**Miniature**, **Mots-clés YouTube**, **Langue**)
      const desc=yt.replace(/\*\*Titre conseillé\*\*.*\n/,"").split(/\*\*Chapitres\*\*/)[0].split("\n").filter(l=>!/^\*\*[^*]+\*\*\s*:/.test(l)).join("\n").replace(/\n{3,}/g,"\n\n").trim();
      const chap=((yt.match(/\*\*Chapitres\*\*[^\n]*\n```\n([\s\S]*?)```/)||[])[1]||"").trim();
      fs.writeFileSync("Prerecorded_lives/input_METADATA_faceless.txt","Titre: "+titre+(langue?"\nLangue: "+langue:"")+(tags?"\nTags: "+tags:"")+"\nDescription :\n"+desc+(chap?"\n\n"+chap:"")+"\n");'
    [ -s Prerecorded_lives/input_METADATA_faceless.txt ] \
      && echo "Titre du direct : $(grep -m1 '^Titre' Prerecorded_lives/input_METADATA_faceless.txt | sed 's/^Titre *: *//' | cut -c1-120)" \
      || echo "::warning::Pas de titre dans le plan de montage : titre habituel conservé."
  else echo "::warning::Pas de plan de montage (PLAN.md) dans le résultat : titre habituel conservé."; fi
else
  gh release download prerecorded-lives \
    --repo "${THIS_REPO}" \
    --dir Prerecorded_lives \
    --clobber \
    --pattern "*" || {
      echo "::error::Aucune release nommée 'prerecorded-lives' trouvée, ou aucune vidéo attachée. Voir Prerecorded_lives/README.md."
      exit 1
    }
fi
# une image déposée avec les vidéos n'est JAMAIS diffusée : elle devient la miniature du direct (de préférence celle dont le
# nom contient « direct » ou « live »), les autres images sont écartées
imgs=$(find Prerecorded_lives -maxdepth 1 -type f \( -iname "*.jpg" -o -iname "*.jpeg" -o -iname "*.png" -o -iname "*.webp" \) ! -iname "input_METADATA*" | sort)
if [ -n "$imgs" ]; then
  if [ ! -s Prerecorded_lives/input_METADATA_miniature.jpg ]; then
    im=$( (grep -iE "direct|live" <<<"$imgs" || true; echo "$imgs") | head -n1)
    ffmpeg -v error -y -i "$im" -q:v 3 Prerecorded_lives/input_METADATA_miniature.jpg && echo "Miniature du direct : $(basename "$im")"
  fi
  while IFS= read -r im; do rm -f "$im"; done <<<"$imgs"
fi
# chaque fichier doit être une vidéo lisible AVEC du son (sinon le direct s'arrêterait en plein milieu)
n=0
while IFS= read -r v; do
  ffprobe -v error -select_streams v:0 -show_entries stream=codec_type -of csv=p=0 "$v" | grep -q video || { echo "::error::Fichier illisible ou sans image : $(basename "$v")"; exit 1; }
  ffprobe -v error -select_streams a:0 -show_entries stream=codec_type -of csv=p=0 "$v" | grep -q audio || { echo "::error::Vidéo sans son : $(basename "$v")"; exit 1; }
  n=$((n + 1))
done < <(find Prerecorded_lives -maxdepth 1 -type f ! -iname "input_METADATA*" ! -iname "README*" ! -iname ".*" | sort)
[ "$n" -ge 1 ] || { echo "::error::Aucune vidéo à diffuser."; exit 1; }
echo "$n vidéo(s) prête(s)."
# garde-fou LANGUE : jamais une vidéo française sur Gulf think-tank, ni arabe sur Le Journal du NON — quelle que soit la
# source choisie. La langue est ÉCOUTÉE (Whisper « tiny », gratuit, hors ligne) à 3 moments de chaque vidéo : si elle ne
# correspond pas à la chaîne, le direct n'est pas lancé. Si l'outil ne s'installe pas, avertissement (le direct n'est pas bloqué).
ATTENDUE="${CHAINE:-fr}"
if timeout 300 pip install -q --break-system-packages faster-whisper "av<17" >/dev/null 2>&1 || timeout 300 pip install -q faster-whisper "av<17" >/dev/null 2>&1; then
  while IFS= read -r v; do
    d=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$v" | cut -d. -f1); d=${d:-60}
    langs=""
    for pct in 20 50 80; do
      t=$(( d * pct / 100 )); w="/tmp/lang-$pct.wav"
      ffmpeg -loglevel error -y -ss "$t" -t 40 -i "$v" -vn -ac 1 -ar 16000 "$w" 2>/dev/null || continue
      l=$(timeout 300 python3 -c '
import sys
import wave, numpy as np
from faster_whisper import WhisperModel
with wave.open(sys.argv[1]) as f: a = np.frombuffer(f.readframes(f.getnframes()), np.int16).astype(np.float32) / 32768.0
m = WhisperModel("tiny", device="cpu", compute_type="int8")
_, info = m.transcribe(a, beam_size=1, vad_filter=True)
print(info.language if info.language_probability >= 0.5 else "?")' "$w" 2>/tmp/lang-err.txt || { echo "::warning::détection de langue : $(tail -n1 /tmp/lang-err.txt | cut -c1-200)" >&2; echo "?"; })
      langs="$langs $l"
    done
    echo "Langue entendue dans $(basename "$v") :$langs (chaîne : $ATTENDUE)"
    bon=$( { grep -o "\b$ATTENDUE\b" <<<"$langs" || true; } | wc -l); mauvais=$( { tr ' ' '\n' <<<"$langs" | grep -v -e "^$" -e "^?$" -e "^$ATTENDUE$" || true; } | wc -l)
    # langue non détectée du tout : on bloque quand la source n'est pas celle de la chaîne (arabe ↔ Faceless)
    inconnu=""; [ "$bon" = 0 ] && [ "$mauvais" = 0 ] && {
      [[ "$ATTENDUE" = ar && "${SOURCE:-}" != *Faceless* ]] || [[ "$ATTENDUE" = fr && "${SOURCE:-}" == *Faceless* ]]; } && inconnu=1
    if [ "$mauvais" -ge 2 ] || { [ "$mauvais" -ge 1 ] && [ "$bon" = 0 ]; } || [ -n "$inconnu" ]; then
      nom=$([ "$ATTENDUE" = ar ] && echo "Gulf think-tank (arabe)" || echo "Le Journal du NON (français)")
      echo "::error::MAUVAISE LANGUE : $(basename "$v") n'est pas en « $ATTENDUE », elle ne part PAS en direct sur $nom. Vérifie la « source » choisie (pour la chaîne arabe : « dernier résultat Faceless live arabic »)."
      exit 1
    fi
  done < <(find Prerecorded_lives -maxdepth 1 -type f ! -iname "input_METADATA*" ! -iname "README*" ! -iname ".*" | sort)
else
  echo "::warning::Contrôle de langue indisponible (installation de Whisper impossible) : vérifie toi-même que la vidéo est dans la langue de la chaîne."
fi
