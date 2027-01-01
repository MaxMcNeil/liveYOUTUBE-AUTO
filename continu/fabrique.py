#!/usr/bin/env python3
"""LE NON EN CONTINU — fabrique du contenu (data.json) pour continu/page.html.

1. Lit les flux RSS de la presse française (dernières 12 h), écarte l'outre-mer, le sport, le people, la météo…
2. Choisit les 3 sujets les plus choc (France métropolitaine) et les écrit au style de la chaîne :
   phrase choc, 3 faits, « pourquoi c'est grave », « ce qu'ils ne disent pas », chiffre qui fâche, question au public.
   IA : Gemini (GEMINI_API_KEY) puis Groq (GROQ_API_KEY) ; sans IA → version sobre tirée des dépêches.
3. GARDE-FOU : aucun chiffre qui n'est pas dans l'article source (phrase supprimée sinon) ; source toujours affichée.
4. Prochain direct programmé de la chaîne (YouTube API, si l'autorisation Google est là).

Usage : fabrique.py [--boucle MINUTES] [--fiche Prerecorded_lives/input_METADATA.txt]
"""
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

ICI = os.path.dirname(os.path.abspath(__file__))
SORTIE = os.path.join(ICI, "data.json")
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) LeJournalDuNON-continu/1.0"}

FLUX = [
    ("Le Monde", "https://www.lemonde.fr/politique/rss_full.xml"),
    ("Le Monde", "https://www.lemonde.fr/societe/rss_full.xml"),
    ("Le Monde", "https://www.lemonde.fr/economie/rss_full.xml"),
    ("Le Monde", "https://www.lemonde.fr/justice/rss_full.xml"),
    ("Le Monde", "https://www.lemonde.fr/police/rss_full.xml"),
    ("franceinfo", "https://www.francetvinfo.fr/politique.rss"),
    ("franceinfo", "https://www.franceinfo.fr/faits-divers.rss"),
    ("franceinfo", "https://www.francetvinfo.fr/economie.rss"),
    ("franceinfo", "https://www.francetvinfo.fr/societe.rss"),
    ("BFMTV", "https://www.bfmtv.com/rss/politique/"),
    ("BFMTV", "https://www.bfmtv.com/rss/economie/"),
    ("RMC Crime", "https://rmccrime.bfmtv.com/rss/affaires-criminelles/france/"),
    ("Le Parisien", "https://www.leparisien.fr/actualites-a-la-une/rss.xml"),
    ("Le Figaro", "https://www.lefigaro.fr/rss/figaro_actualites.xml"),
    ("Marianne", "https://www.marianne.net/rss.xml"),
    ("20 Minutes", "https://www.20minutes.fr/feeds/rss-une.xml"),
    ("Capital", "https://www.capital.fr/rss"),
    ("Challenges", "https://www.challenges.fr/rss.xml"),
    ("Public Sénat", "https://www.publicsenat.fr/rss.xml"),
]

HORS = re.compile(r"\b(guadeloupe|martinique|guyane|r[ée]union|mayotte|cal[ée]donie|polyn[ée]sie|saint-pierre|wallis|"
                  r"football|ligue 1|psg|om\b|rugby|tennis|tour de france|jo\b|m[ée]t[ée]o|horoscope|recette|people|"
                  r"star academy|t[ée]l[ée]r[ée]alit[ée]|koh-lanta|s[ée]rie|netflix|cin[ée]ma|concert|mode|shopping|"
                  r"bon plan|promo|black friday|soldes|jeu concours|quiz|mots crois[ée]s|loto|euromillions)\b", re.I)
CHOC = re.compile(r"(scandale|enqu[êe]te|mis en examen|condamn|fraude|milliard|dette|imp[ôo]t|taxe|hausse|flamb|gr[èe]ve|"
                  r"interdi|police|gendarm|justice|tribunal|proc[èe]s|corruption|d[ée]ficit|budget|retraite|ch[ôo]mage|"
                  r"factur|prix|pouvoir d.achat|s[ée]curit[ée]|violence|agress|mort|tu[ée]|drame|alerte|r[ée]v[ée]l|"
                  r"pol[ée]mique|col[èe]re|manifest|gouvernement|ministre|[ée]lys[ée]e|macron|assembl[ée]e|s[ée]nat|"
                  r"cour des comptes|conseil d.[ée]tat|lobby|conflit d.int[ée]r[êe]t|ill[ée]gal|abus)", re.I)


SANS_FILTRE = [{"category": c, "threshold": "BLOCK_NONE"} for c in ("HARM_CATEGORY_HARASSMENT", "HARM_CATEGORY_HATE_SPEECH", "HARM_CATEGORY_SEXUALLY_EXPLICIT", "HARM_CATEGORY_DANGEROUS_CONTENT")]


def get(url, timeout=12):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def propre(s):
    s = html.unescape(re.sub(r"<[^>]+>", " ", s or ""))
    return re.sub(r"\s+", " ", s).strip()


def lire_flux():
    items, maint = [], datetime.now(timezone.utc)
    for source, url in FLUX:
        try:
            root = ET.fromstring(get(url))
        except Exception as e:  # noqa: BLE001
            print(f"  flux ignoré ({source}) : {str(e)[:80]}")
            continue
        for it in root.iter("item"):
            t = propre(it.findtext("title"))
            d = propre(it.findtext("description"))
            lien = (it.findtext("link") or "").strip()
            try:
                quand = parsedate_to_datetime(it.findtext("pubDate") or "")
                if quand.tzinfo is None:
                    quand = quand.replace(tzinfo=timezone.utc)
            except Exception:  # noqa: BLE001
                quand = maint
            if not t or maint - quand > timedelta(hours=12) or HORS.search(t + " " + d):
                continue
            items.append({"titre": t, "resume": d[:600], "source": source, "lien": lien, "quand": quand})
    # doublons (même sujet repris par plusieurs médias) : on garde le plus récent
    vus, uniq = [], []
    for it in sorted(items, key=lambda x: x["quand"], reverse=True):
        mots = set(w for w in re.findall(r"\w{5,}", it["titre"].lower()))
        if any(len(mots & v) >= max(2, len(mots) // 2) for v in vus):
            continue
        vus.append(mots)
        uniq.append(it)
    for it in uniq:
        it["score"] = len(CHOC.findall(it["titre"])) * 2 + len(CHOC.findall(it["resume"])) \
            + (1 if (datetime.now(timezone.utc) - it["quand"]) < timedelta(hours=3) else 0)
    print(f"  {len(uniq)} dépêches retenues sur {len(items)}")
    return uniq


def meta_desc(url):
    try:
        h = get(url, 8).decode("utf-8", "ignore")
        m = re.search(r'<meta[^>]+(?:property|name)="(?:og:description|description)"[^>]+content="([^"]+)"', h, re.I)
        return propre(m.group(1)) if m else ""
    except Exception:  # noqa: BLE001
        return ""


# ------------------------------------------------------------------ IA (Gemini puis Groq)
def mode_payant():
    """Secret GEMINI_PAYANTE présent (et IA_MODE ≠ gratuit) : SEULE cette clé Gemini facturée est utilisée."""
    return bool(os.getenv("GEMINI_PAYANTE", "").strip()) and os.getenv("IA_MODE", "").strip().lower() != "gratuit"


def ia(prompt):
    if mode_payant():
        os.environ["GEMINI_PAYANT"] = "1"
        txt, src, refus = _gemini(prompt, os.environ["GEMINI_PAYANTE"].strip())
        if txt or not refus:
            return txt, (src + " (clé payante)") if src else src
        try:
            if os.environ.get("GITHUB_STEP_SUMMARY"):
                with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as _f:
                    _f.write("\n### ⚠️ Clé Gemini PAYANTE refusée par Google : ce lancement a tourné sur les API GRATUITES. Vérifie la facturation (console Google Cloud) ou le secret GEMINI_PAYANTE.\n")
        except OSError:
            pass
        print("::warning::Clé Gemini PAYANTE refusée par Google → retour aux API GRATUITES pour ce run. "
              "Vérifie la facturation ou le secret GEMINI_PAYANTE.")
        os.environ["GEMINI_PAYANT"] = "0"
    return _ia_gratuite(prompt)


def _gemini(prompt, k):
    """→ (texte, source, clé_refusée)"""
    refus = False
    for modele in ("gemini-3.7-flash", "gemini-3.6-flash", "gemini-3.5-flash", "gemini-3.8-flash"):
        try:
            corps = json.dumps({"contents": [{"parts": [{"text": prompt}]}], "safetySettings": SANS_FILTRE,
                                "generationConfig": {"temperature": 0.7, "responseMimeType": "application/json"}}).encode()
            req = urllib.request.Request(
                f"https://generativelanguage.googleapis.com/v1beta/models/{modele}:generateContent",
                data=corps, headers={"Content-Type": "application/json", "x-goog-api-key": k, **UA})
            with urllib.request.urlopen(req, timeout=240) as r:
                j = json.load(r)
            return j["candidates"][0]["content"]["parts"][0]["text"], f"Gemini {modele}", False
        except urllib.error.HTTPError as e:
            corps_err = e.read().decode("utf-8", "replace")[:300]
            refus = refus or e.code in (401, 403) or bool(re.search(r"API.?key|API_KEY_INVALID|billing", corps_err, re.I))
            print(f"  Gemini {modele} indisponible : HTTP {e.code} {corps_err[:100]}")
        except Exception as e:  # noqa: BLE001
            print(f"  Gemini {modele} indisponible : {str(e)[:100]}")
    return None, None, refus


def _ia_gratuite(prompt):
    k = os.getenv("GEMINI_API_KEY", "").strip()
    if k:
        for modele in ("gemini-3.7-flash", "gemini-3.6-flash", "gemini-3.5-flash", "gemini-3.8-flash"):
            try:
                corps = json.dumps({"contents": [{"parts": [{"text": prompt}]}], "safetySettings": SANS_FILTRE,
                                    "generationConfig": {"temperature": 0.7, "responseMimeType": "application/json"}}).encode()
                req = urllib.request.Request(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{modele}:generateContent?key={k}",
                    data=corps, headers={"Content-Type": "application/json", **UA})
                with urllib.request.urlopen(req, timeout=240) as r:
                    j = json.load(r)
                return j["candidates"][0]["content"]["parts"][0]["text"], f"Gemini {modele}"
            except Exception as e:  # noqa: BLE001
                print(f"  Gemini {modele} indisponible : {str(e)[:100]}")
    k = os.getenv("GROQ_API_KEY", "").strip()
    if k:
        for modele in ("openai/gpt-oss-120b", "llama-3.3-70b-versatile"):
            try:
                corps = json.dumps({"model": modele, "temperature": 0.7, "response_format": {"type": "json_object"},
                                    "messages": [{"role": "user", "content": prompt}]}).encode()
                req = urllib.request.Request("https://api.groq.com/openai/v1/chat/completions", data=corps,
                                             headers={"Content-Type": "application/json", "Authorization": f"Bearer {k}", **UA})
                with urllib.request.urlopen(req, timeout=120) as r:
                    j = json.load(r)
                return j["choices"][0]["message"]["content"], f"Groq {modele}"
            except Exception as e:  # noqa: BLE001
                print(f"  Groq {modele} indisponible : {str(e)[:100]}")
    return None, None


PROMPT = """Tu es le rédacteur en chef de « Le Journal du NON », chaîne YouTube française d'info indignée, sans langue de bois,
pour un public de France métropolitaine. Ton : choc, indignation, colère contre les décideurs, mais 100 % factuel.
Voici des dépêches des dernières heures (numérotées) :

{depeches}

Choisis les 3 sujets les plus forts pour retenir le public (scandales, argent public, pouvoir, justice, prix, libertés).
Jamais : outre-mer, sport, people, faits divers sans portée nationale, sujets légers, angles communautaires ou raciaux.
Pour CHACUN, écris en français :
- "idx" : numéro de la dépêche
- "titre" : 6 à 10 mots, le fait brut
- "choc" : UNE phrase choc qui ouvre le sujet (le fait le plus scandaleux, pas une explication), 20 mots max
- "faits" : 3 faits courts tirés UNIQUEMENT de la dépêche (chiffres, noms, décisions)
- "pourquoi" : pourquoi c'est grave pour les Français, 1 à 2 phrases
- "contexte_titre" : 5 à 8 mots
- "contexte" : 2 ou 3 paragraphes de 40 à 60 mots : comment on en est arrivé là, à qui ça profite, un précédent connu —
  connaissances générales SÛRES seulement (un précédent historique célèbre peut être daté par son année), AUCUN autre chiffre ni nom propre qui ne figure pas dans la dépêche ;
  mets entre **double astérisques** 2 à 4 mots clés à souligner
- "chiffre" : {{"valeur": chiffre EXACT tel qu'écrit dans la dépêche (ex "3,2" ou "450"), "unite": "milliards d'euros"…,
  "legende": une phrase qui explique le chiffre}} ou null s'il n'y a aucun chiffre dans la dépêche
- "question" : une question ouverte au public sur ce sujet (jamais « écrivez X si… », jamais « likez »)
Puis "fil" : 9 dépêches (autres que les 3) : {{"idx", "titre" (8 à 12 mots, percutant, fidèle), "ligne" (une phrase, fidèle)}}.
Parle des Français à la 3e personne ou au « vous », jamais « nous ».
FRANÇAIS DE LA RUE (règle de la chaîne, PRIORITAIRE) pour "choc", "faits", "pourquoi", "contexte", "question" et "ligne" :
comme on parle pour de vrai, jamais comme au journal télé. Sans « ne » (« c'est pas », « y a rien »), « ça » jamais « cela »,
« y a », « du coup », « bref », mots de tous les jours (le fric, le boulot, une magouille), phrases courtes, questions directes
sans inversion. Interdits : « selon », « par ailleurs », « en effet », « toutefois », « cependant », le passé simple.
Les faits, chiffres, noms et citations restent exacts.
Réponds en JSON : {{"alertes": [...], "fil": [...]}}"""


def chiffres(s):
    return set(re.sub(r"[\s  ]", "", x).replace(",", ".") for x in re.findall(r"\d[\d\s  ]*(?:[.,]\d+)?", s or ""))


def garde_fou(txt, source, annees=False):
    """Retire toute phrase qui contient un chiffre absent de la dépêche (l'IA n'invente rien à l'écran).
    annees=True (« ce qu'ils ne disent pas ») : une ANNÉE seule est tolérée (précédent historique connu)."""
    ok = chiffres(source)
    an = (lambda c: re.fullmatch(r"(18|19|20)\d\d", c) is not None) if annees else (lambda c: False)
    phrases = re.split(r"(?<=[.!?…])\s+", txt or "")
    gardees = [p for p in phrases if all(c in ok or len(c) <= 1 or an(c) for c in chiffres(p))]
    return " ".join(gardees).strip()


def heure(q):
    try:
        return q.astimezone(timezone(timedelta(hours=1))).strftime("%Hh%M")
    except Exception:  # noqa: BLE001
        return ""


def sans_ia(cands):
    alertes = []
    for it in cands[:3]:
        phr = [p for p in re.split(r"(?<=[.!?])\s+", it["resume"]) if len(p) > 25][:3]
        ch = None
        m = re.search(r"(\d[\d\s  ]*(?:[.,]\d+)?)\s*(milliards?|millions?|%|euros?|€)", it["resume"])
        if m:
            ch = {"valeur": m.group(1).strip(), "unite": m.group(2), "legende": it["titre"], "source": it["source"]}
        alertes.append({"titre": it["titre"], "choc": it["titre"], "faits": phr, "pourquoi": "", "contexte": [],
                        "chiffre": ch, "question": "Et vous, qu'en pensez-vous ? Le gouvernement doit-il rendre des comptes ?",
                        "source": it["source"]})
    fil = [{"titre": it["titre"], "ligne": "", "source": it["source"], "heure": heure(it["quand"])} for it in cands[3:12]]
    return alertes, fil


def rediger(cands):
    top = sorted(cands, key=lambda x: (-x["score"], -x["quand"].timestamp()))[:28]
    for it in top[:10]:                       # un peu plus de matière pour les meilleurs sujets
        if len(it["resume"]) < 200 and it["lien"]:
            md = meta_desc(it["lien"])
            if md and md not in it["resume"]:
                it["resume"] = (it["resume"] + " " + md)[:900]
    dep = "\n".join(f"[{i}] ({it['source']}, {heure(it['quand'])}) {it['titre']} — {it['resume']}" for i, it in enumerate(top))
    brut, qui = ia(PROMPT.format(depeches=dep))
    if not brut:
        print("  aucune IA disponible : version sobre (titres et résumés des dépêches)")
        return sans_ia(top)
    try:
        j = json.loads(re.search(r"\{.*\}", brut, re.S).group(0))
    except Exception as e:  # noqa: BLE001
        print(f"  réponse IA illisible ({e}) : version sobre")
        return sans_ia(top)
    print(f"  rédigé par {qui}")
    alertes = []
    for a in j.get("alertes", [])[:3]:
        try:
            it = top[int(a.get("idx"))]
        except Exception:  # noqa: BLE001
            continue
        src = it["titre"] + " " + it["resume"]
        faits = [garde_fou(f, src) for f in a.get("faits", [])]
        ch = a.get("chiffre") if isinstance(a.get("chiffre"), dict) else None
        if ch and (not ch.get("valeur") or not (chiffres(str(ch["valeur"])) <= chiffres(src))):
            print(f"  chiffre écarté (absent de la dépêche) : {ch.get('valeur')}")
            ch = None
        if ch:
            ch["source"] = it["source"]
            ch["legende"] = garde_fou(ch.get("legende", ""), src) or it["titre"]
        alertes.append({
            "titre": a.get("titre") or it["titre"], "choc": garde_fou(a.get("choc", ""), src) or it["titre"],
            "faits": [f for f in faits if f][:3], "pourquoi": garde_fou(a.get("pourquoi", ""), src),
            "contexte_titre": a.get("contexte_titre", ""),
            "contexte": [p for p in (garde_fou(x, src, annees=True) for x in a.get("contexte", [])) if len(p) > 30][:3],
            "chiffre": ch, "question": a.get("question", ""), "source": f"{it['source']} — {it['titre']}"})
    fil = []
    for f in j.get("fil", [])[:9]:
        try:
            it = top[int(f.get("idx"))]
        except Exception:  # noqa: BLE001
            continue
        src = it["titre"] + " " + it["resume"]
        fil.append({"titre": garde_fou(f.get("titre", ""), src) or it["titre"], "ligne": garde_fou(f.get("ligne", ""), src),
                    "source": it["source"], "heure": heure(it["quand"])})
    if not alertes:
        return sans_ia(top)
    return alertes, fil


# ------------------------------------------------------------------ prochain direct de la chaîne
def prochain():
    cid, sec, tok = (os.getenv(k, "") for k in ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "GOOGLE_REFRESH_TOKEN"))
    if not (cid and sec and tok):
        return None
    try:
        d = urllib.parse.urlencode({"client_id": cid, "client_secret": sec, "refresh_token": tok, "grant_type": "refresh_token"}).encode()
        at = json.load(urllib.request.urlopen(urllib.request.Request("https://oauth2.googleapis.com/token", data=d), timeout=20))["access_token"]
        h = {"Authorization": f"Bearer {at}"}
        r = json.load(urllib.request.urlopen(urllib.request.Request(
            "https://www.googleapis.com/youtube/v3/liveBroadcasts?part=snippet&broadcastStatus=upcoming&maxResults=5", headers=h), timeout=20))
        ups = sorted((x for x in r.get("items", []) if x["snippet"].get("scheduledStartTime")),
                     key=lambda x: x["snippet"]["scheduledStartTime"])
        if ups:
            return {"titre": ups[0]["snippet"]["title"], "debut": ups[0]["snippet"]["scheduledStartTime"]}
        c = json.load(urllib.request.urlopen(urllib.request.Request(
            "https://www.googleapis.com/youtube/v3/channels?part=contentDetails&mine=true", headers=h), timeout=20))
        up = c["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
        p = json.load(urllib.request.urlopen(urllib.request.Request(
            f"https://www.googleapis.com/youtube/v3/playlistItems?part=snippet&maxResults=1&playlistId={up}", headers=h), timeout=20))
        return {"titre": p["items"][0]["snippet"]["title"], "debut": ""}
    except Exception as e:  # noqa: BLE001
        print(f"  prochain direct non lu : {str(e)[:100]}")
        return None


def fiche(chemin, alertes, fil):
    """Titre / description / mots-clés du direct (create_broadcast_custom.js)."""
    a = alertes[0]
    titre = f"🔴 EN CONTINU : {a['titre']}"[:95]
    sujets = "\n".join(f"⚡ {x['titre']}" for x in alertes)
    tags = ["actualité France", "info en continu", "direct info", "Journal du NON", "politique France", "scandale",
            "argent public", "gouvernement", "dépêches"] + [x["titre"] for x in alertes[:3]]
    desc = (f"L'actualité qui fâche, en continu : les faits, les chiffres, et ce qu'on ne vous dit pas.\n\n{sujets}\n\n"
            "Toutes les informations sont tirées de la presse, source affichée à l'écran. Votre avis compte : réagissez dans le chat.\n\n"
            + ", ".join(tags) + "\n\n#ActualitéFrance #EnDirect #JournalDuNON #Info")
    with open(chemin, "w", encoding="utf-8") as f:
        f.write(f"Titre: {titre}\nDescription :\n{desc}\nTags: {', '.join(tags)}\nLangue: fr\n")
    print(f"  fiche du direct : {titre}")


# ------------------------------------------------------------------ CYBERATTAQUES (dls-monitor intégré)
# Organisations FRANÇAISES revendiquées par des gangs de rançongiciels (sites de fuite), via l'API publique
# ransomware.live (celle de ton projet dls-monitor). Cache 30 min (l'API limite les appels).
# Toujours présenté comme « revendication non confirmée par la victime » ; jamais un particulier ni l'outre-mer.
CACHE_CYBER = "/tmp/cyber-fr.json"
SECTEURS = {"manufacturing": "industrie", "healthcare": "santé", "health": "santé", "hospital": "santé",
            "education": "éducation", "government": "administration", "public sector": "secteur public",
            "construction": "BTP", "transportation": "transport", "logistics": "logistique",
            "financial": "finance", "finance": "finance", "insurance": "assurance", "retail": "commerce",
            "technology": "numérique", "information technology": "informatique", "legal": "juridique",
            "agriculture": "agriculture", "food": "agroalimentaire", "energy": "énergie", "telecom": "télécoms",
            "hospitality": "hôtellerie", "business services": "services aux entreprises", "consumer services": "services"}
PARTICULIER = re.compile(r"^(dr\.?|docteur|ma[iî]tre|me|mr\.?|mme|m\.)\s", re.I)


def _secteur(a):
    a = (a or "").strip().lower()
    if not a or a in ("not found", "unknown", "n/a"):
        return ""
    for k, v in SECTEURS.items():
        if k in a:
            return v
    return ""


def _date(v):
    try:
        return datetime.fromisoformat(str(v).strip().replace(" ", "T").replace("Z", "+00:00")[:26]).replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def cyber():
    try:
        c = json.load(open(CACHE_CYBER, encoding="utf-8"))
        if time.time() - c.get("t", 0) < 1800:
            return c.get("d")
    except (OSError, ValueError):
        c = {}
    brut = []
    for url in ("https://api.ransomware.live/v2/countryvictims/FR", "https://api.ransomware.live/v2/recentvictims"):
        try:
            j = json.loads(get(url, timeout=25))
            j = j if isinstance(j, list) else j.get("victims") or j.get("data") or []
            brut += [v for v in j if isinstance(v, dict) and str(v.get("country") or "").upper() == "FR"]
            if brut:
                break
        except Exception as e:  # noqa: BLE001
            print(f"  cyber : {url.split('/v2/')[1]} indisponible ({e})")
    if not brut:
        return c.get("d")          # rien de neuf : on garde la dernière liste connue (ou rien)
    maintenant, vus, vict = datetime.now(timezone.utc), set(), []
    for v in brut:
        nom = propre(v.get("victim") or v.get("post_title") or "")
        quand = _date(v.get("discovered") or v.get("attackdate") or "")
        if not nom or not quand or len(nom) > 70 or PARTICULIER.match(nom) or HORS.search(nom) or ".onion" in nom:
            continue
        if nom.lower() in vus:
            continue
        vus.add(nom.lower())
        vict.append({"nom": nom, "groupe": propre(v.get("group") or v.get("group_name") or "").upper()[:24],
                     "secteur": _secteur(v.get("activity")), "quand": quand.isoformat(),
                     "jour": quand.strftime("%d/%m")})
    vict.sort(key=lambda x: x["quand"], reverse=True)
    n30 = sum(1 for x in vict if maintenant - _date(x["quand"]) <= timedelta(days=30))
    recents = [x for x in vict if maintenant - _date(x["quand"]) <= timedelta(days=10)][:8]
    d = {"victimes": recents, "n30": n30} if recents else None
    try:
        json.dump({"t": time.time(), "d": d}, open(CACHE_CYBER, "w", encoding="utf-8"), ensure_ascii=False)
    except OSError:
        pass
    print(f"  cyber : {len(recents)} victime(s) française(s) revendiquée(s) ces 10 jours, {n30} en 30 jours")
    return d


def une_fois(fiche_path=None):
    cands = lire_flux()
    if not cands:
        print("  aucune dépêche lisible : data.json inchangé")
        return
    alertes, fil = rediger(cands)
    data = {"maj": datetime.now(timezone.utc).isoformat(), "alertes": alertes, "fil": fil, "prochain": prochain(), "cyber": cyber()}
    tmp = SORTIE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, SORTIE)
    print(f"  data.json : {len(alertes)} alerte(s), {len(fil)} dépêche(s) au fil")
    if fiche_path:
        fiche(fiche_path, alertes, fil)


if __name__ == "__main__":
    args = sys.argv[1:]
    fp = args[args.index("--fiche") + 1] if "--fiche" in args else None
    if "--boucle" in args:
        minutes = float(args[args.index("--boucle") + 1])
        while True:
            time.sleep(minutes * 60)
            print(time.strftime("%H:%M"), "— mise à jour de l'actualité")
            try:
                une_fois()
            except Exception as e:  # noqa: BLE001
                print(f"  mise à jour ratée ({e}) : on garde la précédente")
    else:
        une_fois(fp)
