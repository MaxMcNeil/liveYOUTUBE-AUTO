"""CAHIER DES CHARGES SHORT, au dernier moment avant l'envoi sur YouTube (tous les Shorts passent ici, quel que soit le
workflow qui les a fabriqués) : 4 à 6 hashtags, aucun appel à s'abonner dans le texte. Ne bloque jamais une publication."""
import re

ABO = re.compile(r"abonne[sz]?[- ](toi|vous)|\babonnez\b|\blikez\b|lâche[sz]? un (like|pouce)|mette[zs] un (like|pouce)|\bpartage[sz]? (la|cette|ce|le) (vid|live|direct|short)|"
                 r"(activez|active) la cloche|clochette|(é|e)crivez\s+[«\"\d]|subscribe|iscriviti|اشتركوا? (في|بال)|فعّ?لوا? الجرس|ضعوا? (إ|ا)عجاب|شاركوا? (الفيديو|المقطع)", re.I)
HASH = re.compile(r"#[^\s#,،]+")


def hashtags(description: str, tags: list) -> str:
    """Description avec 4 à 6 hashtags (complétés avec les mots-clés de la vidéo : sujet et noms clés) sans appel à s'abonner."""
    d = "\n".join(" ".join(p for p in re.split(r"(?<=[.!?…؟])\s+", l) if not ABO.search(p) or "http" in p) if ABO.search(l) else l
                  for l in str(description or "").split("\n"))
    vus, garde = set(), []
    for h in HASH.findall(re.sub(r"https?://\S+", "", d)):
        if h.lower() != "#shorts" and h.lower() not in vus:
            vus.add(h.lower())
            garde.append(h)
    ajout = []
    for t in tags or []:
        if len(garde) + len(ajout) >= 4:
            break
        mots = re.findall(r"\w+", str(t))
        k = "".join(m[:1].upper() + m[1:] for m in mots) if re.search(r"[A-Za-z]", str(t)) else "_".join(mots)
        h = "#" + k
        if 3 <= len(k) <= 30 and h.lower() not in vus:
            vus.add(h.lower())
            ajout.append(h)
    for h in garde[6:]:
        d = re.sub(re.escape(h) + r"(?![^\s#,،])[ \t]*", "", d)
    if ajout:
        d = d.rstrip() + "\n\n" + " ".join(ajout)
    return re.sub(r"\n{3,}", "\n\n", d).strip()
