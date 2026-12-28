#!/usr/bin/env python3
"""APRÈS LE LIVE — découpe et programmation automatiques des Shorts et des reportages (fr et ar).

Deux étapes, lancées sans cron :
  attendre   : lancée par l'appli Prompteur quand tu as lu la CLÔTURE. Attend que ton direct soit terminé sur YouTube,
               puis demande à Push-overlay (Video to Shorts, formule « depuis le script ») de découper le replay ;
               lui envoie aussi ce qui marche sur ta chaîne (tableau de bord : meilleurs titres, meilleurs jours).
  programmer : lancée par Push-overlay quand tout est rendu. Envoie chaque Short et chaque reportage sur YouTube en
               PRIVÉ PROGRAMMÉ (publication automatique au créneau choisi), avec titre, description (mots-clés compris),
               hashtags, mots-clés YouTube et miniature des reportages. Jamais deux fois la même vidéo (relance sans risque).

Créneaux : jours où TON public regarde le plus (tableau de bord), jamais samedi/dimanche (jours de tes directs), un seul
envoi par créneau, à la suite de ce qui est déjà programmé sur la chaîne. Heures (modifiables par variables du dépôt) :
  fr : Shorts 12:30, reportages 18:30 (heure de Paris) ; ar : Shorts 13:00, reportages 20:30 (heure de Riyad).
"""
import datetime as dt
import json
import re
import os
import sys
import time
from zoneinfo import ZoneInfo

import requests

API_D = "https://www.googleapis.com/youtube/v3"
UP = "https://www.googleapis.com/upload/youtube/v3"
CH = os.environ.get("CHAINE", "fr").strip().lower()[:2]
AR = CH == "ar"
TZ = ZoneInfo("Asia/Riyadh" if AR else "Europe/Paris")
PARIS = ZoneInfo("Europe/Paris")
# catégorie YouTube : Gulf Think-Tank (ar) = People & Blogs (22), Le Journal du NON (fr) = Actualités et politique (25)
CATEGORIE = "22" if AR else "25"
H_SHORT = os.environ.get("HEURE_SHORTS") or ("13:00" if AR else "12:30")
H_REP = os.environ.get("HEURE_REPORTAGES") or ("20:30" if AR else "18:30")
# 2e Short du jour, le soir (après la Première de l'heure de pointe) — les Shorts d'un live sortent tous en ~4 jours
H_SHORT2 = os.environ.get("HEURE_SHORTS_2") or ("22:00" if AR else "21:00")
# SHORTS Le Journal du NON (heure de Paris) : 1 par jour au créneau top DU JOUR (mobile, public 40 ans +) — midi en semaine
# (pause déjeuner), 09:30 le week-end (petit-déjeuner). Un Short et une Première peuvent sortir le même jour.
# Réglable : variable CRENEAUX_SHORTS_FR = 7 heures de lundi à dimanche, ex. « 12:00,12:00,12:00,12:00,12:00,09:30,09:30 ».
_v = [x.strip() for x in (os.environ.get("CRENEAUX_SHORTS_FR") or "").split(",")]
SHORTS_FR = _v if len(_v) == 7 and all(re.fullmatch(r"\d{1,2}:\d{2}", x) for x in _v) else \
    ["12:00", "12:00", "12:00", "12:00", "12:00", "09:30", "09:30"]
SUM = os.environ.get("GITHUB_STEP_SUMMARY", "/dev/stdout")
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
TOK = None


def resume(*lignes):
    with open(SUM, "a", encoding="utf-8") as f:
        f.write("\n".join(lignes) + "\n")


def jeton():
    r = requests.post("https://oauth2.googleapis.com/token", data={
        "client_id": os.environ["GOOGLE_CLIENT_ID"], "client_secret": os.environ["GOOGLE_CLIENT_SECRET"],
        "refresh_token": os.environ["GOOGLE_REFRESH_TOKEN"], "grant_type": "refresh_token"}, timeout=30)
    j = r.json()
    if "access_token" not in j:
        sys.exit(f"::error::Autorisation Google refusée ({j.get('error')}). Elle est à refaire (workflow d'autorisation habituel).")
    if "auth/youtube" not in j.get("scope", ""):
        sys.exit("::error::L'autorisation Google ne permet pas d'envoyer des vidéos (il manque le droit YouTube).")
    return j["access_token"]


def api(method, url, **kw):
    for essai in range(4):
        r = requests.request(method, url, headers={"Authorization": f"Bearer {TOK}", **kw.pop("headers", {})}, timeout=kw.pop("timeout", 60), **kw)
        if r.status_code in (500, 502, 503, 504):
            time.sleep(10 * (essai + 1))
            continue
        return r
    return r


# ------------------------------------------------------------------------------------------------------------ attendre
def dernier_direct():
    """Le direct le plus récent de la chaîne (en cours ou terminé) : (id, état, titre)."""
    best = None
    for st in ("active", "completed"):
        r = api("GET", f"{API_D}/liveBroadcasts", params={"part": "id,snippet,status", "broadcastStatus": st, "broadcastType": "all", "maxResults": 5})
        for b in r.json().get("items", []) if r.status_code == 200 else []:
            t = b["snippet"].get("actualStartTime") or b["snippet"].get("scheduledStartTime") or ""
            if not best or t > best[3]:
                best = (b["id"], b["status"]["lifeCycleStatus"], b["snippet"]["title"], t)
    return best


def stats():
    """Ce qui marche sur la chaîne, d'après le dernier tableau de bord (meilleurs titres, rétention, meilleurs jours)."""
    try:
        d = json.load(open("tableau.json", encoding="utf-8"))
    except Exception:
        return {}
    vids = [v for v in d.get("videos", []) if v.get("titre")]
    top = sorted(vids, key=lambda v: v.get("views") or 0, reverse=True)[:8]
    fuite = sorted([v for v in vids if (v.get("subscribersLost") or 0) > (v.get("subscribersGained") or 0)],
                   key=lambda v: (v.get("subscribersLost") or 0) - (v.get("subscribersGained") or 0), reverse=True)[:4]
    jours = d.get("jours") or {}
    return {"meilleurs": [{"titre": v["titre"][:110], "vues": v.get("views"), "pct": round(v.get("averageViewPercentage") or 0)} for v in top],
            "a_eviter": [v["titre"][:110] for v in fuite],
            "jours": sorted(jours, key=lambda k: jours[k], reverse=True)}


def attendre():
    global TOK
    TOK = jeton()
    limite = time.time() + float(os.environ.get("ATTENTE_MAX_MIN", "45")) * 60
    vu = None
    while True:
        b = dernier_direct()
        if b and b[1] == "complete":
            age = (dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(b[3].replace("Z", "+00:00"))).total_seconds() if b[3] else 0
            if age < 24 * 3600:
                break
        if b and b[1] != vu:
            print(f"Direct « {b[2]} » : {b[1]} — j'attends la fin…")
            vu = b[1]
        if time.time() > limite:
            sys.exit("::error::Ton direct n'est toujours pas terminé sur YouTube après l'attente maximale : relance « Après le live » quand il l'est.")
        time.sleep(60)
        if time.time() > limite - 3000:
            TOK = jeton()            # le jeton Google dure 1 h
    vid, _, titre, _ = b
    print(f"Direct terminé : « {titre} » (https://youtu.be/{vid})")
    payload = {"event_type": "decoupe-live", "client_payload": {
        "video_url": f"https://www.youtube.com/watch?v={vid}", "chaine": CH, "chaine_id": f"live-{vid}",
        "formule": "depuis le script", "origine": f"direct « {titre[:80]} »", "stats": stats()}}
    r = requests.post(f"https://api.github.com/repos/{os.environ.get('DEPOT_DECOUPE', 'MaxMcNeil/Push-overlay')}/dispatches",
                      headers={"Authorization": f"Bearer {os.environ['PUBLI_TOKEN']}", "Accept": "application/vnd.github+json"},
                      json=payload, timeout=30)
    if r.status_code != 204:
        sys.exit(f"::error::Push-overlay n'a pas accepté la demande de découpe (HTTP {r.status_code} : {r.text[:200]}). "
                 "Le jeton PUBLI_TOKEN doit avoir accès à Push-overlay (Contents : Read and write).")
    resume(f"### ✂️ Découpe demandée à Push-overlay — direct « {titre} »", f"https://youtu.be/{vid}",
           "Les Shorts et reportages seront programmés tout seuls sur YouTube à la fin de la découpe.")


# ------------------------------------------------------------------------------------------------------------ programmer
def deja_programmes():
    """Dates déjà prises (vidéos privées programmées ou publiées récemment) : jamais deux sorties au même créneau."""
    pris = set()
    r = api("GET", f"{API_D}/channels", params={"part": "contentDetails", "mine": "true"})
    up = r.json()["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    r = api("GET", f"{API_D}/playlistItems", params={"part": "contentDetails", "playlistId": up, "maxResults": 50})
    ids = [x["contentDetails"]["videoId"] for x in r.json().get("items", [])]
    if ids:
        r = api("GET", f"{API_D}/videos", params={"part": "status,snippet", "id": ",".join(ids)})
        for v in r.json().get("items", []):
            t = v["status"].get("publishAt") or v["snippet"].get("publishedAt")
            if t:
                pris.add(dt.datetime.fromisoformat(t.replace("Z", "+00:00")).astimezone(TZ).replace(second=0, microsecond=0))
    return pris


def premiere_recente(jours=7):
    """(28/12/2026, chaîne FR) UNE Première par semaine : date de la dernière vidéo LONGUE (plus de 3 min, hors directs) sortie
    dans les 7 derniers jours ou déjà programmée — None si la semaine est libre. En cas de doute (API muette) : None."""
    try:
        r = api("GET", f"{API_D}/channels", params={"part": "contentDetails", "mine": "true"}).json()
        up = r["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
        ids = [x["contentDetails"]["videoId"] for x in api("GET", f"{API_D}/playlistItems", params={"part": "contentDetails", "playlistId": up, "maxResults": 50}).json().get("items", [])]
        if not ids:
            return None
        lim = dt.datetime.now(TZ) - dt.timedelta(days=jours)
        dern = None
        for v in api("GET", f"{API_D}/videos", params={"part": "status,snippet,contentDetails,liveStreamingDetails", "id": ",".join(ids)}).json().get("items", []):
            if "liveStreamingDetails" in v:
                continue
            m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", v["contentDetails"].get("duration") or "")
            if not m or sum(int(x or 0) * k for x, k in zip(m.groups(), (86400, 3600, 60, 1))) <= 180:
                continue
            t = v["status"].get("publishAt") or v["snippet"].get("publishedAt")
            if t:
                q = dt.datetime.fromisoformat(t.replace("Z", "+00:00")).astimezone(TZ)
                if q >= lim and (dern is None or q > dern):
                    dern = q
        return dern
    except Exception as e:  # noqa: BLE001
        print(f"::warning::Première de la semaine non vérifiée ({str(e)[:100]})")
        return None


def duree_fichier(f):
    try:
        import subprocess
        return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", f],
                                    capture_output=True, text=True, timeout=60).stdout.strip() or 0)
    except Exception:  # noqa: BLE001
        return 0.0


def creneaux(jours_pref, heure, n, pris, apres):
    """n créneaux : jours ouvrés (lun→ven), les meilleurs jours du public d'abord (dans les 7 jours qui suivent)."""
    hh, mm = (int(x) for x in heure.split(":"))
    rang = {int(k): i for i, k in enumerate(jours_pref)} if jours_pref else {}
    out, semaine = [], 0
    while len(out) < n and semaine < 6:
        cand = []
        for k in range(1, 8):
            d = (apres + dt.timedelta(days=k + 7 * semaine)).date()
            if d.weekday() >= 5:                 # samedi, dimanche : tes directs
                continue
            t = dt.datetime(d.year, d.month, d.day, hh, mm, tzinfo=TZ)
            if t <= apres + dt.timedelta(hours=3) or t in pris or t in out:
                continue
            cand.append(t)
        cand.sort(key=lambda t: (rang.get(t.weekday(), 9), t))
        out += cand[: n - len(out)]
        semaine += 1
    return sorted(out)


def creneaux_shorts(n, pris, apres, par_jour=2):
    """Shorts d'un live : 1 par jour au créneau de meilleure portée (fr), 2 par jour (ar), week-end compris, dès aujourd'hui si l'heure n'est pas passée (≥ 2 h),
    jamais sur un créneau pris (décalé de 30 min) — tout sort en ~n/2 jours, tant que l'actualité est chaude."""
    out, k = [], 0
    while len(out) < n and k < 60:
        d = (apres + dt.timedelta(days=k)).date()
        heures = ([SHORTS_FR[d.weekday()]] if not AR else [H_SHORT, H_SHORT2])[:max(1, par_jour)]
        for h in heures:
            hh, mm = (int(x) for x in h.split(":"))
            t = dt.datetime(d.year, d.month, d.day, hh, mm, tzinfo=TZ)
            while t in pris or t in out:
                t += dt.timedelta(minutes=30)
            if t >= apres + dt.timedelta(hours=2) and len(out) < n:
                out.append(t)
        k += 1
    return sorted(out)


def envoyer(fichier, meta, quand):
    # référencement commun (seo.py) : mots internes retirés, 3 villes du pays du sujet, limites YouTube, chapitres valides
    try:
        import seo
        d_, t_, n_ = seo.optimiser(meta.get("titre", ""), meta.get("description", ""), meta.get("tags_yt", []), CH)
        ti_ = seo.titre_pays(meta.get("titre", ""), d_, CH)          # Oman : « سلطنة عمان: » en tête du titre
        if ti_ != meta.get("titre", ""):
            n_ = list(n_) + [f"titre : « {ti_} »"]
        _PL_PAYS["nom"] = seo.playlist_pays(ti_, d_, CH)              # chaîne arabe : playlist du pays traité
        meta = {**meta, "titre": ti_, "description": d_, "tags_yt": t_}
        if n_:
            print("  référencement : " + " · ".join(n_))
    except Exception as e:  # noqa: BLE001 - jamais bloquant
        print(f"  référencement ignoré ({str(e)[:80]})")
    corps = {"snippet": {"title": meta["titre"][:100], "description": meta["description"][:4900], "tags": meta.get("tags_yt", [])[:30],
                         "categoryId": CATEGORIE, "defaultLanguage": CH, "defaultAudioLanguage": CH},
             "status": {"privacyStatus": "private", "publishAt": quand.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z"),
                        "selfDeclaredMadeForKids": False, "containsSyntheticMedia": False}}
    taille = os.path.getsize(fichier)
    r = api("POST", f"{UP}/videos", params={"uploadType": "resumable", "part": "snippet,status"}, json=corps,
            headers={"X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(taille)})
    if r.status_code != 200:
        raise RuntimeError(f"début d'envoi refusé (HTTP {r.status_code} : {r.text[:300]})")
    url = r.headers["Location"]
    with open(fichier, "rb") as f:
        for essai in range(5):
            f.seek(0)
            r = requests.put(url, data=f, headers={"Authorization": f"Bearer {TOK}", "Content-Type": "video/mp4"}, timeout=3600)
            if r.status_code in (200, 201):
                vid = r.json()["id"]
                regler(vid)
                return vid
            time.sleep(15 * (essai + 1))
    raise RuntimeError(f"envoi échoué (HTTP {r.status_code} : {r.text[:300]})")


# Réglages posés sur TOUTE vidéo publiée automatiquement (Shorts, Premières, posts 🐑, directs programmés) :
#  • promotion payante : non   • contenu modifié / généré par IA : non   • chaîne FR : ajoutée à la playlist ci-dessous
PLAYLIST_FR = os.environ.get("PLAYLIST_FR") or "FRANCE : LE POUVOIR TREMBLE !"
_PL = {}
_PL_PAYS = {"nom": ""}          # chaîne arabe : nom de la playlist du pays de la vidéo en cours (posé par envoyer)
_PL_AR = {}                     # cache nom → identifiant


PLAYLIST_PODCAST_FR = os.environ.get("PLAYLIST_PODCAST_FR") or "DOSSIERS CHAUDS : L'ACTUALITÉ SANS FILTRE | France • Belgique • Suisse • Québec"
PLAYLIST_LIVES_FR = PLAYLIST_FR


def _choisir_playlist(P, type_video):
    """🎙️ Live PODCAST (script OSINT style « podcast », 23/12/2026) : le replay et les Premières vont dans la playlist podcast ;
    les Shorts restent dans la playlist habituelle. Tout autre live : playlist habituelle."""
    global PLAYLIST_FR
    voulu = PLAYLIST_PODCAST_FR if (P.get("podcast") and type_video != "short") else PLAYLIST_LIVES_FR
    if voulu != PLAYLIST_FR:
        PLAYLIST_FR = voulu
        _PL.clear()


def _playlist_id():
    """Playlist FR retrouvée par son nom (pas d'identifiant à retenir ; émoji et casse ignorés)."""
    if "id" in _PL:
        return _PL["id"]
    cle = lambda t: re.sub(r"[^\w]+", " ", (t or "").lower()).strip()
    voulu, tok, _PL["id"] = cle(PLAYLIST_FR), None, ""
    for _ in range(10):
        j = api("GET", f"{API_D}/playlists", params={"part": "snippet", "mine": "true", "maxResults": 50,
                                                      **({"pageToken": tok} if tok else {})}).json()
        for it in j.get("items", []):
            if cle(it["snippet"]["title"]) == voulu:
                _PL["id"] = it["id"]
                return _PL["id"]
        tok = j.get("nextPageToken")
        if not tok:
            break
    print(f"::warning::Playlist « {PLAYLIST_FR} » introuvable sur la chaîne : vidéo publiée sans playlist.")
    return ""


def _playlist_ar(nom):
    """Playlist de la chaîne arabe retrouvée par son NOM (ponctuation, émojis et casse ignorés)."""
    if not nom:
        return ""
    if nom in _PL_AR:
        return _PL_AR[nom]
    cle = lambda t: re.sub(r"[^\w]+", " ", (t or "").lower()).strip()
    voulu, tok, _PL_AR[nom] = cle(nom), None, ""
    for _ in range(10):
        j = api("GET", f"{API_D}/playlists", params={"part": "snippet", "mine": "true", "maxResults": 50,
                                                      **({"pageToken": tok} if tok else {})}).json()
        for it in j.get("items", []):
            if cle(it["snippet"]["title"]) == voulu:
                _PL_AR[nom] = it["id"]
                return it["id"]
        tok = j.get("nextPageToken")
        if not tok:
            break
    print(f"::warning::Playlist « {nom} » introuvable sur la chaîne arabe : vidéo publiée sans playlist.")
    return ""


def regler(vid):
    """Promotion payante = non, IA = non ; chaîne FR : dans la playlist. Jamais bloquant (avertissement seulement)."""
    if not vid:
        return
    try:
        r = api("PUT", f"{API_D}/videos", params={"part": "paidProductPlacementDetails"},
                json={"id": vid, "paidProductPlacementDetails": {"hasPaidProductPlacement": False}})
        if r.status_code != 200:
            print(f"::warning::{vid} : « promotion payante = non » non posé (HTTP {r.status_code})")
        st = (api("GET", f"{API_D}/videos", params={"part": "status", "id": vid}).json().get("items") or [{}])[0].get("status")
        if st and st.get("containsSyntheticMedia") is not False:
            st = {k: v for k, v in st.items() if k in ("privacyStatus", "publishAt", "license", "embeddable", "publicStatsViewable",
                                                       "selfDeclaredMadeForKids")}
            st["containsSyntheticMedia"] = False
            api("PUT", f"{API_D}/videos", params={"part": "status"}, json={"id": vid, "status": st})
        if CH == "fr" and (pl := _playlist_id()):
            deja = api("GET", f"{API_D}/playlistItems", params={"part": "id", "playlistId": pl, "videoId": vid}).json().get("items")
            if not deja:
                r = api("POST", f"{API_D}/playlistItems", params={"part": "snippet"},
                        json={"snippet": {"playlistId": pl, "resourceId": {"kind": "youtube#video", "videoId": vid}}})
                print(f"  + playlist « {PLAYLIST_FR} »" if r.status_code == 200 else f"::warning::{vid} : ajout à la playlist refusé (HTTP {r.status_code})")
        if CH == "ar" and (pl := _playlist_ar(_PL_PAYS.get("nom", ""))):
            deja = api("GET", f"{API_D}/playlistItems", params={"part": "id", "playlistId": pl, "videoId": vid}).json().get("items")
            if not deja:
                r = api("POST", f"{API_D}/playlistItems", params={"part": "snippet"},
                        json={"snippet": {"playlistId": pl, "resourceId": {"kind": "youtube#video", "videoId": vid}}})
                print(f"  + playlist « {_PL_PAYS['nom']} »" if r.status_code == 200 else f"::warning::{vid} : ajout à la playlist refusé (HTTP {r.status_code})")
    except Exception as e:  # noqa: BLE001
        print(f"::warning::{vid} : réglages (playlist / promotion / IA) non posés ({e})")


def alerte_quota():
    """Quota YouTube épuisé : notification sur le téléphone (issue GitHub) avec la ligne Termux pour finir demain matin."""
    tag = os.environ.get("TAG_PAQUET", ""); depot = os.environ.get("DEPOT_PAQUET", "MaxMcNeil/Push-overlay")
    ligne = (f"gh api repos/{os.environ.get('GITHUB_REPOSITORY', 'MaxMcNeil/liveYOUTUBE-AUTO')}/dispatches -f event_type=programmer-decoupe "
             f"-f 'client_payload[tag]={tag}' -f 'client_payload[chaine]={CH}' -f 'client_payload[depot]={depot}'")
    corps = ("Le quota YouTube du jour est épuisé (environ 6 envois par jour) : les vidéos restantes ne sont pas encore programmées.\n\n"
             "Le quota revient chaque jour vers **9 h (Paris)**. Colle alors cette ligne dans **Termux** : rien ne sera envoyé deux fois.\n\n"
             f"```\n{ligne}\n```\n\n@MaxMcNeil")
    resume("### ⚠ Quota YouTube épuisé", "Relance demain après 9 h (Paris) :", "```", ligne, "```")
    try:
        requests.post(f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}/issues",
                      headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}", "Accept": "application/vnd.github+json"},
                      json={"title": f"⚠ Quota YouTube épuisé ({CH}) : finir la programmation demain", "body": corps}, timeout=30)
    except Exception as e:
        print(f"(alerte non envoyée : {e})")


def chapitres_replay(P):
    """📑 CHAPITRES DU REPLAY (23/12/2026) : chapitres horodatés sur ta voix (Push-overlay depuis-script.mjs) + référencement
    commun (seo.py) posés sur la description du replay. Idempotent (rien n'est renvoyé si c'est déjà fait), jamais bloquant."""
    ch = P.get("chapitres_replay") or []
    if P.get("podcast") and CH == "fr":        # 🎙️ live podcast : le replay rejoint la playlist podcast
        try:
            vid0 = (re.search(r"(?:youtu\.be/|v=|/live/)([\w-]{11})", P.get("replay") or "") or [None, None])[1]
            if vid0:
                _choisir_playlist(P, "replay")
                regler(vid0)
                print(f"🎙️ Live podcast : replay ajouté à la playlist « {PLAYLIST_FR} »")
        except Exception as e:  # noqa: BLE001
            print(f"::warning::replay du live podcast non ajouté à la playlist ({str(e)[:80]})")
    try:
        vid = (re.search(r"(?:youtu\.be/|v=|/live/)([\w-]{11})", P.get("replay") or "") or [None, None])[1]
        if not vid:
            d = dernier_direct()
            vid = d[0] if d else None
        if not vid or len(ch) < 3:
            print(f"Chapitres du replay : {'aucun replay trouvé' if not vid else 'moins de 3 chapitres retrouvés dans ta voix'} → rien à poser")
            return
        import seo
        it = (api("GET", f"{API_D}/videos", params={"part": "snippet", "id": vid}).json().get("items") or [None])[0]
        if not it:
            print("Chapitres du replay : replay introuvable"); return
        sn = it["snippet"]
        desc = sn.get("description", "")
        long = ch[-1]["t"] >= 3600
        bloc = "\n".join(f"{seo._ts(int(c['t']), long)} {c['titre']}" for c in ch)
        lignes = [l for l in desc.split("\n") if not seo.CHAP.match(l)]           # anciens chapitres retirés
        k = next((i for i, l in enumerate(lignes) if not l.strip() and i > 0), len(lignes))
        nouvelle = "\n".join(lignes[:k] + ["", bloc] + lignes[k:])
        nouvelle, tags, notes = seo.optimiser(sn.get("title", ""), nouvelle, sn.get("tags", []), CH)
        if nouvelle.strip() == desc.strip() and tags == sn.get("tags", []):
            print("Chapitres du replay : déjà en place"); return
        corps = {"id": vid, "snippet": {k_: sn[k_] for k_ in ("title", "categoryId", "defaultLanguage", "defaultAudioLanguage") if sn.get(k_)}}
        corps["snippet"].update({"description": nouvelle[:4990], "tags": tags[:30]})
        r = api("PUT", f"{API_D}/videos", params={"part": "snippet"}, json=corps)
        if r.status_code == 200:
            resume(f"### 📑 Replay : {len(ch)} chapitres horodatés ajoutés — https://youtu.be/{vid}", "```", bloc, "```")
            print(f"Chapitres du replay posés ({' · '.join(notes)})")
        else:
            print(f"::warning::Chapitres du replay non posés (HTTP {r.status_code} : {r.text[:150]})")
    except Exception as e:  # noqa: BLE001
        print(f"::warning::Chapitres du replay non posés ({str(e)[:120]})")


def programmer():
    global TOK
    TOK = jeton()
    P = json.load(open("paquet/publication.json", encoding="utf-8"))
    try:
        fait = json.load(open("paquet/programme.json", encoding="utf-8"))
    except Exception:
        fait = {}
    chapitres_replay(P)
    pris = deja_programmes()
    maintenant = dt.datetime.now(TZ)
    jours = (P.get("stats") or {}).get("jours") or []
    reps = [x for x in P["videos"] if x["type"] == "reportage" and x["fichier"] not in fait]
    shorts = [x for x in P["videos"] if x["type"] == "short" and x["fichier"] not in fait]
    # 🎬 CHAÎNE FR : UNE SEULE Première par semaine, la meilleure (28/12/2026 — 2 Premières/mois faisaient 330 vues à elles deux).
    # Semaine déjà prise (Première sortie il y a moins de 7 jours ou déjà programmée) → aucun reportage envoyé, gardés dans le
    # paquet. Sinon, un seul : celui qui dure le plus près de 10 min (le plus complet), les autres restent dans le paquet.
    note_hebdo = ""
    if reps and not AR and not P.get("podcast") and os.environ.get("PREMIERES_PAR_SEMAINE", "1") != "0":
        d_ = premiere_recente()
        if d_ and not any(r_["type"] == "reportage" for r_ in P["videos"] if r_["fichier"] in fait):
            note_hebdo = (f"🎬 Première de la semaine déjà prise (le {d_.astimezone(PARIS):%d/%m}) : {len(reps)} reportage(s) gardé(s) dans le "
                          "paquet, pas envoyé(s) — une seule Première par semaine.")
            reps = []
        elif any(r_["type"] == "reportage" for r_ in P["videos"] if r_["fichier"] in fait):
            reps = []          # la Première de ce live est déjà partie (relance) : pas de deuxième
        elif len(reps) > 1:
            dur = {x["fichier"]: duree_fichier(f"paquet/{x['fichier']}") for x in reps}
            best = min(reps, key=lambda x: (abs(dur[x["fichier"]] - 600), -dur[x["fichier"]]))
            note_hebdo = (f"🎬 Une seule Première cette semaine : « {best['titre']} » ({dur[best['fichier']] / 60:.0f} min) ; "
                          f"{len(reps) - 1} autre(s) reportage(s) gardé(s) dans le paquet.")
            reps = [best]
        if note_hebdo:
            print(note_hebdo)
    # REPORTAGES = vidéos HORIZONTALES : comme les Premières, au pic d'audience dans les 48 h (un par jour, meilleurs jours
    # du public d'abord, à l'heure de pointe HEURE_VIDEO_FR / _AR) — plus jamais repoussés à la semaine suivante
    from video_programmee import creneau_48h
    score = {int(k): len(jours) - i for i, k in enumerate(jours)}
    cr, p48, jours_pris = [], set(pris), set()
    for _ in reps:
        t, pourquoi = creneau_48h(score, os.environ.get("HEURE_VIDEO") or H_REP, p48, maintenant, TZ, jours_pris)
        cr.append(t); p48.add(t); jours_pris.add(t.date())
        print(f"Reportage → {t:%d/%m %H:%M} (pic d'audience, 48 h maximum)")
    cs = creneaux_shorts(len(shorts), pris | set(cr), maintenant, int(os.environ.get("SHORTS_PAR_JOUR") or ("2" if AR else "1")))
    lignes = []
    quota_epuise = False
    plan = list(zip(reps, cr)) + list(zip(shorts, cs))
    for x, quand in plan:
        f = f"paquet/{x['fichier']}"
        if not os.path.exists(f):
            print(f"::warning::{x['fichier']} absent du paquet : ignoré")
            continue
        if time.time() > float(os.environ.get("FIN_AVANT", "1e12")):
            print("::warning::temps du run presque écoulé : relance « Après le live → programmer » pour la suite (rien ne sera envoyé deux fois)")
            break
        desc = x["description"]
        # lien vers la vidéo complète : le reportage s'il sort avant ce Short, sinon le replay du direct
        lien = next((fait[r["fichier"]]["url"] for r in P["videos"] if r["type"] == "reportage" and r["fichier"] in fait
                     and fait[r["fichier"]]["quand"] <= quand.isoformat()), None) or P.get("replay")
        if x["type"] == "short" and lien:
            desc = desc.replace("{LIEN}", lien)
        if "{LIEN}" in desc and not P.get("replay"):
            # pas de replay (Shorts de la chaîne fond vert → Montage) : lien vers la chaîne, jamais une ligne vide
            global _LIEN_CH
            if "_LIEN_CH" not in globals():
                try:
                    c = api("GET", f"{API_D}/channels", params={"part": "snippet", "mine": "true"}).json()["items"][0]["snippet"]
                    cu = c.get("customUrl") or ""
                    _LIEN_CH = f"https://www.youtube.com/{cu if cu.startswith('@') else '@' + cu}/videos" if cu else ""
                except Exception:  # noqa: BLE001
                    _LIEN_CH = ""
            desc = desc.replace("{LIEN}", _LIEN_CH) if _LIEN_CH else re.sub(r"(?m)^▶[^\n]*\{LIEN\}[^\n]*\n?", "", desc)
        desc = desc.replace("{LIEN}", P.get("replay") or "").strip()
        _choisir_playlist(P, x["type"])
        try:
            vid = envoyer(f, {**x, "description": desc}, quand)
        except Exception as e:
            print(f"::error::{x['fichier']} : {e}")
            lignes.append(f"| ❌ | {x['titre']} | — | {str(e)[:80]} |")
            if "quota" in str(e).lower():   # quota YouTube du jour épuisé (≈ 6 envois / jour) : inutile d'insister
                quota_epuise = True
                break
            continue
        url = f"https://youtu.be/{vid}"
        fait[x["fichier"]] = {"id": vid, "url": url, "quand": quand.isoformat()}
        json.dump(fait, open("paquet/programme.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        note = ""
        if x.get("miniature") and os.path.exists(f"paquet/{x['miniature']}"):
            if x.get("type") == "reportage":   # 🖼️ jury expert : une miniature de reportage ratée est remplacée avant l'envoi
                try:
                    import miniature_expert
                    jury = miniature_expert.meilleure(f"paquet/{x['miniature']}", x["titre"], ar=bool(AR))
                except Exception as e:  # noqa: BLE001
                    jury = f"jury miniature indisponible ({str(e)[:80]})"
                print(f"   {jury}")
            r = requests.post(f"{UP}/thumbnails/set", params={"videoId": vid}, headers={"Authorization": f"Bearer {TOK}", "Content-Type": "image/jpeg"},
                              data=open(f"paquet/{x['miniature']}", "rb").read(), timeout=120)
            note = "miniature ✓" if r.status_code == 200 else f"miniature refusée ({r.status_code})"
        p = quand.astimezone(PARIS)
        lignes.append(f"| {'📼' if x['type'] == 'reportage' else '🎬'} | {x['titre']} | {JOURS[p.weekday()]} {p:%d/%m %H:%M} (Paris) | {url} {note} |")
        print(f"✓ {x['titre']} → {p:%d/%m %H:%M} Paris — {url}")
    if quota_epuise:
        alerte_quota()
    # qui a fabriqué quoi (tableau de bord : coût de chaque vidéo / Short vs ce qu'elle a rapporté)
    try:
        rid = (P.get("replay") or "").rstrip("/").split("/")[-1].split("=")[-1]
        json.dump({"chaine": CH, "date": dt.datetime.now(dt.timezone.utc).isoformat(), "replay_id": rid,
                   "runs": P.get("runs") or [], "run_script": P.get("run_script"),
                   "videos": [{"id": v["id"], "type": next((x["type"] for x in P["videos"] if x["fichier"] == f), "?"),
                               "titre": next((x["titre"] for x in P["videos"] if x["fichier"] == f), "")} for f, v in fait.items()]},
                  open("paquet/production.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    except Exception as e:
        print(f"::warning::production.json non écrit ({e})")
    resume(f"### 📅 Programmé sur YouTube ({'Gulf Think-Tank' if AR else 'Le Journal du NON'})", "",
           "| | Titre | Sortie | Lien |", "|---|---|---|---|", *lignes, "",
           "Vidéos en **privé programmé** : YouTube les publie seul au créneau. Tu peux tout changer dans YouTube Studio.",
           *([""] + [note_hebdo] if note_hebdo else []))


def poster():
    """Short 🐑 d'AVANT-LIVE (post Communauté en vidéo) : envoyé en privé programmé, publication DANS L'HEURE qui suit la fin
    du workflow qui l'a fabriqué (DANS_MIN, 60 par défaut), quelles que soient les autres vidéos programmées."""
    global TOK
    if CH == "ar":       # chaîne arabe : jamais de Short moutons (25/12/2026), seul le post Communauté est gardé
        print("Chaîne arabe : Short moutons non publié (règle du 25/12/2026).")
        return
    TOK = jeton()
    f = os.path.join("paquet", os.environ["FICHIER"])
    if not os.path.exists(f):
        sys.exit(f"::error::{os.environ['FICHIER']} introuvable dans la release")
    try:
        tags = json.loads(os.environ.get("TAGS") or "[]")
    except Exception:
        tags = []
    desc = os.environ.get("DESCRIPTION", "")
    try:   # lien du direct : la page /live de la chaîne mène toujours au direct en cours ou programmé
        c = api("GET", f"{API_D}/channels", params={"part": "snippet", "mine": "true"}).json()["items"][0]["snippet"]
        cu = c.get("customUrl") or ""
        if cu:
            lien = f"https://www.youtube.com/{cu if cu.startswith('@') else '@' + cu}/live"
            desc = f"{'▶ البث المباشر' if AR else '▶ Le direct'} : {lien}\n\n{desc}"
    except Exception:
        pass
    quand = dt.datetime.now(TZ) + dt.timedelta(minutes=max(15, int(os.environ.get("DANS_MIN") or 60)))
    # 23/12/2026 : un workflow fini tard le soir programmait le 🐑 à 01:19 (heure de Riyad) — personne ne regarde, le Short
    # est enterré avant le réveil du public. Nuit du public (23:30 → 07:00, heure de la chaîne : Riyad / Paris) → le Short
    # part au réveil (07:00 Riyad ; 07:30 Paris), toujours avant le direct du matin ou du soir.
    nuit = quand.hour * 60 + quand.minute
    if nuit >= 23 * 60 + 30 or nuit < 7 * 60:
        matin = quand.replace(hour=7, minute=0 if AR else 30, second=0, microsecond=0)
        if matin < quand:
            matin += dt.timedelta(days=1)
        print(f"🌙 {quand:%d/%m %H:%M} tombe en pleine nuit pour le public ({'Riyad' if AR else 'Paris'}) → décalé au réveil : {matin:%d/%m %H:%M}")
        quand = matin
    vid = envoyer(f, {"titre": os.environ.get("TITRE") or ("🐑" if AR else "🐑 Ce soir en direct"), "description": desc, "tags_yt": tags}, quand)
    resume(f"### 🐑 Short d'avant-live programmé : {JOURS[quand.weekday()]} {quand:%d/%m %H:%M} ({'Riyad' if AR else 'Paris'})",
           f"https://youtu.be/{vid}")
    print(f"Short programmé : https://youtu.be/{vid} — {quand:%d/%m %H:%M}")


if __name__ == "__main__":
    if sys.argv[1] == "remplacer":              # 🔁 même créneau, même fiche ; l'ancienne supprimée après l'envoi réussi
        TOK = jeton()
        old = os.environ["ANCIEN"].strip()
        it = (api("GET", f"{API_D}/videos", params={"part": "snippet,status", "id": old}).json().get("items") or [None])[0]
        if not it:
            sys.exit(f"::error::Vidéo {old} introuvable sur la chaîne {CH}.")
        sn, st = it["snippet"], it["status"]
        pa = st.get("publishAt")
        quand = dt.datetime.fromisoformat(pa.replace("Z", "+00:00")) if pa else dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=30)
        if quand < dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=20):
            quand = dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=20)
        new = envoyer(os.environ["FICHIER"], {"titre": sn["title"], "description": sn.get("description", ""),
                                              "tags_yt": sn.get("tags", [])}, quand)
        r = api("DELETE", f"{API_D}/videos", params={"id": old})
        resume("### 🔁 Vidéo remplacée", f"Nouvelle : https://youtu.be/{new} — même créneau ({quand.astimezone(TZ):%d/%m %H:%M} Paris)",
               f"Ancienne {old} : {'supprimée' if r.status_code == 204 else f'NON supprimée (HTTP {r.status_code}) — supprime-la dans YouTube Studio'}")
        print(f"Nouvelle : https://youtu.be/{new} ; ancienne {old} supprimée : {r.status_code == 204}")
        sys.exit(0)
    if sys.argv[1] == "regler":                 # directs programmés : python3 scripts/apres_live.py regler <id>
        TOK = jeton()
        if CH == "ar" and len(sys.argv) > 2:      # direct arabe : playlist du pays d'après son titre et sa description
            try:
                import seo
                sn = (api("GET", f"{API_D}/videos", params={"part": "snippet", "id": sys.argv[2]}).json().get("items") or [{}])[0].get("snippet") or {}
                _PL_PAYS["nom"] = seo.playlist_pays(sn.get("title", ""), sn.get("description", ""), CH)
            except Exception as e:  # noqa: BLE001
                print(f"  playlist du pays ignorée ({str(e)[:60]})")
        regler(sys.argv[2] if len(sys.argv) > 2 else "")
        sys.exit(0)
    {"attendre": attendre, "programmer": programmer, "poster": poster}[sys.argv[1]]()
