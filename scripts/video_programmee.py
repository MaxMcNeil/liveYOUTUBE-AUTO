#!/usr/bin/env python3
"""PUBLICATION AUTOMATIQUE — dès qu'une vidéo finale sort de Montage LV final ou de Faceless live arabic :
  • version VERTICALE → DIRECT IMMÉDIAT sur la chaîne de sa langue (miniature « direct », fiche, catégorie, langue posées
    par le direct lui-même) — jamais par-dessus un direct déjà en cours (attente), jamais deux fois la même vidéo ;
  • version HORIZONTALE → PREMIÈRE programmée au pic d'audience dans les 48 h (détails ci-dessous).

VIDÉO PROGRAMMÉE — la vidéo HORIZONTALE finale part toute seule sur YouTube, en PRIVÉ PROGRAMMÉ.

Lancée sans cron : par Montage LV final ou Faceless live arabic quand leur vidéo est publiée (ou à la main).
Elle prend le DERNIER résultat (aucun nom à retenir) et pose tout :
  titre, description (mots-clés et hashtags compris), mots-clés YouTube, catégorie (ar : People & Blogs, fr : Actualités et politique),
  langue de la vidéo et de l'audio, miniature « première » (16:9), publication programmée au meilleur créneau.
Chaîne : choisie d'après la LANGUE de la vidéo (fr → Le Journal du NON, ar → Gulf Think-Tank). Une langue sans chaîne
reliée (it, en…) n'est jamais envoyée sur une autre chaîne.
Traitée comme ta PREMIÈRE : miniature 16:9 de la première (sans le mot « première » dessus : seulement le texte choc),
sortie programmée. La case « Première » n'est pas dans la liste officielle des réglages de l'API : si YouTube ne la passe
pas en Première, le résumé du run le dit et tu la coches dans YouTube Studio. Le LIEU : YouTube Studio seulement.
Jamais deux fois la même vidéo : si une vidéo du même titre est déjà sur la chaîne (programmée ou publiée), rien n'est envoyé.

  preparer : télécharge vidéo + miniature + fiche dans paquet/, écrit paquet/fiche.json et la chaîne (CHAINE) pour la suite.
  envoyer  : envoie sur la chaîne choisie (autorisation Google de CETTE chaîne).
"""
import datetime as dt
import json
import os
import re
import subprocess
import sys
from pathlib import Path

OWNER = os.environ.get("OWNER", "MaxMcNeil")
SUM = os.environ.get("GITHUB_STEP_SUMMARY", "/dev/stdout")
P = Path("paquet")


def resume(*lignes):
    with open(SUM, "a", encoding="utf-8") as f:
        f.write("\n".join(lignes) + "\n")


def gh(*args):
    r = subprocess.run(["gh", *args], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError((r.stderr or r.stdout).strip()[-300:])
    return r.stdout


def arabe(t):
    lettres = re.findall(r"[^\W\d_]", t or "")
    return len(re.findall(r"[؀-ۿ]", t or "")) / max(1, len(lettres)) > 0.4


# 🎙️ épisodes de podcast (fiche du Montage « **Podcast** : oui ») : playlist podcast de la chaîne FR (retrouvée par son nom,
# émojis, ponctuation et casse ignorés). Changer de nom un jour : variable PLAYLIST_PODCAST_FR du dépôt.
PLAYLIST_PODCAST_FR = "DOSSIERS CHAUDS : L'ACTUALITÉ SANS FILTRE | France • Belgique • Suisse • Québec"


def fiche_texte(raw):
    """Fiche « Titre: / Langue: / Tags: / Description : » (Faceless, ou celle reconstruite depuis le plan du Montage)."""
    titre = (re.search(r"^Titre[ \t]*:[ \t]*(.*)$", raw, re.M | re.I) or [None, ""])[1].strip()
    tags = (re.search(r"^(?:Tags|Mots-clés(?: YouTube)?)[ \t]*:[ \t]*(.*)$", raw, re.M | re.I) or [None, ""])[1]
    langue = (re.search(r"^Langue[ \t]*:[ \t]*([a-z]{2})\b", raw, re.M | re.I) or [None, ""])[1].lower()
    i = re.search(r"^Description\s*:\s*", raw, re.M | re.I)
    desc = raw[i.end():] if i else ""
    desc = "\n".join(l for l in desc.split("\n") if not re.match(r"^(?:Tags|Mots-clés(?: YouTube)?|Langue)\s*:", l, re.I)).strip()
    tags = [t for t in dict.fromkeys(" ".join(x.replace("#", " ").split()) for x in re.split(r"[,،]", tags)) if len(t) >= 2]
    return {"titre": titre, "description": desc, "tags": tags, "langue": langue}


def fiche_plan(md):
    """Section « Pour YouTube » du PLAN.md de Montage LV final."""
    yt = (re.split(r"^## Pour YouTube\s*$", md, flags=re.M) + [""])[1]
    yt = re.split(r"^## ", yt, flags=re.M)[0]
    titre = (re.search(r"\*\*Titre conseillé\*\*[ \t]*:[ \t]*(.+)", yt) or [None, ""])[1].strip()
    tags = (re.search(r"\*\*Mots-clés YouTube\*\*[ \t]*:[ \t]*(.+)", yt) or [None, ""])[1].strip()
    langue = (re.search(r"\*\*Langue\*\*[ \t]*:[ \t]*(\w+)", yt) or [None, ""])[1].strip()
    podcast = bool(re.search(r"\*\*Podcast\*\*[ \t]*:[ \t]*oui", yt, re.I))
    chap = (re.search(r"\*\*Chapitres\*\*[^\n]*\n```\n([\s\S]*?)```", yt) or [None, ""])[1].strip()
    corps = re.sub(r"\*\*Titre conseillé\*\*.*\n", "", yt).split("**Chapitres**")[0]
    corps = "\n".join(l for l in corps.split("\n") if not re.match(r"^\*\*[^*]+\*\*\s*:", l))
    corps = re.sub(r"\n{3,}", "\n\n", corps).strip()
    desc = corps + ("\n\n" + chap if chap else "")
    f = fiche_texte(f"Titre: {titre}\nLangue: {langue}\nTags: {tags}\nDescription :\n{desc}\n")
    f["podcast"] = podcast
    # miniature faite avec le visage de la personne de la vidéo commentée : gardée telle quelle (30/12/2026)
    f["miniature_visage"] = bool(re.search(r"\*\*Miniature\*\*[ \t]*:.*visage de la vidéo commentée", yt))
    return f


def source_montage():
    repo = f"{OWNER}/Montage-LV-final"
    rels = json.loads(gh("api", f"repos/{repo}/releases?per_page=30"))
    rels = [r for r in rels if any(re.match(r"^A-PUBLIER-.*\.mp4$", a["name"]) for a in r["assets"])]
    if not rels:
        raise RuntimeError("aucun résultat Montage LV final avec une vidéo à publier (A-PUBLIER-….mp4)")
    tag = (os.environ.get("TAG") or "").strip()                # résultat précis envoyé par le Montage (chaîne)
    exact = [r for r in rels if tag and r["tag_name"] == tag]
    if tag and not exact:
        print(f"::warning::release « {tag} » introuvable ou sans vidéo à publier : dernier résultat pris à la place")
    rel = exact[0] if exact else max(rels, key=lambda r: r["published_at"])   # sinon le DERNIER résultat
    noms = [a["name"] for a in rel["assets"]]
    hs = sorted(n for n in noms if re.match(r"^A-PUBLIER-.*-HORIZONTAL\.mp4$", n))
    vertical = any(re.match(r"^A-PUBLIER-.*-VERTICAL\.mp4$", n) for n in noms)
    video = hs[-1] if hs else None
    court = next((n for n in sorted(noms, reverse=True) if re.match(r"^A-PUBLIER-.*-SHORT\.mp4$", n)), None)
    if court:                                   # ⚡ commentaire en SHORT : programmé comme un Short, jamais en direct
        video, vertical = court, False
    mini = next((n for n in sorted(noms) if n.endswith("-MINIATURE.jpg")), None)   # « première » (pas -MINIATURE-DIRECT)
    if court:
        mini = None                             # un Short n'a pas de miniature 16:9
    sans = os.environ.get("SANS_VIDEO") == "1"                  # job « direct » : seulement la fiche (le direct télécharge sa verticale)
    pats = ([video] if video and not sans else []) + ([mini] if mini and video and not sans else []) + (["PLAN.md"] if "PLAN.md" in noms else [])
    if pats:
        gh("release", "download", rel["tag_name"], "--repo", repo, "--dir", str(P), "--clobber", *sum([["-p", x] for x in pats], []))
    f = fiche_plan((P / "PLAN.md").read_text(encoding="utf-8")) if (P / "PLAN.md").exists() else {"titre": "", "description": "", "tags": [], "langue": ""}
    f["short"] = bool(court)
    f["fait_le"] = next((a.get("updated_at", "") for a in rel["assets"] if a["name"] == video), "")
    return f, video, mini, vertical, f"Montage LV final — release {rel['tag_name']} ({rel['published_at'][:16]} UTC)"


def source_faceless():
    repo = f"{OWNER}/Push-overlay"
    rel = json.loads(gh("api", f"repos/{repo}/releases/tags/out-explainer"))
    noms = [a["name"] for a in rel["assets"]]
    vids = sorted(n for n in noms if re.match(r"^explainer-horizontal-.*\.mp4$", n))
    vertical = any(re.match(r"^explainer-vertical-.*\.mp4$", n) for n in noms)
    if not vids and not vertical:
        raise RuntimeError("le dernier résultat Faceless n'a aucune vidéo")
    video = vids[-1] if vids else None
    minis = sorted(n for n in noms if re.match(r"^miniature-premiere.*\.jpg$", n))
    mini = minis[-1] if minis else None
    sans = os.environ.get("SANS_VIDEO") == "1"
    pats = ([video] if video and not sans else []) + ([mini] if mini and video and not sans else []) + (["youtube-metadata.txt"] if "youtube-metadata.txt" in noms else [])
    if pats:
        gh("release", "download", "out-explainer", "--repo", repo, "--dir", str(P), "--clobber", *sum([["-p", x] for x in pats], []))
    meta = P / "youtube-metadata.txt"
    f = fiche_texte(meta.read_text(encoding="utf-8")) if meta.exists() else {"titre": "", "description": "", "tags": [], "langue": ""}
    f["fait_le"] = date_fichier(repo, "out-explainer", video) if video else ""
    return f, video, mini, vertical, f"Faceless live arabic — {video or 'version verticale seule'}"


def source_build():
    """Push-overlay « Build Video » : la vidéo montée (release « renders ») + sa fiche « <vidéo>.fiche.txt ». Verticale ≤ 3 min =
    Short pour YouTube ; dans tous les cas elle est programmée comme une vidéo (jamais un direct)."""
    repo = os.environ.get("DEPOT") or f"{OWNER}/Push-overlay"
    tag = (os.environ.get("TAG") or "renders").strip()
    rel = json.loads(gh("api", f"repos/{repo}/releases/tags/{tag}"))
    noms = [a["name"] for a in rel["assets"]]
    video = (os.environ.get("FICHIER") or "").strip()
    if not video:                                           # lancement à la main : la dernière vidéo qui a une fiche
        avec = [n for n in noms if n.endswith(".mp4") and n[:-4] + ".fiche.txt" in noms]
        video = sorted(avec)[-1] if avec else ""
    fiche = video[:-4] + ".fiche.txt" if video else ""
    if not video or video not in noms or fiche not in noms:
        raise RuntimeError(f"Build Video : vidéo ou fiche absente de la release « {tag} » ({video or 'aucune vidéo avec fiche'})")
    sans = os.environ.get("SANS_VIDEO") == "1"
    pats = ([video] if not sans else []) + [fiche]
    gh("release", "download", tag, "--repo", repo, "--dir", str(P), "--clobber", *sum([["-p", x] for x in pats], []))
    f = fiche_texte((P / fiche).read_text(encoding="utf-8"))
    f["fait_le"] = date_fichier(repo, tag, video)
    return f, video, None, False, f"Build Video — {video}"


def preparer():
    P.mkdir(exist_ok=True)
    src = os.environ.get("SOURCE", "")
    f, video, mini, vertical, origine = (source_faceless if "aceless" in src else source_build if "build" in src.lower() else source_montage)()
    if not f["titre"]:
        sys.exit(f"::error::Pas de titre dans la fiche ({origine}) : rien n'est envoyé (une vidéo sans titre ne sort jamais).")
    langue = f["langue"] or ("ar" if arabe(f["titre"]) else "fr")
    if langue not in ("fr", "ar"):
        sys.exit(f"::error::Vidéo en « {langue} » : aucune chaîne YouTube reliée pour cette langue (seulement fr et ar). Rien n'est envoyé.")
    try:                       # Oman : « سلطنة عمان: » en tête — même titre pour la Première ET le direct vertical
        import seo
        f["titre"] = seo.titre_pays(f["titre"], f.get("description", ""), langue)
    except Exception as e:  # noqa: BLE001
        print(f"  titre par pays ignoré ({str(e)[:60]})")
    f.update({"langue": langue, "video": video, "miniature": mini, "vertical": vertical, "origine": origine})
    json.dump(f, open(P / "fiche.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    with open(os.environ.get("GITHUB_ENV", "/dev/null"), "a") as e:
        e.write(f"CHAINE={langue}\nHORIZONTALE={'1' if video else ''}\nVERTICALE={'1' if vertical else ''}\n")
    print(f"✓ {origine}\n  titre : {f['titre']}\n  langue : {langue} · {len(f['tags'])} mot(s)-clé(s) · miniature : {mini or 'aucune'}"
          f"\n  {'Short' if f.get('short') else 'horizontale (Première)'} : {'oui' if video else 'non'} · verticale (direct) : {'oui' if vertical else 'non'}")


def creneau_48h(score_jour, heure, pris, maintenant, tz, dates_exclues=(), poids=None):
    """PREMIÈRE dans les 48 h, au PIC D'AUDIENCE : le meilleur jour du public (tableau de bord : minutes regardées en moyenne par jour de la
    semaine) parmi les créneaux possibles des 48 h, à l'heure de pointe de la chaîne. L'API YouTube ne donne pas l'audience
    heure par heure : l'heure de pointe se règle par chaîne (variables HEURE_VIDEO_FR / HEURE_VIDEO_AR, d'après YouTube Studio →
    Statistiques → Audience → « Quand vos spectateurs sont sur YouTube »). Jamais à moins de 90 min, jamais sur un créneau pris
    (décalé de 30 min), jamais au-delà de 48 h : s'il ne reste aucun créneau à l'heure de pointe, la plus proche possible."""
    # heure : « HH:MM » (la même chaque jour) ou {jour de la semaine 0=lundi: « HH:MM »} (créneau top de CHAQUE jour)
    debut, fin = maintenant + dt.timedelta(minutes=90), maintenant + dt.timedelta(hours=48)
    cands = []
    for k in range(0, 3):
        d = (maintenant + dt.timedelta(days=k)).date()
        h_ = heure.get(d.weekday()) if isinstance(heure, dict) else heure
        if not h_:
            continue
        hh, mm = (int(x) for x in h_.split(":"))
        t = dt.datetime(d.year, d.month, d.day, hh, mm, tzinfo=tz)
        while t in pris:
            t += dt.timedelta(minutes=30)
        if debut <= t <= fin and t.date() not in dates_exclues:
            cands.append(t)
    if not cands:                                     # rattrapage : le plus tôt possible, arrondi au quart d'heure
        t = debut + dt.timedelta(minutes=(15 - debut.minute % 15) % 15)
        t = t.replace(second=0, microsecond=0)
        while t in pris:
            t += dt.timedelta(minutes=30)
        return t, "aucun créneau à l'heure de pointe dans les 48 h : au plus tôt"
    sc = {int(k): float(v) for k, v in (score_jour or {}).items()}
    if poids and len(sc) == 7:
        # (28/12/2026) les 7 jours mesurés par le tableau de bord : TES chiffres décident (minutes regardées ce jour-là),
        # les jours préférés supposés ne servent plus qu'à départager
        best = max(cands, key=lambda t: (round(sc.get(t.weekday(), 0)), poids.get(t.weekday(), 1), -t.timestamp()))
        return best, (f"meilleur jour mesuré des 48 h : {JOURS_FR[best.weekday()]} {best.strftime('%H:%M')} "
                      f"({sc.get(best.weekday(), 0):.0f} min regardées ce jour-là en moyenne)")
    if poids:
        # jours préférés du public (40 ans +, TV le soir) d'abord, puis tes minutes regardées ce jour-là, puis le plus tôt
        best = max(cands, key=lambda t: (poids.get(t.weekday(), 1), sc.get(t.weekday(), 0), -t.timestamp()))
        return best, (f"meilleur créneau des 48 h : {JOURS_FR[best.weekday()]} {best.strftime('%H:%M')}"
                      + (f" ({sc.get(best.weekday(), 0):.0f} min regardées ce jour-là en moyenne)" if sc.get(best.weekday()) else ""))
    if sc:
        best = max(cands, key=lambda t: (sc.get(t.weekday(), 0), -t.timestamp()))
        return best, f"meilleur jour du public dans les 48 h ({JOURS_FR[best.weekday()]}, {sc.get(best.weekday(), 0):.0f} min regardées ce jour-là en moyenne)"
    return cands[0], "pas encore de tableau de bord : premier créneau à l'heure de pointe"


JOURS_FR = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]

# PREMIÈRES Le Journal du NON (heure de Paris), public 40 ans + : en semaine 20:30 (après le dîner et le JT, devant la TV ;
# dans tes barres foncées 18-21 h de YouTube Studio), samedi 10:30 (jamais le samedi soir), dimanche 13:30 (30 min avant
# ton pic du dimanche 14-16 h). Jours préférés : mercredi, jeudi, dimanche ; lundi à éviter.
# Réglable sans toucher au code : variable CRENEAUX_PREMIERE_FR = 7 heures de lundi à dimanche, ex. « 20:30,20:30,… ».
PREMIERE_FR = ["20:30", "20:30", "20:30", "20:30", "20:30", "10:30", "13:30"]
POIDS_PREMIERE_FR = {0: 0, 1: 2, 2: 3, 3: 3, 4: 2, 5: 1, 6: 3}


def heures_apprises(table, chemin="tableau.json"):
    """(28/12/2026) Créneaux des Premières APPRIS sur ta chaîne : le tableau de bord range chaque vidéo / direct à son heure de
    sortie et mesure ses vues par rapport à la moyenne. Une heure n'est retenue que si elle est FIABLE (au moins 3 sorties,
    au moins 1,3× la moyenne) : vidéos longues d'abord, sinon directs (même public, même habitudes). Semaine → meilleure heure
    du soir (17-22 h) ; samedi / dimanche → meilleure heure du matin ou du midi (9-14 h) s'il y en a une, sinon le soir —
    jamais le soir du week-end si c'est l'heure de tes directs (la Première volerait le public du live).
    Rien de fiable → la table d'origine, inchangée. Renvoie (table, explication)."""
    try:
        H = json.load(open(chemin, encoding="utf-8")).get("heures") or {}
    except Exception:  # noqa: BLE001
        return table, ""
    for type_ in ("vidéos", "directs"):
        ph = (H.get(type_) or {}).get("par_heure") or {}
        ok = {int(h): v["score"] for h, v in ph.items() if v.get("n", 0) >= 3 and v.get("score", 0) >= 1.3}
        if ok:
            break
    else:
        return table, ""
    soir = max((h for h in ok if 17 <= h <= 22), key=ok.get, default=None)
    matin = max((h for h in ok if 9 <= h <= 14), key=ok.get, default=None)
    t = dict(table)
    for j in range(7):
        h = (matin if matin is not None else (None if type_ == "directs" else soir)) if j >= 5 else soir
        if h is not None:
            t[j] = f"{h:02d}:00"
    if t == table:
        return table, ""
    det = ", ".join(f"{h} h ×{ok[h]:.1f}" for h in sorted(ok, key=ok.get, reverse=True))
    return t, f"heures apprises sur tes {type_} ({det})"


def table_jours(var, defaut):
    """{0..6: « HH:MM »} depuis une variable « h,h,h,h,h,h,h » (lundi → dimanche), sinon la table par défaut."""
    v = [x.strip() for x in (os.environ.get(var) or "").split(",")]
    ok = len(v) == 7 and all(re.fullmatch(r"\d{1,2}:\d{2}", x) for x in v)
    return dict(enumerate(v if ok else defaut))


def _duree_s(iso):
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    return sum(int(x or 0) * k for x, k in zip(m.groups(), (86400, 3600, 60, 1))) if m else 0


def premieres_prevues(A):
    """Jours où une autre vidéo LONGUE (plus de 3 min : Première, reportage) est déjà programmée : jamais deux Premières le
    même jour (elles se voleraient le public). Les Shorts ne comptent pas."""
    jours = set()
    try:
        r = A.api("GET", f"{A.API_D}/channels", params={"part": "contentDetails", "mine": "true"}).json()
        up = r["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
        ids = [x["contentDetails"]["videoId"] for x in A.api("GET", f"{A.API_D}/playlistItems", params={"part": "contentDetails", "playlistId": up, "maxResults": 50}).json().get("items", [])]
        if ids:
            for v in A.api("GET", f"{A.API_D}/videos", params={"part": "status,contentDetails", "id": ",".join(ids)}).json().get("items", []):
                t = v["status"].get("publishAt")
                if t and _duree_s(v["contentDetails"].get("duration")) > 180:
                    q = dt.datetime.fromisoformat(t.replace("Z", "+00:00")).astimezone(A.TZ)
                    if q > dt.datetime.now(A.TZ):
                        jours.add(q.date())
    except Exception as e:  # noqa: BLE001
        print(f"::warning::Premières déjà prévues non lues ({e}) : seul le créneau exact est évité")
    return jours


def creneau_short(A, maintenant):
    """⚡ Premier créneau Short (créneau top du jour) d'un jour qui n'a pas déjà un Short programmé : 1 par jour."""
    jours = set()
    try:
        r = A.api("GET", f"{A.API_D}/channels", params={"part": "contentDetails", "mine": "true"}).json()
        up = r["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
        ids = [x["contentDetails"]["videoId"] for x in A.api("GET", f"{A.API_D}/playlistItems", params={"part": "contentDetails", "playlistId": up, "maxResults": 50}).json().get("items", [])]
        for v in (A.api("GET", f"{A.API_D}/videos", params={"part": "status,contentDetails", "id": ",".join(ids)}).json().get("items", []) if ids else []):
            t = v["status"].get("publishAt")
            if t and _duree_s(v["contentDetails"].get("duration")) <= 180:
                jours.add(dt.datetime.fromisoformat(t.replace("Z", "+00:00")).astimezone(A.TZ).date())
    except Exception as e:  # noqa: BLE001
        print(f"::warning::Shorts déjà prévus non lus ({e}) : seul le créneau exact est évité")
    cands = A.creneaux_shorts(30, A.deja_programmes(), maintenant, par_jour=1)
    return next((t for t in cands if t.date() not in jours), cands[0])


def lier_shorts(A, vid, video, langue):
    """Première tirée d'un REPORTAGE de live : ajoute « ▶ Vidéo complète : <lien> » en tête de la description des Shorts du même
    sujet (l'API YouTube ne permet pas de régler la « vidéo associée » d'un Short ; le lien en description, si). Les Shorts
    viennent de la release Push-overlay du live : reportages.json (Shorts de chaque reportage), publication.json (fichiers),
    programme.json (identifiants YouTube). Aucune règle de nom à retenir."""
    m = re.search(r"reportage-([A-Za-z0-9]+)-(.*?)(?:_beaute|_yeux|-HORIZONTAL|\.mp4)", video or "")
    if not m:
        return ""
    rid, slug = m.group(1), m.group(2)[:20]
    repo = f"{OWNER}/Push-overlay"
    rels = json.loads(gh("api", f"repos/{repo}/releases?per_page=30"))
    rels = [r for r in rels if r["tag_name"].startswith("out-chaine-")
            and {"reportages.json", "programme.json", "publication.json"} <= {a["name"] for a in r["assets"]}]
    for rel in sorted(rels, key=lambda r: r["published_at"], reverse=True)[:8]:
        d = P / "liens" / rel["tag_name"]
        d.mkdir(parents=True, exist_ok=True)
        gh("release", "download", rel["tag_name"], "--repo", repo, "--dir", str(d), "--clobber",
           "-p", "reportages.json", "-p", "programme.json", "-p", "publication.json")
        R = json.load(open(d / "reportages.json", encoding="utf-8"))
        rep = next((r for r in R.get("reportages", []) if r.get("id") == rid and slug[:12] in (r.get("fichier") or "")), None)
        if not rep:
            continue
        pub = json.load(open(d / "publication.json", encoding="utf-8"))
        prog = json.load(open(d / "programme.json", encoding="utf-8"))
        lien = f"https://youtu.be/{vid}"
        ligne = f"▶ {'الفيديو الكامل' if langue == 'ar' else 'Vidéo complète'} : {lien}"
        faits = []
        for titre in rep.get("shorts") or []:
            fich = next((v["fichier"] for v in pub.get("videos", []) if v.get("type") == "short" and v.get("titre") == titre), None)
            sid = (prog.get(fich) or {}).get("id") if fich else None
            if not sid:
                continue
            it = (A.api("GET", f"{A.API_D}/videos", params={"part": "snippet", "id": sid}).json().get("items") or [None])[0]
            if not it:
                continue
            sn = it["snippet"]
            if lien in (sn.get("description") or ""):
                faits.append(sid)
                continue
            corps = {"id": sid, "snippet": {k: sn[k] for k in ("title", "categoryId", "tags", "defaultLanguage", "defaultAudioLanguage") if sn.get(k)}}
            corps["snippet"]["description"] = (ligne + "\n\n" + (sn.get("description") or ""))[:5000]
            r = A.api("PUT", f"{A.API_D}/videos", params={"part": "snippet"}, json=corps)
            if r.status_code == 200:
                faits.append(sid)
            else:
                print(f"::warning::Short {sid} : lien non ajouté ({r.status_code} {r.text[:120]})")
        if not rep.get("shorts"):
            return "aucun Short lié à ce reportage"
        return f"🔗 lien de la Première ajouté en tête de la description de {len(faits)}/{len(rep['shorts'])} Short(s) du même sujet"
    return ""


# ♻ VERSION CORRIGÉE (29/12/2026, demande du propriétaire) : un résultat PLUS RÉCENT que la Première encore programmée prend
# sa place (même créneau) ; l'ancienne est déprogrammée (privée), jamais supprimée. Une vidéo déjà sortie n'est jamais touchée.
SUIVI_TAG, SUIVI_FICHIER = "suivi-premieres", "premieres.json"


def cle_source(video):
    """Nom de l'enregistrement d'origine, seulement s'il est daté (sinon « moi.mp4 » confondrait deux vidéos différentes)."""
    base = re.sub(r"-(HORIZONTAL|SHORT|VERTICAL)\.mp4$|\.mp4$", "", video or "")
    return base if re.search(r"20\d{6}", base) else ""


def quand_iso(t):
    return dt.datetime.fromisoformat((t or "1970-01-01T00:00:00Z").replace("Z", "+00:00"))


def date_fichier(repo, tag, nom):
    try:
        rel = json.loads(gh("api", f"repos/{repo}/releases/tags/{tag}"))
        return next((a["updated_at"] for a in rel["assets"] if a["name"] == nom), "")
    except Exception as e:  # noqa: BLE001 - sans date, on ne remplace jamais
        print(f"  date du résultat inconnue ({str(e)[:80]})")
        return ""


def lire_suivi():
    try:
        gh("release", "download", SUIVI_TAG, "--repo", os.environ.get("GITHUB_REPOSITORY", ""), "--dir", str(P), "--clobber", "-p", SUIVI_FICHIER)
        return json.loads((P / SUIVI_FICHIER).read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 - premier passage, ou release nettoyée : le titre suffit alors
        return {}


def noter_suivi(cle, vid):
    if not cle:
        return
    try:
        repo = os.environ.get("GITHUB_REPOSITORY", "")
        d = lire_suivi()
        d.pop(cle, None)
        d[cle] = vid
        P.mkdir(exist_ok=True)
        (P / SUIVI_FICHIER).write_text(json.dumps(dict(list(d.items())[-60:]), ensure_ascii=False), encoding="utf-8")
        try:
            gh("release", "view", SUIVI_TAG, "--repo", repo)
        except Exception:  # noqa: BLE001
            gh("release", "create", SUIVI_TAG, "--repo", repo, "--prerelease", "--title", "Suivi des Premières (automatique)",
               "--notes", "Retient quelle Première vient de quel enregistrement, pour remplacer une version corrigée.")
        gh("release", "upload", SUIVI_TAG, str(P / SUIVI_FICHIER), "--repo", repo, "--clobber")
    except Exception as e:  # noqa: BLE001 - jamais bloquant : la Première est déjà programmée
        print(f"::warning::suivi non enregistré ({str(e)[:100]})")


def deja_la(videos, titre, id_suivi, fait_le, maintenant):
    """→ (id à ne pas doubler ou None, [anciennes versions encore programmées, à remplacer])."""
    anciennes = []
    for v in videos:
        if v["id"] != id_suivi and v["snippet"]["title"].strip().lower() != titre[:100].strip().lower():
            continue
        st = v.get("status") or {}
        prevu = st.get("publishAt")
        sortie = st.get("privacyStatus") != "private" or (prevu and quand_iso(prevu) <= maintenant + dt.timedelta(minutes=10))
        plus_recent = bool(fait_le) and quand_iso(fait_le) > quand_iso(v["snippet"].get("publishedAt"))
        if sortie or not plus_recent:
            return v["id"], []
        if prevu:
            anciennes.append(v)
    return None, anciennes


def deprogrammer(A, v):
    st = {k: x for k, x in (v.get("status") or {}).items()
          if k in ("license", "embeddable", "publicStatsViewable", "selfDeclaredMadeForKids", "containsSyntheticMedia")}
    st["privacyStatus"] = "private"                              # sans « publishAt » = plus de sortie programmée
    r = A.api("PUT", f"{A.API_D}/videos", params={"part": "status"}, json={"id": v["id"], "status": st})
    apres = (A.api("GET", f"{A.API_D}/videos", params={"part": "status", "id": v["id"]}).json().get("items") or [{}])[0]
    return r.status_code == 200 and not (apres.get("status") or {}).get("publishAt")


def envoyer():
    sys.path.insert(0, str(Path(__file__).parent))
    import apres_live as A                                  # mêmes réglages et même envoi que les Shorts / reportages

    f = json.load(open(P / "fiche.json", encoding="utf-8"))
    if not f.get("video"):
        print("Pas de version horizontale : pas de Première (le direct, lui, part de la verticale).")
        return
    A.TOK = A.jeton()
    # la bonne chaîne ? (autorisation Google de la chaîne de cette langue)
    me = A.api("GET", f"{A.API_D}/channels", params={"part": "snippet", "mine": "true"}).json()
    nom = ((me.get("items") or [{}])[0].get("snippet") or {}).get("title", "?")
    print(f"Chaîne de l'autorisation : « {nom} »")
    # jamais deux fois ; une version CORRIGÉE remplace l'ancienne tant qu'elle n'est pas sortie
    r = A.api("GET", f"{A.API_D}/channels", params={"part": "contentDetails", "mine": "true"}).json()
    up = r["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    ids = [x["contentDetails"]["videoId"] for x in A.api("GET", f"{A.API_D}/playlistItems", params={"part": "contentDetails", "playlistId": up, "maxResults": 50}).json().get("items", [])]
    cle = cle_source(f["video"])
    connus = A.api("GET", f"{A.API_D}/videos", params={"part": "snippet,status", "id": ",".join(ids)}).json().get("items", []) if ids else []
    double, anciennes = deja_la(connus, f["titre"], lire_suivi().get(cle), f.get("fait_le"), dt.datetime.now(dt.timezone.utc))
    if double:
        resume(f"### ⏭️ Déjà sur « {nom} » : https://youtu.be/{double} — rien n'est renvoyé.")
        print(f"Déjà sur la chaîne : https://youtu.be/{double} — rien n'est renvoyé.")
        return
    # créneau : celui demandé, sinon le meilleur jour du public (tableau de bord) à l'heure des vidéos
    quand_txt = (os.environ.get("QUAND") or "").strip()
    if quand_txt:
        try:
            quand = dt.datetime.strptime(quand_txt, "%Y-%m-%d %H:%M").replace(tzinfo=A.PARIS)
        except ValueError:
            sys.exit(f"::error::Date « {quand_txt} » illisible : écris AAAA-MM-JJ HH:MM (heure de Paris), ex. 2026-12-14 18:30.")
        if quand < dt.datetime.now(A.PARIS) + dt.timedelta(minutes=20):
            sys.exit("::error::La date demandée est passée ou trop proche (au moins 20 min) : rien n'est envoyé.")
    elif anciennes and quand_iso(anciennes[0]["status"]["publishAt"]) > dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=20):
        quand = quand_iso(anciennes[0]["status"]["publishAt"]).astimezone(A.TZ)
        print(f"Version corrigée : elle reprend le créneau de l'ancienne ({quand:%d/%m %H:%M})")
    else:                                  # RÈGLE ABSOLUE de publication (29/12/2026) : un seul endroit décide
        quand, _ = A.regle_publication.placer(A, "short" if f.get("short") else "long",
                                             ignorer=tuple(v["id"] for v in anciennes))
    total, tags = 0, []
    for t in f["tags"]:
        if total + len(t) + 2 > 480:
            break
        tags.append(t)
        total += len(t) + 2
    if f.get("podcast"):        # 🎙️ épisode de podcast → sa playlist (chaîne FR), au lieu de la playlist des lives
        A.PLAYLIST_FR = os.environ.get("PLAYLIST_PODCAST_FR") or PLAYLIST_PODCAST_FR
        A._PL.clear()
        print(f"🎙️ Épisode de podcast → playlist « {A.PLAYLIST_FR} »")
    if quand_txt:
        print("::warning::date imposée à la main : ta règle de publication n'est pas appliquée à cet envoi")
    vid = A.envoyer(str(P / f["video"]), {"titre": f["titre"], "description": f["description"], "tags_yt": tags}, quand,
                    genre="short" if f.get("short") else "long")
    for v in anciennes:                      # seulement APRÈS l'envoi réussi : jamais de créneau laissé vide
        if deprogrammer(A, v):
            msg = f"♻ Ancienne version déprogrammée (gardée en privé, à supprimer quand tu veux) : https://youtu.be/{v['id']}"
        else:
            msg = f"::warning::ANCIENNE VERSION TOUJOURS PROGRAMMÉE, retire-la dans YouTube Studio : https://youtu.be/{v['id']}"
        print(msg)
        resume("- " + msg.replace("::warning::", "⚠ "))
    noter_suivi(cle, vid)
    note = "pas de miniature dans le résultat"
    if not f.get("short"):
        f["miniature"] = f.get("miniature") or "miniature-ia.jpg"
    if f.get("miniature"):
        try:   # 🎨 miniature CRÉÉE par l'IA image (et jugée) avant de partir — jamais bloquant
            if f.get("short"):
                raise ValueError("Short : YouTube affiche une image de la vidéo")
            if f.get("miniature_visage") and (P / f["miniature"]).exists():
                raise ValueError("👤 visage de la vidéo commentée gardé tel quel — aucune scène créée par l'IA à la place")
            import miniature_expert
            jury = miniature_expert.meilleure(P / f["miniature"], f["titre"], ar=f.get("langue") == "ar",
                                              contexte=f"{f.get('description', '')} {', '.join(f.get('tags') or [])}")
        except Exception as e:  # noqa: BLE001
            jury = str(e) if str(e).startswith("👤") else f"jury miniature indisponible ({str(e)[:80]})"
        print(f"   {jury}")
        resume(f"- {jury}")
    if f.get("miniature") and (P / f["miniature"]).exists():
        r = A.requests.post(f"{A.UP}/thumbnails/set", params={"videoId": vid},
                            headers={"Authorization": f"Bearer {A.TOK}", "Content-Type": "image/jpeg"},
                            data=(P / f["miniature"]).read_bytes(), timeout=120)
        note = "miniature ✓" if r.status_code == 200 else f"⚠ miniature refusée ({r.status_code} : {r.text[:120]})"
    try:
        liens = lier_shorts(A, vid, f["video"], f["langue"])
    except Exception as e:  # noqa: BLE001 - jamais bloquant : la Première est déjà programmée
        liens = f"⚠ lien vers les Shorts non ajouté ({str(e)[:150]})"
    if not quand:
        resume(f"### 📥 Envoyée en privé SANS DATE sur « {nom} »", "", f"- **{f['titre']}** — https://youtu.be/{vid}",
               "- ta règle de publication ne laisse pas de place à temps : choisis la date dans YouTube Studio")
        print(f"✓ {f['titre']} → privé sans date — https://youtu.be/{vid}")
        return
    p = quand.astimezone(A.PARIS)
    if f.get("short"):
        resume(f"### ⚡ Short programmé sur « {nom} »", "", f"- **{f['titre']}**",
               f"- sortie : **{A.JOURS[p.weekday()]} {p:%d/%m à %H:%M}** (heure de Paris) — https://youtu.be/{vid}", f"- source : {f['origine']}")
        print(f"✓ Short {f['titre']} → {p:%d/%m %H:%M} Paris — https://youtu.be/{vid}")
        return
    resume(f"### 🎬 Première programmée sur « {nom} »", "",
           *([f"- {liens}"] if liens else []),
           f"- **{f['titre']}**", f"- sortie : **{A.JOURS[p.weekday()]} {p:%d/%m à %H:%M}** (heure de Paris) — https://youtu.be/{vid}",
           f"- {len(tags)} mot(s)-clé(s), catégorie {'People & Blogs' if A.AR else 'Actualités et politique'}, langue {f['langue']}, {note}",
           f"- source : {f['origine']}", "",
           "En **privé programmé** : YouTube la publie seul à l'heure dite. Si elle n'apparaît pas comme **Première** dans "
           "YouTube Studio, coche « Première » dans sa visibilité (l'API ne propose pas ce réglage). Le lieu se règle aussi dans Studio.")
    print(f"✓ {f['titre']} → {p:%d/%m %H:%M} Paris — https://youtu.be/{vid} ({note})")



def creneau_direct(A, ar, maintenant=None, lives=None, jours=None, pris=None):
    """CRÉNEAU DU DIRECT VERTICAL, appris de la chaîne (pas d'heure fixe) :
    - HEURE : tes directs passés (tableau de bord : minutes regardées par direct) regroupés par heure de départ
      (heure de Paris pour la FR, du Golfe pour l'arabe), lissés avec les heures voisines ; une heure jamais essayée
      compte un peu moins qu'une heure qui a fait ses preuves.
    - JOUR : minutes regardées en moyenne ce jour-là de la semaine (tableau de bord).
    - FRAÎCHEUR : chaque heure d'attente coûte 1,2 % (l'actu vieillit) — on n'attend que si le gain vaut le coup.
    - Jamais le jour d'une Première déjà programmée ; tout de suite si l'heure actuelle vaut au moins 90 % du meilleur
      créneau des 48 h. Pas assez de directs dans le tableau (moins de 4) → créneaux par défaut (FR : créneau du jour,
      arabe : 9 h Golfe). DIRECT_IMMEDIAT=oui → toujours tout de suite."""
    from zoneinfo import ZoneInfo
    if os.environ.get("DIRECT_IMMEDIAT") == "oui":
        return "maintenant", "tout de suite (DIRECT_IMMEDIAT)"
    tz = ZoneInfo("Asia/Riyadh" if ar else "Europe/Paris")
    now = maintenant or dt.datetime.now(tz)
    d = {}
    if lives is None or jours is None:
        try:
            d = json.load(open("tableau.json", encoding="utf-8"))
        except Exception:  # noqa: BLE001
            d = {}
    jours = jours if jours is not None else {int(k): v for k, v in (d.get("jours") or {}).items()}
    if lives is None:      # [(heure de départ, minutes regardées)] des directs du tableau de bord
        lives = []
        vs = [v for v in d.get("videos", []) if v.get("live") and v.get("video")][:50]
        try:
            if vs:
                r = A.api("GET", f"{A.API_D}/videos", params={"part": "liveStreamingDetails", "id": ",".join(v["video"] for v in vs)}).json()
                dep = {x["id"]: (x.get("liveStreamingDetails") or {}).get("actualStartTime") for x in r.get("items", [])}
                for v in vs:
                    if dep.get(v["video"]):
                        lives.append((dt.datetime.fromisoformat(dep[v["video"]].replace("Z", "+00:00")).astimezone(tz),
                                      float(v.get("estimatedMinutesWatched") or 0)))
        except Exception as e:  # noqa: BLE001
            print(f"::warning::heures des directs passés non lues ({e})")
    pris = pris if pris is not None else {x if isinstance(x, dt.date) and not isinstance(x, dt.datetime) else x.date()
                                          for x in premieres_prevues(A)}
    if len(lives) < 4:     # pas assez d'historique : créneaux par défaut
        if ar:
            h = [9] * 7
        else:
            h = [int(x.split(":")[0]) for x in table_jours("CRENEAUX_DIRECT_FR", PREMIERE_FR).values()]
        score_h = lambda wd, hh: 1.0 if hh == h[wd] else (0.95 if abs(hh - h[wd]) <= 1 else 0.3)
        source = "créneau par défaut (pas encore assez de directs dans le tableau de bord)"
    else:
        import statistics
        moy = statistics.median(m for _, m in lives) or 1.0
        par_h = {}
        for t, m in lives:
            par_h.setdefault(t.hour, []).append(m / moy)
        def brut(hh):
            # lissage : l'heure elle-même (poids 1) + voisines (poids 0,5) ; a priori 0,8 (heure peu essayée)
            num, den = 0.8 * 1.5, 1.5
            for dh, w in ((0, 1.0), (-1, 0.5), (1, 0.5)):
                for x in par_h.get((hh + dh) % 24, []):
                    num += w * min(x, 4.0)
                    den += w
            return num / den
        table = {hh: brut(hh) for hh in range(24)}
        score_h = lambda wd, hh: table[hh]
        source = f"appris de tes {len(lives)} derniers directs"
    mj = (sum(jours.values()) / len(jours)) if jours else 0
    score_j = lambda wd: (0.8 + 0.2 * min(jours.get(wd, mj) / mj, 2.5)) if mj else 1.0   # le jour compte moins que l'heure (bruité par les vidéos virales)
    heures = range(7, 24)  # jamais en pleine nuit (heure de la chaîne)
    cands = []
    for k in range(3):
        jour = (now + dt.timedelta(days=k)).date()
        if jour in pris:
            continue
        for hh in heures:
            c = dt.datetime.combine(jour, dt.time(hh), tzinfo=tz)
            if c < now - dt.timedelta(minutes=59) or c > now + dt.timedelta(hours=48):
                continue
            attente = max(0.0, (c - now).total_seconds() / 3600)
            # FRAÎCHEUR : une actu attendue perd de sa valeur (-1,2 % par heure d'attente)
            cands.append((score_h(c.weekday(), hh) * score_j(c.weekday()) * max(0.4, 1 - 0.012 * attente), c))
    if not cands:
        return "maintenant", "tout de suite (aucun créneau libre dans les 48 h)"
    best, cbest = max(cands, key=lambda x: (x[0], -x[1].timestamp()))
    ici = (score_h(now.weekday(), now.hour) * score_j(now.weekday())) if 7 <= now.hour < 24 and now.date() not in pris else 0
    zone = "heure du Golfe" if ar else "heure de Paris"
    if ici >= 0.9 * best or cbest <= now + dt.timedelta(minutes=30):
        return "maintenant", f"tout de suite — c'est un bon créneau ({source})"
    q = cbest.strftime("%Y-%m-%d %H:%M") + (" riyadh" if ar else "")
    return q, f"programmé {JOURS_FR[cbest.weekday()]} {cbest:%d/%m à %H:%M} ({zone}) — meilleur créneau des 48 h, {source}"

def direct():
    """DIRECT IMMÉDIAT de la version verticale : attend qu'aucun direct ne tourne sur la chaîne (jusqu'à 5 h), refuse un doublon
    (même titre lancé dans les 24 h), puis lance Prerecorded_Live_Now « maintenant » sur la bonne chaîne et la bonne source."""
    import time
    sys.path.insert(0, str(Path(__file__).parent))
    import apres_live as A

    f = json.load(open(P / "fiche.json", encoding="utf-8"))
    if not f.get("vertical"):
        print("Pas de version verticale : pas de direct.")
        return
    A.TOK = A.jeton()
    norm = lambda x: " ".join(re.sub(r"[<>]", "", x or "")[:100].lower().split())   # comme le titre posé par le direct
    titre = norm(f["titre"])
    hier = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=24)
    for st in ("active", "upcoming", "completed"):
        r = A.api("GET", f"{A.API_D}/liveBroadcasts", params={"part": "snippet", "broadcastStatus": st, "broadcastType": "all", "maxResults": 25})
        for b in r.json().get("items", []) if r.status_code == 200 else []:
            sn = b["snippet"]
            t = sn.get("actualStartTime") or sn.get("scheduledStartTime") or sn.get("publishedAt") or ""
            quand = dt.datetime.fromisoformat(t.replace("Z", "+00:00")) if t else None
            if norm(sn.get("title", "")) == titre and (st != "completed" or (quand and quand >= hier)):
                resume(f"### ⏭️ Direct déjà lancé pour cette vidéo (« {sn['title']} », {st}) : pas de doublon.")
                print("Doublon : ce direct existe déjà — rien n'est relancé.")
                return
    limite = time.time() + float(os.environ.get("ATTENTE_DIRECT_MIN", "300")) * 60
    while True:
        r = A.api("GET", f"{A.API_D}/liveBroadcasts", params={"part": "snippet", "broadcastStatus": "active", "broadcastType": "all", "maxResults": 5})
        actifs = r.json().get("items", []) if r.status_code == 200 else []
        if not actifs:
            break
        if time.time() > limite:
            resume(f"### ⚠️ Un direct tournait encore sur la chaîne après {int(os.environ.get('ATTENTE_DIRECT_MIN', '300')) // 60} h d'attente : "
                   "direct vertical NON lancé (lance Prerecorded_Live_Now à la main).")
            sys.exit("::warning::Un direct tourne toujours sur la chaîne : direct vertical non lancé.")
        print(f"Un direct est en cours (« {actifs[0]['snippet'].get('title', '')[:60]} ») : nouvelle vérification dans 5 min.")
        time.sleep(300)
    src = os.environ.get("SOURCE", "")
    source = "dernier résultat Faceless live arabic (Push-overlay)" if "aceless" in src else "dernier résultat Montage LV final (version verticale)"
    chaine = "ar — Gulf think-tank" if f["langue"] == "ar" else "fr — Le Journal du NON"
    ar = f["langue"] == "ar"
    # RÈGLE ABSOLUE : un direct est un format long (ni le même jour qu'une autre sortie, ni à moins de 3 jours d'un long)
    R = A.regle_publication
    interdits = set()
    ev, auj = R.evenements(A), dt.datetime.now(A.TZ).date()
    for k in range(3):
        d = auj + dt.timedelta(days=k)
        if (any(e["quand"].astimezone(A.TZ).date() == d or (e["genre"] == "long" and abs((e["quand"].astimezone(A.TZ).date() - d).days) < R.ECART_LONG)
                for e in ev) or any((d + dt.timedelta(days=n)).weekday() in R.jours_live() for n in range(-2, 3))):
            interdits.add(d)
    if {auj + dt.timedelta(days=k) for k in range(3)} <= interdits:
        resume("### 🛑 Direct automatique non lancé", "Ta règle de publication ne laisse aucun jour libre dans les 48 h.")
        return
    quand, info = creneau_direct(A, ar, pris=interdits)
    r = subprocess.run(["gh", "workflow", "run", "prerecorded-live-now.yml", "--repo", os.environ.get("GITHUB_REPOSITORY", f"{OWNER}/liveYOUTUBE-AUTO"),
                        "-f", f"source={source}", "-f", f"chaine={chaine}", "-f", "visibilite=public", "-f", f"quand={quand}"],
                       capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"::error::Lancement du direct refusé par GitHub : {(r.stderr or r.stdout).strip()[-300:]}")
    resume(f"### 🔴 Direct vertical {info} sur « {chaine[5:]} »", "", f"- **{f['titre']}**", f"- source : {f['origine']}",
           "- miniature « direct », fiche, catégorie et langue posées par le direct (Prerecorded_Live_Now).")
    print(f"✓ Direct lancé : {f['titre']} → {chaine}")


if __name__ == "__main__":
    {"preparer": preparer, "envoyer": envoyer, "direct": direct}[sys.argv[1]]()
