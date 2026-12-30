"""MINIATURES — toutes les publications passent par ici (Premières, reportages, directs).

Règle du 30/12/2026 : plus AUCUNE image créée par les workflows (coût, résultat trop faible). Le run écrit un PROMPT travaillé, à
coller dans Gemini / ChatGPT / Grok, avec le lien direct vers la vidéo dans YouTube Studio. Une image que TU déposes est toujours
posée telle quelle. Jamais bloquant.
"""
from __future__ import annotations

import json
import os
import re

import requests

import prompt_miniature

API = "https://generativelanguage.googleapis.com/v1beta"
AR_RE = re.compile(r"[\u0600-\u06ff]")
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


def _json_texte(prompt):
    """Une petite demande de TEXTE (jamais d'image) → JSON."""
    cle = _cle()
    if not cle:
        raise RuntimeError("aucune clé Gemini")
    r = requests.post(f"{API}/models/{_modele(cle)}:generateContent", params={"key": cle}, timeout=120,
                      json={"contents": [{"parts": [{"text": prompt}]}],
                            "generationConfig": {"temperature": 0.9, "responseMimeType": "application/json"}})
    if r.status_code != 200:
        raise RuntimeError(f"Gemini {r.status_code} {r.text[:120]}")
    t = "".join(p.get("text", "") for c in r.json().get("candidates", []) for p in (c.get("content") or {}).get("parts", []))
    return json.loads(re.search(r"\{.*\}", t, re.S).group(0))


def prompt_pour(titre, ar=False, contexte="", deja=None):
    """Le texte à donner. deja = prompt-miniature.txt du paquet (écrit avec toute la vidéo sous les yeux) : repris tel quel."""
    try:
        if deja and os.path.exists(deja):
            t = open(deja, encoding="utf-8").read().strip()
            if len(t) > 300:
                return t
    except OSError:
        pass
    try:
        return prompt_miniature.fabriquer(_json_texte, titre, contexte, ar or bool(AR_RE.search(titre or "")))["texte"]
    except Exception as e:  # noqa: BLE001
        return f"⚠ prompt de miniature non écrit ({str(e)[:120]})"


def studio(vid):
    return f"https://studio.youtube.com/video/{vid}/edit"


def bloc(texte, vid=""):
    """Bloc du résumé du run : lien Studio + prompt à copier."""
    return "\n".join(["", "### 🖼 Miniature à faire" + (f" → [ouvrir la vidéo dans Studio]({studio(vid)})" if vid else ""),
                      "Sans miniature, YouTube affiche une image prise au hasard dans la vidéo.", "", "```", texte.replace("```", ""), "```", ""])


if __name__ == "__main__":
    import sys
    print(prompt_pour(sys.argv[1], contexte=sys.argv[2] if len(sys.argv) > 2 else ""))
