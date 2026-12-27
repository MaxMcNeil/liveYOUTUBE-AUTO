#!/usr/bin/env python3
"""Tableau de bord YouTube — AUCUNE IA, aucun quota Gemini/Groq : seulement les API YouTube (Data + Analytics), gratuites.

Ce qu'il mesure, sur la période choisie (et la période précédente pour comparer) :
  - la chaîne : vues, heures regardées, durée moyenne, abonnés gagnés / perdus ;
  - chaque vidéo : vues, % moyen regardé, abonnés gagnés / perdus, taux de clic de la miniature (si l'API le donne) ;
  - la RÉTENTION des vidéos récentes : % encore là à 30 s, à mi-vidéo, et LA MINUTE où le plus de gens partent ;
  - d'où vient le public (recherche, suggestions, Shorts, notifications…).
Et il en tire des constats simples, chiffrés, sans IA (règles fixes).

Sorties : tableau.html (à ouvrir sur le téléphone), tableau.md (résumé du run GitHub), tableau.json (données brutes).
"""
import datetime as dt
import html
import json
import os
import re
import sys

import requests

API_A = "https://youtubeanalytics.googleapis.com/v2/reports"
API_D = "https://www.googleapis.com/youtube/v3"
JOURS = int(os.environ.get("JOURS", "28"))
CHAINE = os.environ.get("CHAINE_NOM", "ta chaîne")
N_RETENTION = int(os.environ.get("N_RETENTION", "10"))
# REPÈRE « valeur ajoutée » (10/12/2026 : historique, mécanisme, projection dans tous les textes à lire) : avant / après comparés
REPERE = os.environ.get("REPERE_VALEUR", "2026-12-10")


def jeton():
    r = requests.post("https://oauth2.googleapis.com/token", data={
        "client_id": os.environ["GOOGLE_CLIENT_ID"], "client_secret": os.environ["GOOGLE_CLIENT_SECRET"],
        "refresh_token": os.environ["GOOGLE_REFRESH_TOKEN"], "grant_type": "refresh_token"}, timeout=30)
    j = r.json()
    if "access_token" not in j:
        sys.exit(f"::error::Autorisation Google refusée ({j.get('error')}: {j.get('error_description')}). Refais l'autorisation "
                 "(README, section « Tableau de bord ») avec le lien qui contient yt-analytics.readonly.")
    scopes = j.get("scope", "")
    if "yt-analytics" not in scopes:
        sys.exit("::error::L'autorisation Google actuelle ne permet pas de lire les statistiques (il manque yt-analytics.readonly). "
                 "Refais l'autorisation une fois avec le NOUVEAU lien du README (section « Tableau de bord ») : le direct "
                 "continuera de marcher, le lien garde aussi l'accès YouTube.")
    global ARGENT
    ARGENT = "yt-analytics-monetary" in scopes      # chaîne monétisée + autorisation « revenus » : on lit aussi l'argent
    return j["access_token"]


TOK = None
ARGENT = False
PAYS = {"SA": "Arabie saoudite", "OM": "Oman", "AE": "Émirats", "KW": "Koweït", "QA": "Qatar", "BH": "Bahreïn", "EG": "Égypte",
        "FR": "France", "BE": "Belgique", "CH": "Suisse", "CA": "Canada", "MA": "Maroc", "DZ": "Algérie", "TN": "Tunisie",
        "US": "États-Unis", "GB": "Royaume-Uni", "DE": "Allemagne", "IT": "Italie", "JO": "Jordanie", "IQ": "Irak", "YE": "Yémen",
        "LB": "Liban", "SY": "Syrie", "LY": "Libye", "SD": "Soudan", "PS": "Palestine", "TR": "Turquie", "IN": "Inde", "PK": "Pakistan"}
GCC = {"SA", "OM", "AE", "KW", "QA", "BH"}
JOURS_FR = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]


def get(url, **params):
    r = requests.get(url, params=params, headers={"Authorization": f"Bearer {TOK}"}, timeout=60)
    if r.status_code == 403 and ("accessNotConfigured" in r.text or "has not been used in project" in r.text):
        sys.exit("::error::L'API « YouTube Analytics API » n'est pas activée dans ton projet Google Cloud. Console Google Cloud → "
                 "API et services → Bibliothèque → « YouTube Analytics API » → Activer, puis relance.")
    return r


CHAP = re.compile(r"^\s*(?:(\d{1,2}):)?(\d{1,2}):(\d{2})\s+[-–—:]?\s*(.+?)\s*$")


def chapitres(desc):
    """Chapitres de la description (« 0:00 Titre ») : [(secondes, titre)], seulement s'ils commencent à 0:00."""
    out = []
    for l in (desc or "").splitlines():
        m = CHAP.match(l)
        if m:
            out.append((int(m.group(1) or 0) * 3600 + int(m.group(2)) * 60 + int(m.group(3)), m.group(4)[:70]))
    return out if len(out) >= 2 and out[0][0] == 0 else []


SOUS_TITRES_OK = True


def paroles_a(vid, t, fen=25):
    """Ce que TU disais vers la seconde t (sous-titres automatiques de ta propre vidéo) — sinon None. Jamais bloquant."""
    global SOUS_TITRES_OK
    if not SOUS_TITRES_OK:
        return None
    try:
        r = get(f"{API_D}/captions", part="snippet", videoId=vid)
        if r.status_code != 200:
            SOUS_TITRES_OK = r.status_code not in (401, 403)       # autorisation sans accès aux sous-titres : on n'insiste pas
            return None
        pistes = r.json().get("items", [])
        if not pistes:
            return None
        pistes.sort(key=lambda c: (c["snippet"].get("trackKind") != "standard", c["snippet"].get("trackKind") != "asr"))
        d = get(f"{API_D}/captions/{pistes[0]['id']}", tfmt="srt")
        if d.status_code != 200:
            SOUS_TITRES_OK = d.status_code not in (401, 403)
            return None
        mots = []
        for bloc in d.text.replace("\r", "").split("\n\n"):
            ls = bloc.strip().split("\n")
            m = re.match(r"(\d+):(\d+):(\d+)[,.]\d+", ls[1] if len(ls) > 1 else "")
            if m:
                s0 = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
                if t - fen <= s0 <= t + fen:
                    mots.append(" ".join(ls[2:]))
        txt = re.sub(r"\s+", " ", " ".join(mots)).strip()
        return txt[:260] or None
    except Exception:  # noqa: BLE001
        return None


def rapport(debut, fin, metrics, **kw):
    r = get(API_A, ids="channel==MINE", startDate=debut, endDate=fin, metrics=metrics, **kw)
    if r.status_code != 200:
        return None, r.text[:300]
    j = r.json()
    cols = [c["name"] for c in j.get("columnHeaders", [])]
    return [dict(zip(cols, row)) for row in j.get("rows", []) or []], None


def iso_duree(s):
    import re
    m = re.match(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", s or "")
    if not m:
        return 0
    d, h, mi, se = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + se


def mmss(s):
    s = int(round(s))
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def pct(a, b):
    return None if not b else (a - b) / b * 100


def fleche(v):
    if v is None:
        return ""
    return f" ({'+' if v >= 0 else ''}{v:.0f} %)"


def main():
    global TOK
    TOK = jeton()
    aujourd = dt.date.today()
    fin = aujourd - dt.timedelta(days=1)          # les statistiques YouTube arrivent avec 1 à 3 jours de retard
    debut = fin - dt.timedelta(days=JOURS - 1)
    fin0 = debut - dt.timedelta(days=1)
    debut0 = fin0 - dt.timedelta(days=JOURS - 1)
    D = lambda d: d.isoformat()

    # ------------------------------------------------ vidéos de la chaîne (titres, durées, dates)
    ch = get(f"{API_D}/channels", part="contentDetails,snippet,statistics", mine="true").json()
    if not ch.get("items"):
        sys.exit("::error::Aucune chaîne trouvée pour cette autorisation Google.")
    ch = ch["items"][0]
    nom = ch["snippet"]["title"]
    abonnes = int(ch["statistics"].get("subscriberCount", 0))
    uploads = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    ids, tok = [], None
    while len(ids) < 200:
        p = {"part": "contentDetails", "playlistId": uploads, "maxResults": 50}
        if tok:
            p["pageToken"] = tok
        j = get(f"{API_D}/playlistItems", **p).json()
        ids += [x["contentDetails"]["videoId"] for x in j.get("items", [])]
        tok = j.get("nextPageToken")
        if not tok:
            break
    infos = {}
    for k in range(0, len(ids), 50):
        j = get(f"{API_D}/videos", part="snippet,contentDetails,liveStreamingDetails", id=",".join(ids[k:k + 50])).json()
        for v in j.get("items", []):
            infos[v["id"]] = {"titre": v["snippet"]["title"], "date": v["snippet"]["publishedAt"][:10],
                              "duree": iso_duree(v["contentDetails"].get("duration")),
                              "live": "liveStreamingDetails" in v, "description": v["snippet"].get("description", ""),
                              "publie": v["snippet"]["publishedAt"],
                              "debut_live": (v.get("liveStreamingDetails") or {}).get("actualStartTime", "")}

    # ------------------------------------------------ chaîne : période vs période précédente
    M = "views,estimatedMinutesWatched,averageViewDuration,subscribersGained,subscribersLost"
    tot, e1 = rapport(D(debut), D(fin), M)
    tot0, _ = rapport(D(debut0), D(fin0), M)
    t = (tot or [{}])[0] if tot else {}
    t0 = (tot0 or [{}])[0] if tot0 else {}
    if e1:
        print(f"::warning::totaux indisponibles : {e1}")

    # ------------------------------------------------ par vidéo
    MV = "views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,subscribersGained,subscribersLost"
    vids, e2 = rapport(D(debut), D(fin), MV, dimensions="video", sort="-views", maxResults=50)
    vids = vids or []
    if e2:
        print(f"::warning::statistiques par vidéo indisponibles : {e2}")
    # taux de clic de la miniature : l'API ne le donne pas à toutes les chaînes → essayé, sinon « voir Studio »
    ctr = {}
    for mt in ("videoThumbnailImpressions,videoThumbnailImpressionsClickRate",):
        rows, err = rapport(D(debut), D(fin), mt, dimensions="video", sort="-videoThumbnailImpressions", maxResults=50)
        if rows:
            ctr = {r["video"]: (r.get("videoThumbnailImpressions"), r.get("videoThumbnailImpressionsClickRate")) for r in rows}
    for v in vids:
        v.update(infos.get(v["video"], {"titre": v["video"], "date": "", "duree": 0, "live": False}))
        imp, cr = ctr.get(v["video"], (None, None))
        v["impressions"], v["ctr"] = imp, cr

    # ------------------------------------------------ rétention des vidéos récentes (les plus récentes publiées)
    recents = [i for i in ids if i in infos and infos[i]["duree"] >= 60][:N_RETENTION]
    ret = []
    for vid in recents:
        rows, err = rapport("2020-01-01", D(fin), "audienceWatchRatio,relativeRetentionPerformance",
                            dimensions="elapsedVideoTimeRatio", filters=f"video=={vid}")
        if not rows:
            continue
        dur = infos[vid]["duree"]
        pts = sorted((float(r["elapsedVideoTimeRatio"]), float(r["audienceWatchRatio"]), float(r.get("relativeRetentionPerformance") or 0)) for r in rows)
        def a(ratio):
            return min(pts, key=lambda p: abs(p[0] - ratio))[1]
        # « encore là à 30 s » n'a de sens que si 30 s tombe après le 1er point de la courbe (vidéos ≤ 50 min) ; pour un live
        # de plusieurs heures, la courbe n'a qu'un point toutes les ~1-3 min → on regarde « à 10 % » à la place
        r30 = a(30 / dur) if dur and 30 / dur >= 0.01 else None
        r10 = a(0.10)
        mid = a(0.5)
        # LA chute la plus forte (hors toute première seconde, où tout le monde « zappe ») : sur une fenêtre de ~3 % de la vidéo
        chute, t_chute = 0.0, None
        for k in range(len(pts) - 3):
            if pts[k][0] < 0.05 or pts[k][0] * dur < 20:   # le tout début (zapping du flux Shorts / accueil) n'est pas « une fuite »
                continue
            d = pts[k][1] - pts[k + 3][1]
            if d > chute:
                chute, t_chute = d, pts[k + 2][0] * dur
        rel = sum(p[2] for p in pts) / len(pts)
        # LE SUJET QUI FAIT PARTIR : perte de public chapitre par chapitre (vidéos avec chapitres dans la description)
        chs, pire = chapitres(infos[vid].get("description")), None
        pertes_ch = []
        for k, (c0, nomc) in enumerate(chs):
            c1 = chs[k + 1][0] if k + 1 < len(chs) else dur
            if dur and c1 > c0 and c0 < dur:
                perte = a(c0 / dur) - a(min(c1, dur) / dur)
                pertes_ch.append({"titre": nomc, "debut": c0, "fin": c1, "perte": round(perte, 3), "par_min": round(perte / max(1, (c1 - c0) / 60), 4)})
        if len(pertes_ch) >= 2:
            pire = max(pertes_ch[1:] or pertes_ch, key=lambda x: x["par_min"])    # hors 1er chapitre (zapping du début)
        # CE QUE TU DISAIS au moment de la plus grosse fuite (sous-titres automatiques ; utile surtout pour les directs, sans chapitres)
        dit = paroles_a(vid, t_chute) if t_chute and chute >= 0.06 else None
        ret.append({"video": vid, "titre": infos[vid]["titre"], "date": infos[vid]["date"], "duree": dur, "live": infos[vid]["live"],
                    "chapitres": pertes_ch, "pire_chapitre": pire, "dit_a_la_fuite": dit,
                    "a30s": r30, "a10": r10, "mi": mid, "chute": chute, "t_chute": t_chute, "relative": rel,
                    "courbe": [(round(p[0], 3), round(p[1], 3)) for p in pts]})

    # ------------------------------------------------ sources de trafic
    src, _ = rapport(D(debut), D(fin), "views,estimatedMinutesWatched", dimensions="insightTrafficSourceType", sort="-views")
    src = src or []
    NOMS = {"YT_SEARCH": "Recherche YouTube", "RELATED_VIDEO": "Suggestions (à côté d'autres vidéos)", "BROWSE": "Accueil / abonnements",
            "SHORTS": "Flux Shorts", "NOTIFICATION": "Notifications", "EXT_URL": "Liens externes", "PLAYLIST": "Playlists",
            "YT_CHANNEL": "Page de la chaîne", "SUBSCRIBER": "Abonnés (flux)", "NO_LINK_OTHER": "Direct / inconnu",
            "END_SCREEN": "Écrans de fin", "YT_OTHER_PAGE": "Autres pages YouTube", "HASHTAGS": "Hashtags", "LIVE_REDIRECT": "Redirection de direct"}

    # ------------------------------------------------ constats (règles fixes, chiffrées, sans IA)
    C = []
    gain = (t.get("subscribersGained") or 0) - (t.get("subscribersLost") or 0)
    gain0 = (t0.get("subscribersGained") or 0) - (t0.get("subscribersLost") or 0)
    C.append(f"Abonnés : {'+' if gain >= 0 else ''}{gain} net sur {JOURS} jours (période précédente : {'+' if gain0 >= 0 else ''}{gain0}).")
    pertes = [v for v in vids if (v.get("subscribersLost") or 0) > (v.get("subscribersGained") or 0) and (v.get("subscribersLost") or 0) >= 2]
    for v in pertes[:3]:
        C.append(f"⚠ « {v['titre'][:60]} » fait PERDRE des abonnés ({v['subscribersGained']} gagnés, {v['subscribersLost']} perdus) : ton, sujet ou promesse du titre à revoir.")
    for r in ret:
        if r["a30s"] is not None and r["a30s"] < 0.55:
            C.append(f"⚠ « {r['titre'][:60]} » : seulement {r['a30s'] * 100:.0f} % encore là à 30 s → l'ouverture ne tient pas la promesse de la miniature (le choc d'abord).")
        if r["t_chute"] and r["chute"] >= 0.08:
            C.append(f"✂ « {r['titre'][:60]} » : la plus grosse fuite est vers {mmss(r['t_chute'])} (−{r['chute'] * 100:.0f} points)"
                     + (f" — tu disais : « {r['dit_a_la_fuite']} »" if r.get("dit_a_la_fuite") else " → regarde ce passage."))
        if r.get("pire_chapitre") and r["pire_chapitre"]["perte"] >= 0.05:
            pc = r["pire_chapitre"]
            C.append(f"📉 « {r['titre'][:50]} » : le passage qui fait partir le plus, c'est « {pc['titre']} » ({mmss(pc['debut'])}–{mmss(pc['fin'])}, "
                     f"−{pc['perte'] * 100:.0f} points) → sujet, ouverture ou longueur à revoir.")
    if ctr:
        faibles = [v for v in vids if v.get("ctr") is not None and (v.get("impressions") or 0) >= 500 and v["ctr"] < 0.03]
        for v in faibles[:3]:
            C.append(f"🖼 « {v['titre'][:60]} » : taux de clic {v['ctr'] * 100:.1f} % pour {v['impressions']} affichages → miniature/titre à changer (Studio : « Tester et comparer »).")
    else:
        C.append("🖼 Le taux de clic des miniatures n'est pas fourni par l'API pour ta chaîne : regarde-le dans YouTube Studio → Statistiques → Audience/Couverture.")
    if src:
        top = src[0]
        C.append(f"📈 Ton public vient d'abord de : {NOMS.get(top['insightTrafficSourceType'], top['insightTrafficSourceType'])} ({top['views']} vues).")
    if not SOUS_TITRES_OK and any(r["t_chute"] and r["chute"] >= 0.06 for r in ret):
        C.append("🔤 Pour voir CE QUE TU DISAIS au moment où le public part, l'autorisation Google doit aussi lire tes sous-titres : "
                 "refais l'autorisation avec le lien du README en ajoutant le droit youtube.force-ssl (optionnel, le reste marche sans).")
    # AVANT / APRÈS « valeur ajoutée » : durée moyenne regardée et part regardée, vidéos publiées avant vs depuis le repère
    def moy(xs):
        xs = [x for x in xs if x is not None]
        return sum(xs) / len(xs) if xs else None
    for live, nomf in ((True, "directs"), (False, "vidéos")):
        av = [v for v in vids if v.get("live") == live and v.get("date") and v["date"] < REPERE and (v.get("views") or 0) >= 20]
        ap = [v for v in vids if v.get("live") == live and v.get("date") and v["date"] >= REPERE and (v.get("views") or 0) >= 20]
        if not (av or ap):
            continue
        if not ap:
            C.append(f"🧪 Valeur ajoutée (depuis le {REPERE[8:10]}/{REPERE[5:7]}) : pas encore de {nomf} publiés depuis — comparaison au prochain tableau de bord.")
            continue
        d_av, d_ap = moy([v.get("averageViewDuration") for v in av]), moy([v.get("averageViewDuration") for v in ap])
        p_av, p_ap = moy([v.get("averageViewPercentage") for v in av]), moy([v.get("averageViewPercentage") for v in ap])
        if d_av is None:
            C.append(f"🧪 Valeur ajoutée — {nomf} depuis le {REPERE[8:10]}/{REPERE[5:7]} : durée moyenne regardée {mmss(d_ap or 0)} ({len(ap)}) — pas de point de comparaison avant.")
            continue
        sens = "✅ en hausse" if (d_ap or 0) > d_av * 1.05 else ("❌ en baisse" if (d_ap or 0) < d_av * 0.95 else "≈ stable")
        C.insert(0, f"🧪 Valeur ajoutée — {nomf} : durée moyenne regardée {mmss(d_ap or 0)} depuis le {REPERE[8:10]}/{REPERE[5:7]} ({len(ap)}) "
                    f"contre {mmss(d_av)} avant ({len(av)}) {sens}"
                    + ("" if p_av is None or p_ap is None else f" · part regardée {p_ap:.0f} % contre {p_av:.0f} %") + ".")
    # OBJECTIFS (plan de rétention du 02/12/2026) : à suivre d'un lancement à l'autre
    if ret:
        m10 = sum(r["a10"] for r in ret) / len(ret)
        a30 = [r["a30s"] for r in ret if r["a30s"] is not None]
        m30 = sum(a30) / len(a30) if a30 else None
        C.insert(0, f"🎯 Objectifs : rétention à 10 % ≥ 30 % (actuel {m10 * 100:.0f} % {'✅' if m10 >= 0.30 else '❌'})"
                    + ("" if m30 is None else f" · encore là à 30 s ≥ 65 % (actuel {m30 * 100:.0f} % {'✅' if m30 >= 0.65 else '❌'})")
                    + " — moyenne des vidéos récentes.")
    if src and src[0]["insightTrafficSourceType"] == "SHORTS" and (t.get("averageViewDuration") or 0) < 60:
        C.append(f"📱 La plupart des vues viennent du flux Shorts (souvent des gens qui « swipent » en quelques secondes) : durée "
                 f"moyenne {mmss(t.get('averageViewDuration') or 0)}. Ce sont les premières secondes du direct et de chaque Short qui "
                 "décident : le choc tout de suite, à l'image ET au son.")
    lives = [r for r in ret if r["live"]]
    autres = [r for r in ret if not r["live"]]
    if lives and autres:
        ml = sum(r["mi"] for r in lives) / len(lives)
        ma = sum(r["mi"] for r in autres) / len(autres)
        C.append(f"🎙 Rétention à mi-parcours : lives {ml * 100:.0f} % contre vidéos {ma * 100:.0f} %.")

    # ------------------------------------------------ PAYS (où est ton public) et JOURS (quels jours il regarde)
    pays, _ = rapport(D(debut), D(fin), "views,estimatedMinutesWatched,averageViewDuration,subscribersGained",
                      dimensions="country", sort="-views", maxResults=15)
    pays = pays or []
    tot_v = sum(p_["views"] for p_ in pays) or 1
    jours_, _ = rapport(D(debut), D(fin), "views,estimatedMinutesWatched", dimensions="day", sort="day")
    par_jour = {}
    for r_ in jours_ or []:
        wd = dt.date.fromisoformat(r_["day"]).weekday()
        par_jour.setdefault(wd, []).append(r_["estimatedMinutesWatched"])
    moy_jour = {k: sum(v) / len(v) for k, v in par_jour.items() if v}
    # ------------------------------------------------ ARGENT (seulement si la chaîne est monétisée ET l'autorisation « revenus » donnée)
    argent = {}
    if ARGENT:
        tr, er = rapport(D(debut), D(fin), "estimatedRevenue,playbackBasedCpm,monetizedPlaybacks,views")
        tr0, _ = rapport(D(debut0), D(fin0), "estimatedRevenue")
        rp, _ = rapport(D(debut), D(fin), "estimatedRevenue,views", dimensions="country", sort="-estimatedRevenue", maxResults=10)
        rv, _ = rapport(D(debut), D(fin), "estimatedRevenue,views", dimensions="video", sort="-estimatedRevenue", maxResults=10)
        if tr:
            argent = {"total": tr[0], "precedent": (tr0 or [{}])[0], "pays": rp or [], "videos": rv or []}
            for v in argent["videos"]:
                v["titre"] = infos.get(v["video"], {}).get("titre", v["video"])
        elif er:
            print(f"::warning::revenus indisponibles : {er}")
    if pays:
        g = sum(p_["views"] for p_ in pays if p_["country"] in GCC)
        t3 = ", ".join(f"{PAYS.get(p_['country'], p_['country'])} {p_['views'] * 100 / tot_v:.0f} %" for p_ in pays[:3])
        C.append(f"🌍 Pays : {t3}" + (f" — Golfe (CCG) : {g * 100 / tot_v:.0f} % des vues." if g else "."))
    if len(moy_jour) == 7:
        best = sorted(moy_jour, key=moy_jour.get, reverse=True)
        C.append(f"📅 Jours où ton public regarde le plus : {JOURS_FR[best[0]]} et {JOURS_FR[best[1]]} ; le moins : {JOURS_FR[best[-1]]} "
                 "→ garde tes directs et vidéos les plus forts pour ces jours-là.")
    # ------------------------------------------------ HEURES DE PUBLICATION (27/12/2026) : à quelle heure publier, par type
    # Chaque vidéo de la période est rangée à l'heure où elle est sortie (début réel pour un direct), dans le fuseau du public
    # (Paris, ou Riyad si le Golfe fait plus de la moitié des vues). Score = ses vues ÷ la médiane des vues de son type (Shorts,
    # directs, vidéos) : ×2 = deux fois plus que d'habitude. Heures avec au moins 2 vidéos ; vidéos de moins de 2 jours ignorées.
    heures = {}
    try:
        from zoneinfo import ZoneInfo
        import statistics
        golfe = pays and sum(p_["views"] for p_ in pays if p_["country"] in GCC) > 0.5 * tot_v
        tz = ZoneInfo("Asia/Riyadh" if golfe else "Europe/Paris")
        zone = "heure du Golfe" if golfe else "heure de Paris"
        limite = dt.datetime.combine(fin - dt.timedelta(days=1), dt.time(), tzinfo=dt.timezone.utc)
        types = {"Shorts": lambda v: not v.get("live") and 0 < (v.get("duree") or 0) <= 180,
                 "directs": lambda v: v.get("live"),
                 "vidéos": lambda v: not v.get("live") and (v.get("duree") or 0) > 180}
        for nom_t, f in types.items():
            pts = []
            for v in vids:
                q = v.get("debut_live") or v.get("publie") or ""
                if not q or not f(v) or not v.get("views"):
                    continue
                t_ = dt.datetime.fromisoformat(q.replace("Z", "+00:00"))
                if t_ >= limite:
                    continue
                pts.append((t_.astimezone(tz).hour, v["views"]))
            if len(pts) < 4:
                continue
            med = statistics.median(x for _, x in pts) or 1
            par_h = {}
            for hh, x in pts:
                par_h.setdefault(hh, []).append(x / med)
            tab = {hh: (statistics.median(xs), len(xs)) for hh, xs in par_h.items() if len(xs) >= 2}
            heures[nom_t] = {"zone": zone, "par_heure": {str(k): {"score": round(v_[0], 2), "n": v_[1]} for k, v_ in sorted(tab.items())},
                             "toutes": {str(k): len(v_) for k, v_ in sorted(par_h.items())}}
            if len(tab) >= 2:
                tri = sorted(tab, key=lambda k: tab[k][0], reverse=True)
                bons = " et ".join(f"{k} h (×{tab[k][0]:.1f}, {tab[k][1]} {nom_t.lower()})" for k in tri[:2])
                faible = f" ; la plus faible {tri[-1]} h (×{tab[tri[-1]][0]:.1f})" if len(tri) >= 3 else ""
                C.append(f"🕐 {nom_t} : meilleures heures de sortie {bons}{faible} — {zone}, sur {len(pts)} {nom_t.lower()} de la période.")
            else:
                C.append(f"🕐 {nom_t} : pas encore assez de sorties à des heures différentes pour comparer ({len(pts)} sur la période) — "
                         "varie les heures pour que le tableau apprenne.")
    except Exception as e:  # noqa: BLE001
        print(f"::warning::heures de publication non analysées ({str(e)[:120]})")
    if argent:
        R = argent["total"].get("estimatedRevenue") or 0
        R0 = argent["precedent"].get("estimatedRevenue") or 0
        rpm = R / max(1, argent["total"].get("views") or 1) * 1000
        C.insert(0, f"💰 Revenus estimés : {R:.2f} $ sur {JOURS} jours{fleche(pct(R, R0))} · RPM {rpm:.2f} $ (pour 1 000 vues)"
                    f" · CPM {argent['total'].get('playbackBasedCpm') or 0:.2f} $.")
        for p_ in argent["pays"][:4]:
            if p_.get("views"):
                C.append(f"💵 {PAYS.get(p_['country'], p_['country'])} : {p_['estimatedRevenue']:.2f} $ "
                         f"(RPM {p_['estimatedRevenue'] / p_['views'] * 1000:.2f} $).")
    # ------------------------------------------------ COÛTS DE PRODUCTION vs REVENUS (artifacts cout-ia des workflows + production)
    couts = None
    try:
        import couts_production as CP
        chaine = "ar" if os.getenv("CHAINE", "fr").startswith("ar") else "fr"
        couts = CP.calculer(D(debut), D(fin), chaine, None, infos)
        if couts and couts["videos"] and ARGENT:
            ids_ = [v["id"] for v in couts["videos"]][:200]
            rows, _ = rapport(D(debut), D(fin), "estimatedRevenue,views", dimensions="video", filters="video==" + ",".join(ids_))
            rv_ = {r_["video"]: r_ for r_ in rows or []}
            for v in couts["videos"]:
                v["revenus"], v["vues"] = rv_.get(v["id"], {}).get("estimatedRevenue"), rv_.get(v["id"], {}).get("views")
        elif couts and couts["videos"]:
            rows, _ = rapport(D(debut), D(fin), "views", dimensions="video", filters="video==" + ",".join(v["id"] for v in couts["videos"][:200]))
            for r_ in rows or []:
                for v in couts["videos"]:
                    if v["id"] == r_["video"]:
                        v["vues"] = r_["views"]
    except Exception as e:
        print(f"::warning::coûts de production non calculés ({str(e)[:120]})")
    REV = (argent.get("total") or {}).get("estimatedRevenue") if argent else None
    data = {"chaine": nom, "abonnes": abonnes, "periode": [D(debut), D(fin)], "precedente": [D(debut0), D(fin0)],
            "totaux": t, "totaux_precedents": t0, "videos": vids, "retention": ret, "sources": src, "constats": C, "pays": pays, "jours": moy_jour, "heures": heures, "argent": argent, "couts": couts}
    json.dump(data, open("tableau.json", "w"), ensure_ascii=False, indent=1)

    # ------------------------------------------------ résumé du run (lisible dans l'appli GitHub)
    h = lambda m: (t.get(m) or 0)
    h0 = lambda m: (t0.get(m) or 0)
    L = [f"# 📊 {nom} — {JOURS} derniers jours ({D(debut)} → {D(fin)})", "",
         f"**{abonnes} abonnés** · vues {h('views')}{fleche(pct(h('views'), h0('views')))} · "
         f"heures regardées {h('estimatedMinutesWatched') / 60:.0f}{fleche(pct(h('estimatedMinutesWatched'), h0('estimatedMinutesWatched')))} · "
         f"durée moyenne {mmss(h('averageViewDuration'))}", "", "## Ce qu'il faut retenir", ""]
    L += [f"- {c}" for c in C]
    L += ["", "## Vidéos (par vues)", "", "| Vidéo | Vues | % regardé | Abonnés +/− | Clic miniature |", "|---|---|---|---|---|"]
    for v in vids[:15]:
        L.append(f"| {v['titre'][:55].replace('|', '/')}{' 🔴' if v.get('live') else ''} | {v['views']} | {v.get('averageViewPercentage', 0):.0f} % | "
                 f"+{v.get('subscribersGained', 0)} / −{v.get('subscribersLost', 0)} | "
                 f"{'' if v.get('ctr') is None else f'{v['ctr'] * 100:.1f} %'} |")
    if ret:
        L += ["", "## Rétention des vidéos récentes", "", "| Vidéo | Encore là à 30 s | À 10 % | À mi-vidéo | Grosse fuite |", "|---|---|---|---|---|"]
        for r in ret:
            L.append(f"| {r['titre'][:55].replace('|', '/')} | {'—' if r['a30s'] is None else f'{r['a30s'] * 100:.0f} %'} | {r['a10'] * 100:.0f} % | {r['mi'] * 100:.0f} % | "
                     f"{'' if not r['t_chute'] else f'{mmss(r['t_chute'])} (−{r['chute'] * 100:.0f} pts)'} |")
        ch_ = [r for r in ret if len(r.get("chapitres") or []) >= 2]
        if ch_:
            L += ["", "## Ce qui fait partir, passage par passage (chapitres)", ""]
            for r in ch_:
                L += [f"**{r['titre'][:70]}**", "", "| Passage | Début | Public perdu | Par minute |", "|---|---|---|---|"]
                L += [f"| {c['titre'].replace('|', '/')} | {mmss(c['debut'])} | {c['perte'] * 100:.0f} pts | {c['par_min'] * 100:.1f} |" for c in r["chapitres"]]
                L.append("")
        dits = [r for r in ret if r.get("dit_a_la_fuite")]
        if dits:
            L += ["", "## Ce que tu disais au moment où le public part", ""]
            L += [f"- **{r['titre'][:60]}** vers {mmss(r['t_chute'])} (−{r['chute'] * 100:.0f} pts) : « {r['dit_a_la_fuite']} »" for r in dits]
    if pays:
        L += ["", "## Pays", "", "| Pays | Vues | % | Heures | Abonnés + |", "|---|---|---|---|---|"]
        for p_ in pays[:10]:
            L.append(f"| {PAYS.get(p_['country'], p_['country'])} | {p_['views']} | {p_['views'] * 100 / tot_v:.0f} % | "
                     f"{p_['estimatedMinutesWatched'] / 60:.0f} | {p_.get('subscribersGained', 0)} |")
    if argent and argent["videos"]:
        L += ["", "## Vidéos qui rapportent le plus", "", "| Vidéo | Revenus | RPM |", "|---|---|---|"]
        for v in argent["videos"][:10]:
            L.append(f"| {v['titre'][:55].replace('|', '/')} | {v['estimatedRevenue']:.2f} $ | "
                     f"{(v['estimatedRevenue'] / v['views'] * 1000) if v.get('views') else 0:.2f} $ |")
    try:
        import couts_production as CP
        L += CP.markdown(couts, REV)
    except Exception:
        pass
    open("tableau.md", "w").write("\n".join(L) + "\n")

    # ------------------------------------------------ page HTML (téléphone), courbes en SVG, sans aucune bibliothèque
    def courbe(pts, w=320, hh=90):
        if not pts:
            return ""
        top = max(1.0, max(p[1] for p in pts))
        d = " ".join(f"{'M' if k == 0 else 'L'}{p[0] * w:.1f},{hh - p[1] / top * hh:.1f}" for k, p in enumerate(pts))
        return (f'<svg viewBox="0 0 {w} {hh}" class="c"><line x1="0" y1="{hh / 2}" x2="{w}" y2="{hh / 2}" class="g"/>'
                f'<path d="{d}" class="l"/></svg>')
    cartes = "".join(
        f'<div class="card"><b>{html.escape(r["titre"])}</b>{" 🔴 live" if r["live"] else ""}<br><small>{r["date"]} · {mmss(r["duree"])}</small>'
        f'{courbe(r["courbe"])}<small>{"" if r["a30s"] is None else f"à 30 s : {r["a30s"] * 100:.0f} % · "}à 10 % : {r["a10"] * 100:.0f} % · mi-vidéo : {r["mi"] * 100:.0f} %'
        f'{"" if not r["t_chute"] else f" · grosse fuite vers <b>{mmss(r["t_chute"])}</b>"}</small></div>' for r in ret)
    lignes = "".join(
        f'<tr><td>{html.escape(v["titre"][:70])}{" 🔴" if v.get("live") else ""}</td><td>{v["views"]}</td><td>{v.get("averageViewPercentage", 0):.0f} %</td>'
        f'<td>+{v.get("subscribersGained", 0)} / −{v.get("subscribersLost", 0)}</td><td>{"" if v.get("ctr") is None else f"{v["ctr"] * 100:.1f} %"}</td></tr>'
        for v in vids[:30])
    srcs = "".join(f'<tr><td>{NOMS.get(s["insightTrafficSourceType"], s["insightTrafficSourceType"])}</td><td>{s["views"]}</td></tr>' for s in src[:10])
    try:
        import couts_production as CP
        couts_html = CP.html_(couts, REV, html.escape)
    except Exception:
        couts_html = ""
    page = f"""<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Tableau de bord — {html.escape(nom)}</title><style>
:root{{--bg:#0f1420;--fg:#e8ecf3;--mut:#9aa4b5;--card:#182033;--acc:#ffcf4a;--line:#2a3550}}
body{{margin:0;background:var(--bg);color:var(--fg);font:15px/1.45 system-ui,sans-serif;padding:16px}}
h1{{font-size:20px;margin:0 0 4px}}h2{{font-size:16px;margin:22px 0 8px;color:var(--acc)}}small{{color:var(--mut)}}
.k{{display:flex;flex-wrap:wrap;gap:8px}}.k div{{background:var(--card);border-radius:10px;padding:10px 12px;min-width:120px}}
.k b{{display:block;font-size:20px}}ul{{padding-left:18px}}li{{margin:6px 0}}
table{{width:100%;border-collapse:collapse;font-size:13px}}td,th{{border-bottom:1px solid var(--line);padding:6px 4px;text-align:left;vertical-align:top}}
.card{{background:var(--card);border-radius:10px;padding:10px 12px;margin:8px 0}}.c{{width:100%;height:90px;display:block;margin:6px 0}}
.l{{fill:none;stroke:var(--acc);stroke-width:2}}.g{{stroke:var(--line);stroke-dasharray:4 4}}.tw{{overflow-x:auto}}
</style></head><body>
<h1>📊 {html.escape(nom)}</h1><small>{JOURS} derniers jours · {D(debut)} → {D(fin)} · comparé à {D(debut0)} → {D(fin0)}</small>
<div class="k" style="margin-top:12px">
<div><small>Abonnés</small><b>{abonnes}</b><small>net {'+' if gain >= 0 else ''}{gain}</small></div>
<div><small>Vues</small><b>{h('views')}</b><small>{fleche(pct(h('views'), h0('views'))).strip(' ()') or '—'}</small></div>
<div><small>Heures regardées</small><b>{h('estimatedMinutesWatched') / 60:.0f}</b><small>{fleche(pct(h('estimatedMinutesWatched'), h0('estimatedMinutesWatched'))).strip(' ()') or '—'}</small></div>
<div><small>Durée moyenne</small><b>{mmss(h('averageViewDuration'))}</b></div></div>
<h2>Ce qu'il faut retenir</h2><ul>{''.join(f'<li>{html.escape(c)}</li>' for c in C)}</ul>
<h2>Rétention des vidéos récentes</h2><small>Courbe = part du public encore là au fil de la vidéo (ligne pointillée = 50 %).</small>{cartes or '<p><small>Pas encore de données.</small></p>'}
<h2>Vidéos (par vues)</h2><div class="tw"><table><tr><th>Vidéo</th><th>Vues</th><th>% regardé</th><th>Abonnés</th><th>Clic</th></tr>{lignes}</table></div>
<h2>D'où vient ton public</h2><table>{srcs}</table>{''.join([]) if not pays else '<h2>Pays</h2><table>' + ''.join(f'<tr><td>{PAYS.get(p_["country"], p_["country"])}</td><td>{p_["views"]}</td><td>{p_["views"] * 100 / tot_v:.0f} %</td></tr>' for p_ in pays[:10]) + '</table>'}
{'' if not (argent and argent["videos"]) else '<h2>Vidéos qui rapportent le plus</h2><table>' + ''.join(f'<tr><td>{html.escape(v["titre"][:70])}</td><td>{v["estimatedRevenue"]:.2f} $</td></tr>' for v in argent["videos"][:10]) + '</table>'}
{couts_html}
<p><small>Fait sans IA, à partir des statistiques YouTube (1 à 3 jours de retard).</small></p></body></html>"""
    open("tableau.html", "w").write(page)
    print("\n".join(L))


if __name__ == "__main__":
    main()
