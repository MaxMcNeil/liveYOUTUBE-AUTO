"""RÉSEAUX SOCIAUX — chaque vidéo publique de la chaîne FR part aussi sur Facebook + Instagram, pour ramener les vues
et la durée de visionnage sur YouTube (rien n'est publié en entier là-bas).

Lancé tout seul par le relais Cloudflare (YouTube le prévient à chaque vidéo : direct, Short, Première, podcast,
commentaire, upload à la main…), ou à la main (Run workflow, avec ou sans lien).

  • FACEBOOK  : post avec le LIEN CLIQUABLE vers YouTube (miniature et titre affichés par Facebook) + accroche + hashtags.
  • INSTAGRAM : Reel TEASER 15 s (le début de la vidéo, qui commence toujours par le passage le plus choc) avec bandeau
                « LA SUITE SUR YOUTUBE · LIEN EN BIO » ; direct ou Première à venir → aussi en story.
                Si YouTube refuse le téléchargement depuis GitHub (fréquent) ou pendant un direct : teaser animé fabriqué
                depuis la miniature officielle (titre lisible sur téléphone), jamais de vidéo d'une autre chaîne.
  • Jamais deux fois la même vidéo (social/publies.json) ; une vidéo ancienne simplement modifiée n'est JAMAIS republiée
    (YouTube prévient aussi pour une description changée) ; vidéos privées / non répertoriées ignorées ; chaîne arabe
    jamais concernée (seul le compte Google de la chaîne FR est lu).
  • Aucune IA, aucun coût : le texte vient du titre et de la description déjà écrits pour YouTube.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import subprocess
import sys
import textwrap
import time
from zoneinfo import ZoneInfo

import requests

API = f"https://graph.facebook.com/{os.getenv('META_API_VERSION') or 'v23.0'}"
PARIS = ZoneInfo("Europe/Paris")
ETAT = "social/publies.json"
FRAIS_H = float(os.getenv("RESEAUX_FRAICHEUR_H") or 48)     # au-delà : vidéo ancienne juste modifiée → rien
W, H = 1080, 1920
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]


def resume(*lignes):
    p = os.getenv("GITHUB_STEP_SUMMARY")
    if p:
        with open(p, "a", encoding="utf-8") as f:
            f.write("\n".join(lignes) + "\n")
    print("\n".join(lignes))


# ------------------------------------------------------------------ YouTube (compte Google de la chaîne FR)
def yt_token():
    r = requests.post("https://oauth2.googleapis.com/token", data={
        "client_id": os.environ["GOOGLE_CLIENT_ID"], "client_secret": os.environ["GOOGLE_CLIENT_SECRET"],
        "refresh_token": os.environ["GOOGLE_REFRESH_TOKEN"], "grant_type": "refresh_token"}, timeout=30)
    r.raise_for_status()
    return r.json()["access_token"]


def yt(tok, chemin, **p):
    r = requests.get(f"https://www.googleapis.com/youtube/v3/{chemin}", params=p,
                     headers={"Authorization": f"Bearer {tok}"}, timeout=30)
    r.raise_for_status()
    return r.json()


def id_depuis(lien):
    m = re.search(r"(?:v=|youtu\.be/|shorts/|live/|embed/)([\w-]{11})", lien or "")
    return m.group(1) if m else (lien if re.fullmatch(r"[\w-]{11}", lien or "") else "")


def duree_s(iso):
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return 0
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


def quand(iso):
    if not iso:
        return None
    return dt.datetime.fromisoformat(iso.replace("Z", "+00:00"))


# ------------------------------------------------------------------ textes
def accroche(desc):
    """1er paragraphe « parlant » de la description YouTube (ni hashtags, ni liens, ni chapitres, ni sources)."""
    for bloc in re.split(r"\n\s*\n", desc or ""):
        b = " ".join(l.strip() for l in bloc.splitlines() if l.strip())
        if len(b) < 40 or b.startswith("#") or re.match(r"^(\d{1,2}:)?\d{1,2}:\d{2}", b) or "http" in b \
                or re.match(r"^(sources?|les analyses|tags?)\b", b, re.I) or (b.count(",") > 8 and b.count(".") < 2):
            continue
        if len(b) > 320:
            b = b[:320].rsplit(" ", 1)[0].rstrip(",;:") + "…"
        return b
    return ""


def hashtags(desc, titre):
    tags = []
    for t in re.findall(r"#[\wÀ-ÿ]+", f"{desc}\n{titre}"):
        if t.lower() not in (x.lower() for x in tags) and "warroom" not in t.lower():
            tags.append(t)
    for t in ("#LeJournalDuNON", "#France"):
        if t.lower() not in (x.lower() for x in tags):
            tags.append(t)
    return tags


def info_video(tok, vid):
    it = (yt(tok, "videos", part="snippet,status,contentDetails,liveStreamingDetails", id=vid).get("items") or [None])[0]
    if not it:
        return None
    sn, st, ls = it["snippet"], it["status"], it.get("liveStreamingDetails") or {}
    etat = sn.get("liveBroadcastContent", "none")          # live / upcoming / none
    d = duree_s(it["contentDetails"].get("duration"))
    if etat == "live":
        genre = "live"
    elif etat == "upcoming":
        genre = "avenir"
    elif ls.get("actualEndTime"):
        genre = "replay"
    elif 0 < d <= 180:
        genre = "short"
    else:
        genre = "video"
    lien = f"https://www.youtube.com/shorts/{vid}" if genre == "short" else f"https://www.youtube.com/watch?v={vid}"
    th = sn.get("thumbnails") or {}
    mini = next((th[k]["url"] for k in ("maxres", "standard", "high", "medium", "default") if k in th), "")
    return {"id": vid, "titre": sn.get("title", ""), "desc": sn.get("description", ""), "chaine": sn.get("channelId"),
            "nom_chaine": sn.get("channelTitle", ""), "public": st.get("privacyStatus") == "public",
            "publie": quand(sn.get("publishedAt")), "debut": quand(ls.get("actualStartTime") or ls.get("scheduledStartTime")),
            "prevu": quand(ls.get("scheduledStartTime")), "genre": genre, "duree": d, "lien": lien, "mini": mini}


def bandeau(v):
    if v["genre"] == "live":
        return "🔴 EN DIRECT MAINTENANT", "EN DIRECT MAINTENANT"
    if v["genre"] == "avenir" and v["prevu"]:
        p = v["prevu"].astimezone(PARIS)
        jour = "aujourd'hui" if p.date() == dt.datetime.now(PARIS).date() else f"{JOURS[p.weekday()]} {p.day:d}"
        return f"🗓 {jour.capitalize()} à {p:%Hh%M} sur YouTube", f"{jour.upper()} À {p:%HH%M}"
    if v["genre"] == "short":
        return "⚡ Nouveau Short", "NOUVEAU SHORT"
    if v["genre"] == "replay":
        return "📺 Le replay du direct", "REPLAY DU DIRECT"
    return "🎬 Nouvelle vidéo", "NOUVELLE VIDÉO"


def texte_facebook(v):
    b, _ = bandeau(v)
    a = accroche(v["desc"])
    return "\n\n".join(x for x in [f"{b} — {v['titre']}", a, f"▶ {v['lien']}", " ".join(hashtags(v['desc'], v['titre'])[:8])] if x)


def texte_instagram(v):
    b, _ = bandeau(v)
    a = accroche(v["desc"])
    fin = "🔗 La vidéo complète est sur YouTube : lien en bio."
    if v["genre"] == "live":
        fin = "🔗 Le direct est sur YouTube : lien en bio."
    elif v["genre"] == "avenir":
        fin = "🔗 Rendez-vous sur YouTube : lien en bio (activez la cloche 🔔)."
    t = "\n\n".join(x for x in [f"{b} — {v['titre']}", a, fin, " ".join(hashtags(v['desc'], v['titre'])[:25])] if x)
    return t[:2150]


# ------------------------------------------------------------------ teaser vertical 15 s
def police(taille):
    from PIL import ImageFont
    for f in ("/usr/share/fonts/truetype/noto/NotoSans-Black.ttf", "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        if os.path.exists(f):
            return ImageFont.truetype(f, taille)
    return ImageFont.load_default()


def calque(v, chemin, haut_video):
    """PNG transparent 1080×1920 : badge + gros titre en haut, appel « LIEN EN BIO » en bas (lisible sur téléphone)."""
    from PIL import Image, ImageDraw
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    _, badge = bandeau(v)
    fb = police(46)
    bw = d.textlength(badge, font=fb) + 56
    d.rounded_rectangle([(W - bw) / 2, 70, (W + bw) / 2, 150], 14, fill=(208, 20, 31, 255))
    d.text((W / 2, 110), badge, font=fb, fill="white", anchor="mm")
    titre = re.sub(r"[^\w\sÀ-ÿ'’«»:?!.,%€$&()/-]", "", v["titre"]).strip()
    titre = re.sub(r"\s+([:?!»])", "\u00a0\\1", re.sub(r"«\s+", "«\u00a0", titre))   # jamais « : » en début de ligne
    for taille in (84, 76, 68, 60, 54):
        ft = police(taille)
        lignes = textwrap.wrap(titre, width=max(10, int(W * 0.88 / (taille * 0.56))))
        if len(lignes) <= 4:
            break
    lignes = lignes[:4]
    y = 190
    for l in lignes:
        d.text((W / 2, y), l, font=ft, fill="white", anchor="ma", stroke_width=6, stroke_fill="black")
        y += int(taille * 1.12)
    # appel à l'action
    d.rectangle([0, H - 300, W, H - 150], fill=(0, 0, 0, 215))
    d.rectangle([0, H - 300, W, H - 292], fill=(208, 20, 31, 255))
    fc = police(62)
    tw = d.textlength("LA SUITE SUR YOUTUBE", font=fc)
    x0 = (W - tw - 70) / 2
    d.polygon([(x0, H - 272), (x0, H - 228), (x0 + 40, H - 250)], fill=(255, 255, 255, 255))   # ▶ dessiné (pas de glyphe manquant)
    d.text((x0 + 70, H - 250), "LA SUITE SUR YOUTUBE", font=fc, fill="white", anchor="lm")
    d.text((W / 2, H - 185), "LIEN EN BIO · LE JOURNAL DU NON", font=police(40), fill=(255, 210, 0, 255), anchor="mm")
    im.save(chemin)
    return y


def telecharger(v, dest):
    """Les 16 premières secondes (là où est le passage le plus choc). Échec fréquent depuis GitHub : pas grave."""
    if v["genre"] in ("live", "avenir"):
        return False
    try:
        subprocess.run(["yt-dlp", "-q", "--no-playlist", "--no-warnings", "-f", "bv*[height<=1080]+ba/b[height<=1080]/b",
                        "--download-sections", "*0-16", "--force-keyframes-at-cuts", "-o", dest, v["lien"]],
                       check=True, timeout=240, capture_output=True)
        return os.path.exists(dest) and os.path.getsize(dest) > 50_000
    except Exception as e:  # noqa: BLE001
        print(f"   téléchargement YouTube refusé ({str(e)[:120]}) : teaser animé depuis la miniature")
        return False


def teaser(v, dossier):
    os.makedirs(dossier, exist_ok=True)
    src, png, out = f"{dossier}/src.mp4", f"{dossier}/calque.png", f"{dossier}/teaser.mp4"
    bas_titre = calque(v, png, 0)
    enc = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p", "-r", "30",
           "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-movflags", "+faststart"]
    if telecharger(v, src):
        zone_h = H - 300 - (bas_titre + 30)
        vf = (f"[0:v]split[s1][s2];[s1]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=24:3,eq=brightness=-0.25[f];"
              f"[s2]scale={W}:{zone_h}:force_original_aspect_ratio=decrease[v];"
              f"[f][v]overlay=(W-w)/2:{bas_titre + 30}+({zone_h}-h)/2[b];[b][1:v]overlay=0:0,format=yuv420p[o]")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", src, "-i", png, "-filter_complex", vf, "-map", "[o]",
                        "-map", "0:a?", "-t", "15", *enc, out], check=True, timeout=600)
        return out, "début de la vidéo"
    r = requests.get(v["mini"], timeout=30)
    r.raise_for_status()
    open(f"{dossier}/mini.jpg", "wb").write(r.content)
    zone_h = H - 300 - (bas_titre + 30)
    vf = (f"[0:v]split[s1][s2];[s1]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=24:3,eq=brightness=-0.3[f];"
          f"[s2]scale={W * 2}:-2,zoompan=z='min(1+0.0002*on,1.05)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={W}x{int(W * 9 / 16)}:fps=30[v];"
          f"[f][v]overlay=0:{bas_titre + 30}+({zone_h}-h)/2[b];[b][1:v]overlay=0:0,format=yuv420p[o]")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-i", f"{dossier}/mini.jpg", "-i", png,
                    "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-filter_complex", vf, "-map", "[o]", "-map", "2:a",
                    "-t", "9", *enc, out], check=True, timeout=600)
    return out, "miniature animée"


# ------------------------------------------------------------------ Meta
def meta(methode, chemin, **p):
    p.setdefault("access_token", os.environ["FB_PAGE_TOKEN"])
    r = requests.request(methode, f"{API}/{chemin}", data=p if methode == "POST" else None,
                         params=p if methode == "GET" else None, timeout=120)
    j = r.json() if r.content else {}
    if r.status_code >= 400 or "error" in j:
        raise RuntimeError(f"{chemin} : {(j.get('error') or {}).get('message') or r.text[:300]}")
    return j


def facebook(v):
    return meta("POST", f"{os.environ['FB_PAGE_ID']}/feed", message=texte_facebook(v), link=v["lien"]).get("id")


def instagram(fichier, legende, type_media="REELS"):
    ig, tok = os.environ["IG_USER_ID"], os.environ["FB_PAGE_TOKEN"]
    p = {"media_type": type_media, "upload_type": "resumable"}
    if type_media == "REELS":
        p.update(caption=legende, share_to_feed="true")
    c = meta("POST", f"{ig}/media", **p)
    taille = os.path.getsize(fichier)
    with open(fichier, "rb") as f:
        r = requests.post(c["uri"], data=f, timeout=600,
                          headers={"Authorization": f"OAuth {tok}", "offset": "0", "file_size": str(taille)})
    if r.status_code >= 400:
        raise RuntimeError(f"envoi Instagram : {r.text[:300]}")
    for _ in range(60):
        s = meta("GET", c["id"], fields="status_code,status")
        if s.get("status_code") == "FINISHED":
            break
        if s.get("status_code") in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram a refusé la vidéo : {s.get('status')}")
        time.sleep(10)
    else:
        raise RuntimeError("Instagram : traitement trop long")
    return meta("POST", f"{ig}/media_publish", creation_id=c["id"]).get("id")


# ------------------------------------------------------------------ état (jamais deux fois)
def lire_etat():
    try:
        return json.load(open(ETAT, encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def ecrire_etat(e):
    os.makedirs(os.path.dirname(ETAT), exist_ok=True)
    # ne garde que les 400 dernières vidéos
    e = dict(sorted(e.items(), key=lambda kv: kv[1].get("date", ""))[-400:])
    json.dump(e, open(ETAT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def main():
    manquants = [s for s in ("FB_PAGE_ID", "FB_PAGE_TOKEN") if not os.getenv(s)]   # Instagram : facultatif
    tok = yt_token()
    moi = yt(tok, "channels", part="id", mine="true")["items"][0]["id"]
    vid = id_depuis(os.getenv("VIDEO", ""))
    if not vid:   # lancé à la main sans lien : la dernière vidéo de la chaîne
        up = "UU" + moi[2:]
        vid = yt(tok, "playlistItems", part="contentDetails", playlistId=up, maxResults=1)["items"][0]["contentDetails"]["videoId"]
    v = info_video(tok, vid)
    forcer = os.getenv("FORCER") == "oui"
    if not v:
        return resume(f"Vidéo {vid} introuvable (supprimée ?) : rien.")
    if v["chaine"] != moi:
        return resume(f"« {v['titre']} » n'est pas sur la chaîne FR : rien (la chaîne arabe n'est jamais concernée).")
    if not v["public"]:
        return resume(f"« {v['titre']} » n'est pas publique (privée / non répertoriée) : rien.")
    repere = v["debut"] or v["publie"]
    if v["genre"] != "avenir" and not forcer and repere and \
            (dt.datetime.now(dt.timezone.utc) - repere).total_seconds() > FRAIS_H * 3600:
        return resume(f"« {v['titre']} » date de plus de {FRAIS_H:.0f} h : simple modification d'une ancienne vidéo, rien n'est republié.")
    etat = lire_etat()
    deja = etat.get(vid, {})
    # une Première / un direct annoncé peut repartir UNE fois quand il démarre ; sinon jamais deux fois
    if deja and not forcer and not (deja.get("genre") == "avenir" and v["genre"] == "live"):
        return resume(f"« {v['titre']} » déjà publiée sur Facebook/Instagram le {deja.get('date', '?')} : rien.")
    if manquants:
        return resume("::warning::Facebook / Instagram pas encore configurés (secrets manquants : " + ", ".join(manquants) + ").",
                      f"Vidéo prête à partir : « {v['titre']} » ({v['lien']}).")
    resume(f"### 📣 « {v['titre']} » ({v['genre']}) → Facebook + Instagram", "", v["lien"], "")
    ok, fait = True, {}
    try:
        fait["facebook"] = facebook(v)
        resume(f"✅ Facebook : post avec lien cliquable ({fait['facebook']})")
    except Exception as e:  # noqa: BLE001
        ok = False
        resume(f"::error title=Facebook::{str(e)[:300]}")
    if not os.getenv("IG_USER_ID"):
        resume("Instagram non branché (facultatif) : Facebook seulement.")
    else:
      try:
        f, origine = teaser(v, "teaser")
        fait["instagram"] = instagram(f, texte_instagram(v))
        resume(f"✅ Instagram : Reel teaser ({origine}) — « lien en bio »")
        if v["genre"] in ("live", "avenir"):
            try:
                fait["story"] = instagram(f, "", "STORIES")
                resume("✅ Instagram : story")
            except Exception as e:  # noqa: BLE001
                resume(f"::warning title=Story Instagram::{str(e)[:200]}")
      except Exception as e:  # noqa: BLE001
        ok = False
        resume(f"::error title=Instagram::{str(e)[:300]}")
    if fait:
        etat[vid] = {"date": dt.datetime.now(PARIS).strftime("%Y-%m-%d %H:%M"), "genre": v["genre"], "titre": v["titre"][:90], **fait}
        ecrire_etat(etat)
    if not ok:
        sys.exit(1)


if __name__ == "__main__":
    main()
