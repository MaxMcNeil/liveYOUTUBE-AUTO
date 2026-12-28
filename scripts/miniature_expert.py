"""MINIATURE EXPERTE — toutes les publications passent par ici, quel que soit le workflow (Premières, reportages, directs).

Chaque miniature est CRÉÉE par l'IA image de Google (clé payante) à partir du sujet : scène spectaculaire, accroche énorme,
ton portrait officiel (FR) ou drapeau du pays (AR). Un « jury » Gemini note les essais comme un expert du taux de clic sur
téléphone et la meilleure part. Jamais bloquant : sans réponse de l'IA, l'image d'origine reste et le run le signale.
"""
from __future__ import annotations

import base64
import io
import json
import os
import re

import requests

API = "https://generativelanguage.googleapis.com/v1beta"
PORTRAIT_FR = "https://raw.githubusercontent.com/MaxMcNeil/Push-overlay/main/assets/portrait/moi-fr.png"
SEUIL = float(os.getenv("MINIATURE_SEUIL") or 7)
_MODELE = [None]


def _cle():
    return (os.getenv("GEMINI_PAYANTE") or os.getenv("GEMINI_API_KEY") or "").strip()


def _modele(cle):
    if _MODELE[0]:
        return _MODELE[0]
    choix = os.getenv("GEMINI_VISION_MODEL", "").strip()
    if not choix:
        try:
            ms = requests.get(f"{API}/models", params={"key": cle, "pageSize": 200}, timeout=30).json().get("models") or []
            noms = [m["name"].replace("models/", "") for m in ms if "generateContent" in (m.get("supportedGenerationMethods") or [])]
            noms = [n for n in noms if "flash" in n and not re.search(r"lite|tts|image|audio|live|embed|thinking", n)]

            def rang(n):
                v = re.search(r"gemini-(\d+(?:\.\d+)?)", n)
                return (-(float(v.group(1)) if v else 0), "preview" in n or "exp" in n, n)
            noms.sort(key=rang)
            choix = noms[0] if noms else ""
        except Exception:  # noqa: BLE001
            choix = ""
    _MODELE[0] = choix or "gemini-2.5-flash"
    return _MODELE[0]


def _jpeg(img_bytes):
    from PIL import Image
    im = Image.open(io.BytesIO(img_bytes)).convert("RGB")
    im.thumbnail((1280, 720))
    b = io.BytesIO()
    im.save(b, "JPEG", quality=88)
    return b.getvalue()


CONSIGNE = """Tu es le meilleur expert mondial du taux de clic (CTR) des miniatures YouTube, spécialiste des chaînes
d'actualité choc vues à 90 % sur TÉLÉPHONE (miniature affichée en petit). Chaîne : {chaine}. Titre de la vidéo : « {titre} ».
Règles de la chaîne (strictes) :
{regles}
Juge cette miniature sans complaisance. Réponds UNIQUEMENT en JSON :
{{"note": 0-10 (CTR attendu : 7 = bonne, 9 = excellente),
  "visage": {{"present": bool, "bouche_ouverte": bool, "yeux_mi_clos": bool, "regard_camera": bool, "net_et_grand": bool}},
  "texte_lisible_telephone": bool, "nb_mots_texte": int, "sujet_compris_en_1_seconde": bool, "fouillis": bool,
  "mots_interdits": bool,
  "defauts": ["défaut précis 1", "..."],
  "accroche": "2 à 4 mots MAJUSCULES, ultra choc, qui donnent envie de cliquer, fidèles au titre, sans mot interdit",
  "accroche_ligne_couleur": "le mot ou les 2 mots de l'accroche à mettre en couleur (le plus fort)",
  "label": "2 à 4 mots MAJUSCULES pour un bandeau rouge (le sujet ou la révélation)",
  "chiffre": "un chiffre fort tiré du titre/description s'il y en a un (ex. « 3 631 MD€ », « 20 DÉMISSIONS »), sinon vide"}}"""

REGLES_FR = """- La miniature montre CE DONT PARLE la vidéo : la personne concernée ou la chose elle-même ; l'animateur n'y est que
  si le sujet n'a ni personne ni image forte. Son absence n'est PAS un défaut.
- S'il est présent, visage de l'animateur (homme, barbe) : bouche FERMÉE, yeux grands ouverts, regard DROIT dans la caméra, visage net et
  grand ; une bouche ouverte, des yeux mi-clos, un regard ailleurs ou une main devant le visage = défaut GRAVE.
- Texte : 2 à 5 mots maximum, énormes, lisibles sur téléphone, fort contraste ; jamais « LIVE MAINTENANT », jamais « PREMIÈRE ».
- Le sujet doit se comprendre en 1 seconde (visuel du sujet, chiffre fort, émotion) ; aucun fouillis.
- Public européen adulte ; ton : indignation, choc, révélation — jamais racoleur vulgaire, jamais « fake IA »."""
REGLES_AR = """- Chaîne arabe SANS VISAGE de l'animateur ; le drapeau du pays traité doit être présent, intégré de façon artistique.
- Texte arabe : 2 à 5 mots, énormes, lisibles sur téléphone, fort contraste ; jamais « LIVE MAINTENANT », jamais « PREMIÈRE ».
- Le sujet doit se comprendre en 1 seconde ; aucun fouillis ; jamais d'aspect « fake IA »."""


def juger(img_bytes, titre, ar=False):
    cle = _cle()
    if not cle:
        return None
    corps = {"contents": [{"parts": [
        {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(_jpeg(img_bytes)).decode()}},
        {"text": CONSIGNE.format(chaine="Gulf Think-Tank (arabe, pays du Golfe)" if ar else "Le Journal du NON (français)",
                                 titre=titre, regles=REGLES_AR if ar else REGLES_FR)}]}],
        "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"}}
    for _ in range(3):
        try:
            r = requests.post(f"{API}/models/{_modele(cle)}:generateContent", params={"key": cle}, json=corps, timeout=120)
            if r.status_code == 200:
                t = "".join(p.get("text", "") for c in r.json().get("candidates", []) for p in (c.get("content") or {}).get("parts", []))
                j = json.loads(re.search(r"\{.*\}", t, re.S).group(0))
                j["note"] = float(j.get("note") or 0)
                return j
            print(f"   jury miniature : Gemini {r.status_code} {r.text[:120]}")
            if r.status_code in (400, 401, 403, 404):
                return None
        except Exception as e:  # noqa: BLE001
            print(f"   jury miniature : {str(e)[:120]}")
    return None


def defaut_grave(j, ar=False):
    if not j:
        return False
    v = j.get("visage") or {}
    if not ar and v.get("present") and (v.get("bouche_ouverte") or v.get("yeux_mi_clos") or not v.get("regard_camera")):
        return True
    return bool(j.get("mots_interdits")) or not j.get("texte_lisible_telephone", True) or j.get("note", 10) < SEUIL


def _police(taille):
    from PIL import ImageFont
    for f in ("/usr/share/fonts/truetype/noto/NotoSans-Black.ttf", "/usr/share/fonts/truetype/noto/NotoSans-ExtraBold.ttf",
              "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        if os.path.exists(f):
            return ImageFont.truetype(f, taille)
    return ImageFont.load_default()


# --------------------------------------------------------------------------- MINIATURES CRÉÉES PAR L'IA IMAGE (28/12/2026)
# « des miniatures créées, pas un truc filmé ou des captures » : l'IA image de Google (Nano Banana) peint la SCÈNE à partir
# du sujet ; le titre est posé par le code (orthographe et lisibilité sûres, français et arabe) ; ton portrait officiel est
# ajouté tel quel (jamais redessiné). L'IA ne dessine JAMAIS de personne réelle (risque de faux) ni de texte.
MODELES_IMAGE = [m for m in (os.getenv("MINIATURE_IMAGE_MODEL", "").strip(), "gemini-3-pro-image", "gemini-3.1-flash-image") if m]
NB_ESSAIS = int(os.getenv("MINIATURE_ESSAIS") or 2)
CIBLE = float(os.getenv("MINIATURE_CIBLE") or 8)   # sous cette note du jury, un 2e tour est lancé
DRAPEAU = "https://raw.githubusercontent.com/MaxMcNeil/Montage-LV-final/main/medias/drapeaux/{}.png"
PAYS = {"sa": ("السعودي", "الرياض", "جدة", "saudi"), "om": ("سلطنة عمان", "العماني", "مسقط", "oman"),
        "kw": ("الكويت", "kuwait"), "ae": ("الإمارات", "الاماراتي", "دبي", "أبوظبي", "emirat"), "qa": ("قطر", "الدوحة", "qatar"),
        "bh": ("البحرين", "المنامة", "bahrain"), "ye": ("اليمن", "yemen"), "iq": ("العراق", "iraq"), "ir": ("إيران", "ايران", "iran"),
        "eg": ("مصر", "egypt"), "jo": ("الأردن", "jordan"), "lb": ("لبنان", "lebanon")}
AR_RE = re.compile(r"[\u0600-\u06ff]")

DIRECTION = """Tu es le directeur artistique des miniatures YouTube les plus cliquées en actualité choc (chaîne : {chaine}).
Vidéo — titre : « {titre} ». Contexte : {contexte}
Réponds UNIQUEMENT en JSON :
{{"accroche": "2 à 4 mots en {langue}, ultra choc, compréhensibles SEULS (le sujet se devine), fidèles au contenu",
  "fort": "le mot (ou les 2 mots) de l'accroche à mettre en couleur",
  "label": "2 à 3 mots en {langue} pour un bandeau rouge : le sujet précis (noms, lieu, chose)",
  "vedette": "personne" si le sujet principal est UNE personnalité publique nommée ; "sujet" si une chose, un lieu, un fait
   ou un phénomène peut se MONTRER (le cas normal) ; "moi" seulement pour un coup de gueule abstrait, sans rien à montrer,
  "personne": "nom complet en alphabet latin de cette personnalité (si vedette = personne), sinon vide",
  "scenes": ["{n} descriptions EN ANGLAIS de scènes différentes, spectaculaires et immédiatement lisibles qui MONTRENT le
   sujet (objets, lieux, symboles, conséquences), un seul élément dominant, contraste fort, lumière dramatique"]}}
Interdit dans les scènes : toute personne réelle ou reconnaissable (nommée ou non), tout texte, lettre, logo, drapeau,
carte, gore. Des silhouettes anonymes de dos ou à contre-jour sont permises."""


def _json_texte(cle, prompt):
    r = requests.post(f"{API}/models/{_modele(cle)}:generateContent", params={"key": cle}, timeout=120,
                      json={"contents": [{"parts": [{"text": prompt}]}],
                            "generationConfig": {"temperature": 0.9, "responseMimeType": "application/json"}})
    r.raise_for_status()
    t = "".join(p.get("text", "") for c in r.json().get("candidates", []) for p in (c.get("content") or {}).get("parts", []))
    return json.loads(re.search(r"\{.*\}", t, re.S).group(0))


MONTAGE = "https://github.com/MaxMcNeil/Montage-LV-final"


class _Verif:
    """Contrôle d'identité demandé par la recherche de photos de presse (du Montage) : l'IA dit QUI est sur la photo."""
    ok = True

    def __init__(self, cle):
        self.cle = cle

    def json(self, prompt, image=None, media_key=None, **_):
        parts = []
        if image:
            parts.append({"inline_data": {"mime_type": image[0], "data": base64.b64encode(image[1]).decode()}})
        r = requests.post(f"{API}/models/{_modele(self.cle)}:generateContent", params={"key": self.cle}, timeout=120,
                          json={"contents": [{"parts": parts + [{"text": prompt}]}],
                                "generationConfig": {"temperature": 0, "responseMimeType": "application/json"}})
        r.raise_for_status()
        t = "".join(p.get("text", "") for c in r.json().get("candidates", []) for p in (c.get("content") or {}).get("parts", []))
        return json.loads(re.search(r"\{.*\}", t, re.S).group(0))


def photo_personne(cle, nom, journal=print):
    """Vraie photo de presse de la personne dont parle la vidéo (jamais dessinée par l'IA). Même recherche et même règle que
    le Montage : gardée seulement si l'IA y reconnaît CETTE personne — sinon pas de photo (jamais quelqu'un d'autre)."""
    import subprocess, sys, tempfile
    try:
        d = os.path.join(tempfile.gettempdir(), "montage-photos")
        if not os.path.exists(os.path.join(d, "montage", "photo_presse.py")):
            subprocess.run(["git", "clone", "-q", "--depth", "1", MONTAGE, d], check=True, timeout=300)
        if d not in sys.path:
            sys.path.insert(0, d)
        from montage import photo_presse as PP
        PP.VERIF = _Verif(cle)
        got = PP.photo_presse(nom, "fr", os.path.join(tempfile.mkdtemp(), "p.jpg"), personne=True)
        if got:
            journal(f"   photo de presse de « {nom} » : {got.get('credit')}")
            return open(got["path"], "rb").read()
        journal(f"   pas de photo vérifiée de « {nom} » : miniature sans photo de personne")
    except Exception as e:  # noqa: BLE001
        journal(f"   photo de « {nom} » impossible : {str(e)[:150]}")
    return None


def image_ia(cle, scene, ar, portrait=True):
    """Une scène 16:9 créée par l'IA image ; None si aucun modèle ne la donne."""
    cote = "Keep the whole lower half darker and uncluttered for a headline." if ar else \
        ("Keep the LEFT half darker and uncluttered for a headline; a presenter will be placed on the RIGHT third." if portrait
         else "Keep the LEFT half darker for a headline; put the dominant subject LARGE on the RIGHT half.")
    prompt = (f"Cinematic, ultra high-impact YouTube thumbnail background, 16:9. {scene}. Bold colours, deep contrast, "
              f"dramatic rim light, one dominant subject readable on a tiny phone screen. {cote} "
              "No text, no letters, no logos, no flags, no watermark, no real or recognizable people.")
    for modele in MODELES_IMAGE:
        conf = {"responseModalities": ["IMAGE"], "imageConfig": {"aspectRatio": "16:9", "imageSize": "2K"}}
        try:
            r = requests.post(f"{API}/models/{modele}:generateContent", params={"key": cle}, timeout=240,
                              json={"contents": [{"parts": [{"text": prompt}]}], "generationConfig": conf})
            if r.status_code != 200:
                print(f"   image IA {modele} : {r.status_code} {r.text[:200]}")
                continue
            for c in r.json().get("candidates", []):
                for part in (c.get("content") or {}).get("parts", []):
                    d = part.get("inlineData") or part.get("inline_data")
                    if d and d.get("data") and not part.get("thought"):
                        return base64.b64decode(d["data"])
            print(f"   image IA {modele} : réponse sans image")
        except Exception as e:  # noqa: BLE001
            print(f"   image IA {modele} : {str(e)[:160]}")
    return None


def _police_ar(taille):
    from PIL import ImageFont
    for f in ("/usr/share/fonts/truetype/noto/NotoSansArabic-Black.ttf", "/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf",
              "/usr/share/fonts/truetype/noto/NotoKufiArabic-Bold.ttf", "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Bold.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        if os.path.exists(f):
            return ImageFont.truetype(f, taille)
    return _police(taille)


def _lignes(d, mots, f, zone):
    out = [""]
    for m in mots:
        essai = (out[-1] + " " + m).strip()
        if out[-1] and d.textlength(essai, font=f) > zone:
            out.append(m)
        else:
            out[-1] = essai
    return out


def composer(fond_bytes, direction, ar=False, codes=(), portrait=True, photo=None):
    """Scène IA + bandeau + accroche énorme + (FR) ton portrait officiel / (AR) drapeau du pays."""
    from PIL import Image, ImageDraw, ImageFilter, ImageOps
    W, H = 1280, 720
    im = ImageOps.fit(Image.open(io.BytesIO(fond_bytes)).convert("RGB"), (W, H), Image.LANCZOS).convert("RGBA")
    if ar:                                   # ombre en bas : le texte arabe au centre bas
        g = Image.new("L", (1, H))
        for y in range(H):
            g.putpixel((0, y), int(235 * min(1.0, max(0.0, (y - H * 0.34) / (H * 0.4)))))
    else:                                    # ombre à gauche : le texte
        g = Image.new("L", (W, 1))
        for x in range(W):
            g.putpixel((x, 0), int(225 * max(0.0, 1 - x / (W * 0.78))))
    voile = Image.new("RGBA", (W, H), (4, 5, 10, 255))
    voile.putalpha(g.resize((W, H)))
    im.alpha_composite(voile)
    if photo:                                # la personne concernée : carte distincte avec son nom (jamais fondue dans la scène)
        ph = ImageOps.fit(Image.open(io.BytesIO(photo)).convert("RGB"), (400, 480) if ar else (470, 610), Image.LANCZOS, centering=(0.5, 0.25))
        x0, y0 = (40, 196) if ar else (W - 510, 55)
        cadre = Image.new("RGBA", (ph.width + 16, ph.height + 16), (245, 245, 245, 255))
        cadre.paste(ph, (8, 8))
        ombre = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(ombre).rectangle([x0 + 10, y0 + 14, x0 + cadre.width + 10, y0 + cadre.height + 14], fill=(0, 0, 0, 200))
        im.alpha_composite(ombre.filter(ImageFilter.GaussianBlur(16)))
        im.alpha_composite(cadre, (x0, y0))
    elif portrait and not ar:
        try:
            p = Image.open(io.BytesIO(requests.get(PORTRAIT_FR, timeout=30).content)).convert("RGBA")
            p = p.crop(p.getbbox())
            p = p.resize((int(p.width * 690 / p.height), 690), Image.LANCZOS)
            x = W - p.width + 30
            halo = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            a = Image.new("L", (W, H), 0)
            a.paste(p.split()[3], (x, H - p.height))
            halo.paste(Image.new("RGBA", (W, H), (255, 190, 40, 255)), (0, 0), a.filter(ImageFilter.GaussianBlur(16)).point(lambda v: min(255, v * 2)))
            im.alpha_composite(halo)
            im.alpha_composite(p, (x, H - p.height))
        except Exception as e:  # noqa: BLE001
            print(f"   portrait indisponible ({str(e)[:80]})")
    d = ImageDraw.Draw(im)
    police = _police_ar if ar else _police
    acc = (direction.get("accroche") or "").strip()
    fort = (direction.get("fort") or "").strip()
    label = (direction.get("label") or "").strip()
    if not ar:
        acc, fort, label = acc.upper(), fort.upper(), label.upper()
    kw = {"direction": "rtl"} if ar else {}
    zone, haut = ((760 if photo else 1180), 290) if ar else (700, 500)
    for taille in range(190, 70, -6):
        f = police(taille)
        lignes = _lignes(d, acc.split(), f, zone)
        if len(lignes) <= (2 if ar else 3) and all(d.textlength(l, font=f) <= zone for l in lignes) and len(lignes) * taille * (1.3 if ar else 1.02) <= haut:
            break
    pas = int(taille * (1.3 if ar else 1.02))
    y = H - 30 - pas * len(lignes) if ar else 150
    for l in lignes:
        coul = (255, 212, 0, 255) if fort and any(m in l.split() for m in fort.split()) else (255, 255, 255, 255)
        centre = 860 if photo else W / 2     # AR avec photo à gauche : le texte à droite, jamais dessus
        x = centre - d.textlength(l, font=f, **kw) / 2 if ar else 40
        d.text((x + 6, y + 8), l, font=f, fill=(0, 0, 0, 200), **kw)
        d.text((x, y), l, font=f, fill=coul, stroke_width=max(6, taille // 16), stroke_fill="black", **kw)
        y += pas
    nom = (direction.get("personne") or "").strip() if photo else ""
    if nom and not ar:
        fn = _police(34)
        w = d.textlength(nom.upper(), font=fn)
        cx = W - 510 + 243
        d.rectangle([cx - w / 2 - 18, 606, cx + w / 2 + 18, 660], fill=(12, 12, 16, 255))
        d.text((cx, 633), nom.upper(), font=fn, fill="white", anchor="mm")
    if label:
        fl = police(40)
        w = d.textlength(label, font=fl, **kw)
        x0 = W - 40 - w - 40 if ar else 40
        d.rounded_rectangle([x0, 34, x0 + w + 40, 108], radius=10, fill=(208, 20, 31, 255))
        d.text((x0 + 20, 71), label, font=fl, fill="white", anchor="lm", **kw)
    x = 36
    for code in codes[:2]:                   # drapeau officiel (jamais redessiné par l'IA)
        try:
            dr = Image.open(io.BytesIO(requests.get(DRAPEAU.format(code), timeout=30).content)).convert("RGB").resize((190, 142), Image.LANCZOS)
            d.rounded_rectangle([x - 6, 28, x + 196, 182], radius=14, fill=(245, 245, 245, 255))
            im.paste(dr, (x, 34))
            x += 214
        except Exception as e:  # noqa: BLE001
            print(f"   drapeau {code} indisponible ({str(e)[:60]})")
    b = io.BytesIO()
    im.convert("RGB").save(b, "JPEG", quality=92)
    if b.tell() > 1_900_000:
        b = io.BytesIO()
        im.convert("RGB").save(b, "JPEG", quality=82)
    return b.getvalue()


def pays(texte):
    t = texte.lower()
    n = sorted(((sum(t.count(k) for k in kws), c) for c, kws in PAYS.items()), reverse=True)
    return [c for v, c in n[:1] if v]


def creer(titre, contexte="", ar=False, journal=print):
    """(octets de la meilleure miniature créée, son jugement) ; (None, None) si l'IA image n'a rien donné."""
    cle = _cle()
    if not cle:
        return None, None
    consigne = (DIRECTION.format(chaine="Gulf Think-Tank (arabe, pays du Golfe)" if ar else "Le Journal du NON (français)",
                                          titre=titre, contexte=(contexte or "(le titre seul)")[:2500],
                                          langue="arabe parlé simple" if ar else "français", n=NB_ESSAIS))
    d = _json_texte(cle, consigne)
    codes = pays(f"{titre} {contexte}") if ar else []
    vedette = str(d.get("vedette") or "sujet").lower()
    photo = photo_personne(cle, d["personne"], journal) if vedette == "personne" and d.get("personne") else None
    portrait = vedette == "moi" and not ar
    meilleur, jm, defauts = None, None, []
    for tour in range(2):                    # 2e tour seulement si le jury n'est pas convaincu : il repart de ses reproches
        if tour:
            if jm is None or jm["note"] >= CIBLE:
                break
            try:
                d2 = _json_texte(cle, consigne + f"\nLes essais précédents (accroche « {d.get('accroche')} ») ont été notés "
                                 f"{jm['note']:.0f}/10. Reproches : {'; '.join(defauts)[:800]}. Change d'accroche et de scènes.")
                d = {**d, **{k: d2[k] for k in ("accroche", "fort", "label", "scenes") if d2.get(k)}}
            except Exception as e:  # noqa: BLE001 - le 1er tour reste
                journal(f"   2e tour impossible : {str(e)[:120]}")
                break
        for scene in (d.get("scenes") or [titre])[:NB_ESSAIS]:
            fond = image_ia(cle, scene, ar, portrait)
            if not fond:
                continue
            essai = composer(fond, d, ar, codes, portrait, photo)
            j = juger(essai, titre, ar) or {"note": 0}
            defauts += [str(x) for x in (j.get("defauts") or [])]
            journal(f"   🎨 miniature créée : « {d.get('accroche')} » → jury {j['note']:.0f}/10")
            if meilleur is None or j["note"] > jm["note"]:
                meilleur, jm = essai, j
            if j["note"] >= 9:
                return meilleur, jm
    return meilleur, jm


def meilleure(chemin, titre, ar=False, journal=print, contexte=""):
    """Remplace la miniature (ou la crée si elle manque) par une miniature CRÉÉE par l'IA. Jamais bloquant : si l'IA image
    ne répond pas, l'ancienne image reste et le résumé du run le DIT."""
    ar = ar or bool(AR_RE.search(titre or ""))
    chemin = str(chemin)
    try:
        orig = open(chemin, "rb").read()
    except OSError:
        orig = None
    marque = chemin + ".ia"
    if orig and os.path.exists(marque) and open(marque).read() == str(len(orig)):
        return "miniature déjà créée par l'IA"
    try:
        neuve, j = creer(titre, contexte, ar, journal)
    except Exception as e:  # noqa: BLE001
        neuve, j = None, None
        journal(f"   miniature IA : {str(e)[:200]}")
    if not neuve:
        return "⚠ miniature IA NON créée (clé payante absente ou IA image sans réponse) — ancienne image gardée : change-la dans Studio"
    if orig:
        try:
            open(re.sub(r"\.jpe?g$", "", chemin) + "-avant-ia.jpg", "wb").write(orig)
        except OSError:
            pass
    open(chemin, "wb").write(neuve)
    open(marque, "w").write(str(len(neuve)))
    note = j["note"] if j else 0
    faible = f" — ⚠ sous {SEUIL:.0f}/10, à vérifier dans Studio" if note < SEUIL else ""
    return f"🎨 miniature créée par l'IA (jury {note:.0f}/10){faible}"


if __name__ == "__main__":
    import sys
    print(meilleure(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "", ar=len(sys.argv) > 3 and sys.argv[3] == "ar"))
