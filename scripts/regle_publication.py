"""RÈGLE ABSOLUE DE PUBLICATION (propriétaire, 29/12/2026) — un seul endroit, pour tout ce qui programme une vidéo.

  • 1 publication par jour : jamais de Short le même jour qu'un format long (reportage, Première, vidéo, podcast, live).
  • Formats longs : 1 tous les 3 jours. Shorts : 1 par jour au plus, seulement les jours sans format long.
  • Seule exception (variable RELAIS_SHORT=oui) : le Short tiré d'une vidéo longue, au moins 3 h APRÈS elle.
    Elle est coupée par défaut : le lien « Vidéo associée » ne peut se mettre qu'à la main dans YouTube Studio.
  • Heure : 30 min avant le pic d'audience (heures du tableau de bord quand elles sont fiables, sinon la table par défaut).

Le calendrier vient de la chaîne elle-même (vidéos publiées et programmées, directs annoncés). Tes lives du samedi et du
dimanche ne sont pas annoncés d'avance : ces jours sont réservés (variable JOURS_LIVE, « 5,6 » ; « aucun » pour rien réserver).
Pas de place dans le délai (l'actu vieillit) → la vidéo est envoyée en PRIVÉ SANS DATE : tu décides dans YouTube Studio."""
import datetime as dt
import json
import os
import re

ECART_LONG = 3                               # jours entre deux formats longs
AVANCE = dt.timedelta(minutes=30)            # avant le pic
HORIZON = {"long": 10, "short": 10}          # jours : au-delà, l'actualité est froide
# heures de PIC par jour (lundi → dimanche) ; la sortie a lieu 30 min avant
PIC = {("fr", "long"): ["20:30"] * 5 + ["10:30", "13:30"], ("fr", "short"): ["12:00"] * 5 + ["09:30", "09:30"],
       ("ar", "long"): ["20:30"] * 7, ("ar", "short"): ["13:00"] * 7}
VARIABLE = {("fr", "long"): "CRENEAUX_PREMIERE_FR", ("fr", "short"): "CRENEAUX_SHORTS_FR"}
_AJOUTS = {}                                 # envois de ce run (YouTube ne connaît pas encore leur durée)
_A_DEPLACER = []


def _date(t):
    return dt.datetime.fromisoformat(t.replace("Z", "+00:00"))


def _duree(iso):
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    return sum(int(x or 0) * k for x, k in zip(m.groups(), (86400, 3600, 60, 1))) if m else 0


def pics(genre, ar, chemin="tableau.json"):
    cle = ("ar" if ar else "fr", genre)
    table = list(PIC[cle])
    v = [x.strip() for x in (os.environ.get(VARIABLE.get(cle, "")) or "").split(",")]
    if len(v) == 7 and all(re.fullmatch(r"\d{1,2}:\d{2}", x) for x in v):
        return v, "heures réglées à la main"
    try:
        heures = json.load(open(chemin, encoding="utf-8")).get("heures") or {}
    except Exception:  # noqa: BLE001
        return table, "heures par défaut (tableau de bord absent)"
    for nom in (("Shorts",) if genre == "short" else ("vidéos", "directs")):
        ph = (heures.get(nom) or {}).get("par_heure") or {}
        ok = {int(h): x["score"] for h, x in ph.items() if x.get("n", 0) >= 3 and x.get("score", 0) >= 1.3 and 7 <= int(h) <= 22}
        if ok:
            h = max(ok, key=ok.get)
            return [f"{h:02d}:00"] * 7, f"pic appris sur tes {nom.lower()} : {h} h"
    return table, "heures par défaut (pas encore assez de mesures)"


def jours_live():
    v = (os.environ.get("JOURS_LIVE") or "5,6").strip().lower()
    return set() if v == "aucun" else {int(x) for x in v.split(",") if x.strip().isdigit()}


def evenements(A):
    """[{id, quand, genre, deplacable}] : publié depuis peu, programmé, et directs annoncés."""
    ev = []
    maintenant = dt.datetime.now(dt.timezone.utc)
    r = A.api("GET", f"{A.API_D}/channels", params={"part": "contentDetails", "mine": "true"}).json()
    up = r["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    ids = [x["contentDetails"]["videoId"] for x in A.api("GET", f"{A.API_D}/playlistItems", params={
        "part": "contentDetails", "playlistId": up, "maxResults": 50}).json().get("items", [])]
    videos = A.api("GET", f"{A.API_D}/videos", params={"part": "snippet,status,contentDetails,liveStreamingDetails",
                                                       "id": ",".join(ids)}).json().get("items", []) if ids else []
    for v in videos:
        st, direct = v.get("status") or {}, v.get("liveStreamingDetails")
        prevu = st.get("publishAt")
        if st.get("privacyStatus") == "private" and not prevu and not (direct or {}).get("scheduledStartTime"):
            continue                                           # brouillon : pas une publication
        if st.get("privacyStatus") == "unlisted":
            continue
        t = prevu or (direct or {}).get("actualStartTime") or (direct or {}).get("scheduledStartTime") or v["snippet"].get("publishedAt")
        if not t:
            continue
        duree = _duree((v.get("contentDetails") or {}).get("duration"))
        genre = _AJOUTS.get(v["id"]) or ("short" if not direct and 0 < duree <= 180 else "long")
        ev.append({"id": v["id"], "quand": _date(t), "genre": genre,
                   "deplacable": bool(prevu) and genre == "short" and _date(prevu) > maintenant + dt.timedelta(minutes=30),
                   "statut": st})
    connus = {e["id"] for e in ev}
    try:
        b = A.api("GET", f"{A.API_D}/liveBroadcasts", params={"part": "snippet", "broadcastStatus": "upcoming",
                                                               "broadcastType": "all", "maxResults": 25}).json().get("items", [])
        ev += [{"id": x["id"], "quand": _date(x["snippet"]["scheduledStartTime"]), "genre": "long", "deplacable": False}
               for x in b if x["id"] not in connus and x["snippet"].get("scheduledStartTime")]
    except Exception as e:  # noqa: BLE001
        print(f"::warning::directs annoncés non lus ({str(e)[:80]})")
    return ev


def creneau(ev, genre, ar, tz, maintenant, parent=None, ignorer=(), table=None):
    """→ (date ou None, explication, Shorts programmés à décaler pour laisser la journée au format long)."""
    table, pourquoi = (table, "") if table else pics(genre, ar)
    live = jours_live()
    ev = [e for e in ev if e["id"] not in ignorer]
    jour = lambda e: e["quand"].astimezone(tz).date()   # noqa: E731
    if genre == "short" and parent and (os.environ.get("RELAIS_SHORT") or "").strip().lower() == "oui":
        p = parent.astimezone(tz)
        t = max(p + dt.timedelta(hours=3), maintenant + dt.timedelta(minutes=20))
        if t.date() == p.date() and t.hour < 23 and not any(e["genre"] == "short" and jour(e) == p.date() for e in ev):
            return t, "relais de la vidéo longue (3 h après) — mets « Vidéo associée » dans YouTube Studio", []
    for k in range(HORIZON[genre] + 1):
        d = maintenant.astimezone(tz).date() + dt.timedelta(days=k)
        if d.weekday() in live:
            continue
        hh, mm = (int(x) for x in table[d.weekday()].split(":"))
        t = dt.datetime(d.year, d.month, d.day, hh, mm, tzinfo=tz) - AVANCE
        if t < maintenant + dt.timedelta(minutes=20):
            continue
        du_jour = [e for e in ev if jour(e) == d]
        if genre == "short":
            if du_jour:
                continue
            return t, f"jour libre, {pourquoi}".strip(", "), []
        if any(not e["deplacable"] for e in du_jour):
            continue
        if any(e["genre"] == "long" and abs((jour(e) - d).days) < ECART_LONG for e in ev):
            continue
        if any((d + dt.timedelta(days=n)).weekday() in live for n in range(1 - ECART_LONG, ECART_LONG)):
            continue                                           # trop près d'un jour de live
        return t, f"1 format long tous les {ECART_LONG} jours, {pourquoi}".strip(", "), du_jour
    return None, (f"aucune place dans les {HORIZON[genre]} jours sans enfreindre ta règle : envoyée en privé SANS DATE, "
                  "à toi de décider dans YouTube Studio"), []


def placer(A, genre, parent=None, ignorer=()):
    """Créneau conforme pour le prochain envoi (None = privé sans date). Si le calendrier est illisible : None aussi."""
    _A_DEPLACER.clear()
    try:
        ev = evenements(A)
    except Exception as e:  # noqa: BLE001 - dans le doute on ne programme rien
        print(f"::warning::calendrier de la chaîne illisible ({str(e)[:100]}) : envoi en privé sans date")
        return None, "calendrier illisible"
    t, pourquoi, deplacer = creneau(ev, genre, A.AR, A.TZ, dt.datetime.now(A.TZ), parent=parent, ignorer=ignorer)
    _A_DEPLACER.extend(deplacer)
    print(f"Règle de publication ({'Short' if genre == 'short' else 'format long'}) : "
          f"{t.strftime('%d/%m %H:%M') if t else 'pas de date'} — {pourquoi}")
    return t, pourquoi


def apres_envoi(A, vid, genre):
    """Après un envoi RÉUSSI : retient son genre, puis décale les Shorts qui occupaient la journée du format long."""
    _AJOUTS[vid] = genre
    while _A_DEPLACER:
        e = _A_DEPLACER.pop()
        try:
            t, _, _ = creneau(evenements(A), "short", A.AR, A.TZ, dt.datetime.now(A.TZ), ignorer=(e["id"],))
            st = {k: v for k, v in (e.get("statut") or {}).items()
                  if k in ("license", "embeddable", "publicStatsViewable", "selfDeclaredMadeForKids", "containsSyntheticMedia")}
            st["privacyStatus"] = "private"
            if t:
                st["publishAt"] = t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
            r = A.api("PUT", f"{A.API_D}/videos", params={"part": "status"}, json={"id": e["id"], "status": st})
            ou = f"décalé au {t:%d/%m %H:%M}" if t else "retiré de la programmation (gardé en privé)"
            if r.status_code == 200:
                A.resume(f"- ↪ Short https://youtu.be/{e['id']} {ou} : la journée est au format long")
            else:
                A.resume(f"- ⚠ Short https://youtu.be/{e['id']} NON décalé (HTTP {r.status_code}) : déplace-le dans YouTube Studio")
        except Exception as ex:  # noqa: BLE001
            print(f"::warning::Short {e['id']} non décalé ({str(ex)[:100]}) : déplace-le dans YouTube Studio")
