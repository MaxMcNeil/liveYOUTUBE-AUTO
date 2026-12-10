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
    chap = (re.search(r"\*\*Chapitres\*\*[^\n]*\n```\n([\s\S]*?)```", yt) or [None, ""])[1].strip()
    corps = re.sub(r"\*\*Titre conseillé\*\*.*\n", "", yt).split("**Chapitres**")[0]
    corps = "\n".join(l for l in corps.split("\n") if not re.match(r"^\*\*[^*]+\*\*\s*:", l))
    corps = re.sub(r"\n{3,}", "\n\n", corps).strip()
    desc = corps + ("\n\n" + chap if chap else "")
    return fiche_texte(f"Titre: {titre}\nLangue: {langue}\nTags: {tags}\nDescription :\n{desc}\n")


def source_montage():
    repo = f"{OWNER}/Montage-LV-final"
    rels = json.loads(gh("api", f"repos/{repo}/releases?per_page=30"))
    rels = [r for r in rels if any(re.match(r"^A-PUBLIER-.*\.mp4$", a["name"]) for a in r["assets"])]
    if not rels:
        raise RuntimeError("aucun résultat Montage LV final avec une vidéo à publier (A-PUBLIER-….mp4)")
    rel = max(rels, key=lambda r: r["published_at"])          # le DERNIER résultat : celui que le direct prendra aussi
    noms = [a["name"] for a in rel["assets"]]
    hs = sorted(n for n in noms if re.match(r"^A-PUBLIER-.*-HORIZONTAL\.mp4$", n))
    vertical = any(re.match(r"^A-PUBLIER-.*-VERTICAL\.mp4$", n) for n in noms)
    video = hs[-1] if hs else None
    mini = next((n for n in sorted(noms) if n.endswith("-MINIATURE.jpg")), None)   # « première » (pas -MINIATURE-DIRECT)
    sans = os.environ.get("SANS_VIDEO") == "1"                  # job « direct » : seulement la fiche (le direct télécharge sa verticale)
    pats = ([video] if video and not sans else []) + ([mini] if mini and video and not sans else []) + (["PLAN.md"] if "PLAN.md" in noms else [])
    if pats:
        gh("release", "download", rel["tag_name"], "--repo", repo, "--dir", str(P), "--clobber", *sum([["-p", x] for x in pats], []))
    f = fiche_plan((P / "PLAN.md").read_text(encoding="utf-8")) if (P / "PLAN.md").exists() else {"titre": "", "description": "", "tags": [], "langue": ""}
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
    return f, video, mini, vertical, f"Faceless live arabic — {video or 'version verticale seule'}"


def preparer():
    P.mkdir(exist_ok=True)
    src = os.environ.get("SOURCE", "")
    f, video, mini, vertical, origine = (source_faceless if "aceless" in src else source_montage)()
    if not f["titre"]:
        sys.exit(f"::error::Pas de titre dans la fiche ({origine}) : rien n'est envoyé (une vidéo sans titre ne sort jamais).")
    langue = f["langue"] or ("ar" if arabe(f["titre"]) else "fr")
    if langue not in ("fr", "ar"):
        sys.exit(f"::error::Vidéo en « {langue} » : aucune chaîne YouTube reliée pour cette langue (seulement fr et ar). Rien n'est envoyé.")
    f.update({"langue": langue, "video": video, "miniature": mini, "vertical": vertical, "origine": origine})
    json.dump(f, open(P / "fiche.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    with open(os.environ.get("GITHUB_ENV", "/dev/null"), "a") as e:
        e.write(f"CHAINE={langue}\nHORIZONTALE={'1' if video else ''}\nVERTICALE={'1' if vertical else ''}\n")
    print(f"✓ {origine}\n  titre : {f['titre']}\n  langue : {langue} · {len(f['tags'])} mot(s)-clé(s) · miniature : {mini or 'aucune'}"
          f"\n  horizontale (Première) : {'oui' if video else 'non'} · verticale (direct) : {'oui' if vertical else 'non'}")


def creneau_48h(score_jour, heure, pris, maintenant, tz, dates_exclues=()):
    """PREMIÈRE dans les 48 h, au PIC D'AUDIENCE : le meilleur jour du public (tableau de bord : minutes regardées en moyenne par jour de la
    semaine) parmi les créneaux possibles des 48 h, à l'heure de pointe de la chaîne. L'API YouTube ne donne pas l'audience
    heure par heure : l'heure de pointe se règle par chaîne (variables HEURE_VIDEO_FR / HEURE_VIDEO_AR, d'après YouTube Studio →
    Statistiques → Audience → « Quand vos spectateurs sont sur YouTube »). Jamais à moins de 90 min, jamais sur un créneau pris
    (décalé de 30 min), jamais au-delà de 48 h : s'il ne reste aucun créneau à l'heure de pointe, la plus proche possible."""
    hh, mm = (int(x) for x in heure.split(":"))
    debut, fin = maintenant + dt.timedelta(minutes=90), maintenant + dt.timedelta(hours=48)
    cands = []
    for k in range(0, 3):
        d = (maintenant + dt.timedelta(days=k)).date()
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
    if sc:
        best = max(cands, key=lambda t: (sc.get(t.weekday(), 0), -t.timestamp()))
        return best, f"meilleur jour du public dans les 48 h ({JOURS_FR[best.weekday()]}, {sc.get(best.weekday(), 0):.0f} min regardées ce jour-là en moyenne)"
    return cands[0], "pas encore de tableau de bord : premier créneau à l'heure de pointe"


JOURS_FR = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]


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
    # jamais deux fois : même titre déjà sur la chaîne (programmé ou publié) → rien
    r = A.api("GET", f"{A.API_D}/channels", params={"part": "contentDetails", "mine": "true"}).json()
    up = r["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    ids = [x["contentDetails"]["videoId"] for x in A.api("GET", f"{A.API_D}/playlistItems", params={"part": "contentDetails", "playlistId": up, "maxResults": 50}).json().get("items", [])]
    if ids:
        for v in A.api("GET", f"{A.API_D}/videos", params={"part": "snippet", "id": ",".join(ids)}).json().get("items", []):
            if v["snippet"]["title"].strip().lower() == f["titre"][:100].strip().lower():
                resume(f"### ⏭️ Déjà sur « {nom} » : https://youtu.be/{v['id']} — rien n'est renvoyé.")
                print(f"Déjà sur la chaîne : https://youtu.be/{v['id']} — rien n'est renvoyé.")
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
    else:
        try:
            score = json.load(open("tableau.json", encoding="utf-8")).get("jours") or {}
        except Exception:  # noqa: BLE001
            score = {}
        heure = os.environ.get("HEURE_VIDEO") or A.H_REP
        quand, pourquoi = creneau_48h(score, heure, A.deja_programmes(), dt.datetime.now(A.TZ), A.TZ)
        print(f"Créneau : {quand:%d/%m %H:%M} ({A.TZ.key}) — {pourquoi}")
    total, tags = 0, []
    for t in f["tags"]:
        if total + len(t) + 2 > 480:
            break
        tags.append(t)
        total += len(t) + 2
    vid = A.envoyer(str(P / f["video"]), {"titre": f["titre"], "description": f["description"], "tags_yt": tags}, quand)
    note = "pas de miniature dans le résultat"
    if f.get("miniature") and (P / f["miniature"]).exists():
        r = A.requests.post(f"{A.UP}/thumbnails/set", params={"videoId": vid},
                            headers={"Authorization": f"Bearer {A.TOK}", "Content-Type": "image/jpeg"},
                            data=(P / f["miniature"]).read_bytes(), timeout=120)
        note = "miniature ✓" if r.status_code == 200 else f"⚠ miniature refusée ({r.status_code} : {r.text[:120]})"
    p = quand.astimezone(A.PARIS)
    resume(f"### 🎬 Première programmée sur « {nom} »", "",
           f"- **{f['titre']}**", f"- sortie : **{A.JOURS[p.weekday()]} {p:%d/%m à %H:%M}** (heure de Paris) — https://youtu.be/{vid}",
           f"- {len(tags)} mot(s)-clé(s), catégorie {'People & Blogs' if A.AR else 'Actualités et politique'}, langue {f['langue']}, {note}",
           f"- source : {f['origine']}", "",
           "En **privé programmé** : YouTube la publie seul à l'heure dite. Si elle n'apparaît pas comme **Première** dans "
           "YouTube Studio, coche « Première » dans sa visibilité (l'API ne propose pas ce réglage). Le lieu se règle aussi dans Studio.")
    print(f"✓ {f['titre']} → {p:%d/%m %H:%M} Paris — https://youtu.be/{vid} ({note})")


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
    r = subprocess.run(["gh", "workflow", "run", "prerecorded-live-now.yml", "--repo", os.environ.get("GITHUB_REPOSITORY", f"{OWNER}/liveYOUTUBE-AUTO"),
                        "-f", f"source={source}", "-f", f"chaine={chaine}", "-f", "visibilite=public", "-f", "quand=maintenant"],
                       capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"::error::Lancement du direct refusé par GitHub : {(r.stderr or r.stdout).strip()[-300:]}")
    resume(f"### 🔴 Direct vertical lancé MAINTENANT sur « {chaine[5:]} »", "", f"- **{f['titre']}**", f"- source : {f['origine']}",
           "- miniature « direct », fiche, catégorie et langue posées par le direct (Prerecorded_Live_Now).")
    print(f"✓ Direct lancé : {f['titre']} → {chaine}")


if __name__ == "__main__":
    {"preparer": preparer, "envoyer": envoyer, "direct": direct}[sys.argv[1]]()
