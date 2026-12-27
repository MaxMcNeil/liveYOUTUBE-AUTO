"""MINIATURE EXPERTE — dernier contrôle de CHAQUE miniature avant qu'elle parte sur YouTube (Premières, reportages).

Toutes les miniatures passent par ici, quel que soit le workflow qui les a fabriquées (Montage, Faceless, War Room,
reportages d'après-live…). Un « jury » Gemini (clé payante, quelques centimes) les regarde comme un expert du taux de clic
YouTube sur téléphone, avec TES règles :
  • ton visage : bouche FERMÉE, yeux grands ouverts, regard droit dans la caméra, visage net et assez grand ;
  • texte : 2 à 5 mots, énorme, lisible sur un téléphone, fort contraste ; jamais « LIVE MAINTENANT », jamais « première » ;
  • le sujet doit se comprendre en une seconde (un visuel, un chiffre, une émotion), pas de fouillis ;
  • chaîne arabe : sans visage, drapeau du pays traité intégré.
Note < 7 ou défaut grave (bouche ouverte, yeux mi-clos, regard ailleurs, texte illisible…) → sur la chaîne FR, une
miniature de remplacement est fabriquée tout de suite : ton portrait officiel (regard caméra, bouche fermée), une accroche
choc de 2 à 4 mots écrite par le jury, un chiffre fort si le sujet en a un, et l'image du sujet en fond. Elle est jugée à
son tour, et la meilleure des deux part. Jamais bloquant : sans clé ou si Gemini ne répond pas, la miniature d'origine part.
"""
from __future__ import annotations

import base64
import io
import json
import os
import re
import textwrap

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

REGLES_FR = """- Visage de l'animateur (homme, barbe) : bouche FERMÉE, yeux grands ouverts, regard DROIT dans la caméra, visage net et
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


def fabriquer_fr(orig_bytes, j):
    """Miniature de remplacement FR : fond = image du sujet (l'ancienne miniature, floutée et assombrie),
    ton portrait officiel à droite (regard caméra, bouche fermée), accroche énorme + bandeau rouge + chiffre."""
    from PIL import Image, ImageDraw, ImageFilter, ImageEnhance
    W, H = 1280, 720
    fond = Image.open(io.BytesIO(orig_bytes)).convert("RGB").resize((W, H))
    fond = ImageEnhance.Brightness(fond.filter(ImageFilter.GaussianBlur(14))).enhance(0.5)
    im = fond.convert("RGBA")
    grad = Image.new("L", (W, 1))
    for x in range(W):
        grad.putpixel((x, 0), int(235 * max(0.0, 1 - x / (W * 0.75))))
    im.alpha_composite(Image.merge("RGBA", (*[Image.new("L", (W, H), 6)] * 3, grad.resize((W, H)))))
    try:
        p = Image.open(io.BytesIO(requests.get(PORTRAIT_FR, timeout=30).content)).convert("RGBA")
        p = p.resize((int(p.width * 700 / p.height), 700))
        ombre = Image.new("RGBA", p.size, (0, 0, 0, 0))
        ombre.putalpha(p.split()[3].filter(ImageFilter.GaussianBlur(18)).point(lambda a: int(a * 0.8)))
        x = W - p.width + 60
        im.alpha_composite(ombre, (x - 10, H - p.height + 10))
        im.alpha_composite(p, (x, H - p.height))
    except Exception as e:  # noqa: BLE001
        print(f"   portrait indisponible ({str(e)[:80]})")
    d = ImageDraw.Draw(im)
    label = (j.get("label") or "").upper()[:34]
    if label:
        fl = _police(36)
        w = d.textlength(label, font=fl)
        d.rectangle([44, 36, 44 + w + 40, 92], fill=(208, 20, 31, 255))
        d.text((64, 64), label, font=fl, fill="white", anchor="lm")
    acc = (j.get("accroche") or "").upper().strip() or "LA VÉRITÉ"
    fort = (j.get("accroche_ligne_couleur") or "").upper().strip()
    zone = 680
    for taille in (128, 118, 108, 98, 88, 78):
        f = _police(taille)
        lignes = textwrap.wrap(acc, width=max(6, int(zone / (taille * 0.58))))
        if len(lignes) <= 3 and all(d.textlength(l, font=f) <= zone for l in lignes):
            break
    y = 120
    for l in lignes[:3]:
        coul = (255, 212, 0, 255) if fort and fort in l else (255, 255, 255, 255)
        d.text((40, y), l, font=f, fill=coul, stroke_width=7, stroke_fill="black")
        y += int(taille * 1.02)
    chiffre = (j.get("chiffre") or "").upper().strip()[:16]
    if chiffre and y < 560:
        fc = _police(70)
        w = d.textlength(chiffre, font=fc)
        tag = Image.new("RGBA", (int(w) + 44, 100), (0, 0, 0, 0))
        dt_ = ImageDraw.Draw(tag)
        dt_.rectangle([0, 0, tag.width, tag.height], fill=(208, 20, 31, 255))
        dt_.text((22, 50), chiffre, font=fc, fill="white", anchor="lm")
        tag = tag.rotate(3, expand=True, resample=Image.BICUBIC)
        im.alpha_composite(tag, (44, min(600, y + 20)))
    b = io.BytesIO()
    im.convert("RGB").save(b, "JPEG", quality=92)
    return b.getvalue()


def meilleure(chemin, titre, ar=False, journal=print):
    """Juge la miniature ; si elle est faible (FR), en fabrique une meilleure et garde la meilleure des deux.
    Réécrit le fichier si le remplacement gagne. Renvoie une phrase pour le résumé du run."""
    try:
        orig = open(chemin, "rb").read()
    except OSError:
        return ""
    j = juger(orig, titre, ar)
    if not j:
        return "jury miniature indisponible (miniature d'origine)"
    base = f"jury {j['note']:.0f}/10"
    if not defaut_grave(j, ar):
        return f"miniature validée ({base})"
    defauts = "; ".join((j.get("defauts") or [])[:3])
    journal(f"   ⚠ miniature faible ({base}) : {defauts}")
    if ar:
        return f"⚠ miniature faible ({base} : {defauts[:120]}) — gardée (chaîne arabe : pas de remplacement automatique)"
    try:
        neuve = fabriquer_fr(orig, j)
    except Exception as e:  # noqa: BLE001
        return f"⚠ miniature faible ({base}), remplacement impossible ({str(e)[:80]})"
    j2 = juger(neuve, titre, ar)
    n2 = j2["note"] if j2 else 0
    if j2 and (n2 > j["note"] or (defaut_grave(j, ar) and not defaut_grave(j2, ar))):
        open(chemin, "wb").write(neuve)
        try:
            open(re.sub(r"\.jpe?g$", "", str(chemin)) + "-avant-jury.jpg", "wb").write(orig)
        except OSError:
            pass
        return f"🖼️ miniature REMPLACÉE par le jury ({j['note']:.0f}/10 → {n2:.0f}/10 ; défauts corrigés : {defauts[:140]})"
    return f"⚠ miniature faible ({base}), le remplacement n'était pas meilleur ({n2:.0f}/10) — d'origine gardée"


if __name__ == "__main__":
    import sys
    print(meilleure(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "", ar=len(sys.argv) > 3 and sys.argv[3] == "ar"))
