#!/usr/bin/env python3
"""SONDAGE DU LIVE : le vrai sondage YouTube, dans le chat du direct en cours (lancé par l'appli Prompteur).

  ouvrir : ferme d'abord le sondage précédent s'il y en a un, puis publie le nouveau (épinglé en haut du chat).
           Même question déjà en ligne (2e téléphone, double appui) → rien n'est envoyé : jamais de doublon.
  fermer : ferme le sondage en cours (YouTube affiche alors les résultats dans le chat). Rien d'ouvert → rien à faire.

Rien n'est ajouté à la vidéo : ni OBS, ni l'image, ni le micro ne sont touchés. Autorisation : celle de tous les autres
workflows (GOOGLE_REFRESH_TOKEN, droit YouTube complet), rien à refaire. Le sondage ouvert est noté dans la variable du
dépôt SONDAGE_ACTIF_FR (direct|chat|message|question) pour pouvoir le refermer au sujet suivant.
"""
import json
import os
import sys
import time

import requests

API = "https://www.googleapis.com/youtube/v3"
CH = (os.environ.get("CHAINE") or "fr").strip().lower()[:2]
VAR = f"SONDAGE_ACTIF_{CH.upper()}"
REPO = os.environ.get("GITHUB_REPOSITORY", "MaxMcNeil/liveYOUTUBE-AUTO")
SUM = os.environ.get("GITHUB_STEP_SUMMARY", "/dev/stdout")
TOK = None


def resume(*lignes):
    with open(SUM, "a", encoding="utf-8") as f:
        f.write("\n".join(lignes) + "\n")
    for l in lignes:
        print(l)


def stop(msg):
    resume(f"### ⚠ {msg}")
    print(f"::error::{msg}")
    sys.exit(1)


def jeton():
    r = requests.post("https://oauth2.googleapis.com/token", data={
        "client_id": os.environ["GOOGLE_CLIENT_ID"], "client_secret": os.environ["GOOGLE_CLIENT_SECRET"],
        "refresh_token": os.environ["GOOGLE_REFRESH_TOKEN"], "grant_type": "refresh_token"}, timeout=30)
    j = r.json()
    if "access_token" not in j:
        stop(f"Autorisation Google refusée ({j.get('error')}) : à refaire avec le workflow d'autorisation habituel.")
    return j["access_token"]


def api(method, url, **kw):
    r = None
    for essai in range(4):
        try:
            r = requests.request(method, url, headers={"Authorization": f"Bearer {TOK}"}, timeout=30, **kw)
        except requests.RequestException:
            time.sleep(3 * (essai + 1))
            continue
        if r.status_code in (500, 502, 503, 504):
            time.sleep(3 * (essai + 1))
            continue
        return r
    if r is None:
        stop("YouTube injoignable (réseau).")
    return r


def raison(r):
    """Code d'erreur YouTube lisible (quotaExceeded, liveChatDisabled, preconditionCheckFailed…)."""
    try:
        e = r.json().get("error", {})
        errs = e.get("errors") or [{}]
        return errs[0].get("reason") or e.get("status") or str(r.status_code), e.get("message", "")
    except Exception:
        return str(r.status_code), r.text[:200]


# ---------------------------------------------------------------- mémoire du sondage ouvert (variable du dépôt)
def gh(method, path, **kw):
    t = os.environ.get("GH_PAT", "")
    if not t:
        return None
    try:
        return requests.request(method, f"https://api.github.com/repos/{REPO}{path}", timeout=20,
                                headers={"Authorization": f"Bearer {t}", "Accept": "application/vnd.github+json"}, **kw)
    except requests.RequestException:
        return None


def lire_memoire():
    r = gh("GET", f"/actions/variables/{VAR}")
    if r is None or r.status_code != 200:
        return None
    v = (r.json().get("value") or "").split("|", 3)
    return v if len(v) == 4 and v[2] else None


def ecrire_memoire(direct, chat, msg, question):
    val = "|".join([direct, chat, msg, question.replace("|", "/")]) if msg else "-"
    r = gh("PATCH", f"/actions/variables/{VAR}", json={"name": VAR, "value": val})
    if r is not None and r.status_code == 404:
        r = gh("POST", "/actions/variables", json={"name": VAR, "value": val})
    if r is None or r.status_code not in (201, 204):
        print(f"(mémoire du sondage non enregistrée : {getattr(r, 'status_code', 'GH_PAT absent')} — la fermeture se fera par recherche dans le chat)")


# ---------------------------------------------------------------- direct et sondages
def direct_en_cours(attente_s):
    """(id du direct, id du chat) du direct en cours. Attend un peu : YouTube met parfois du temps à le passer « en direct »."""
    fin = time.time() + attente_s
    while True:
        r = api("GET", f"{API}/liveBroadcasts", params={"part": "id,snippet", "broadcastStatus": "active",
                                                        "broadcastType": "all", "maxResults": 5})
        if r.status_code != 200:
            code, msg = raison(r)
            stop(f"Liste des directs refusée par YouTube ({code}) {msg}")
        items = [b for b in r.json().get("items", []) if b.get("snippet", {}).get("liveChatId")]
        if items:
            b = max(items, key=lambda x: x["snippet"].get("actualStartTime") or "")
            return b["id"], b["snippet"]["liveChatId"]
        if time.time() >= fin:
            return None, None
        time.sleep(15)


def sondages_actifs(chat):
    """Sondages encore ouverts dans le chat (secours si la mémoire est vide : sondage lancé ailleurs, mémoire perdue)."""
    trouves, page = [], None
    for _ in range(5):
        p = {"liveChatId": chat, "part": "id,snippet", "maxResults": 2000}
        if page:
            p["pageToken"] = page
        r = api("GET", f"{API}/liveChat/messages", params=p)
        if r.status_code != 200:
            break
        j = r.json()
        actif = j.get("activePollItem")
        if isinstance(actif, dict) and actif.get("id"):
            trouves.append(actif["id"])
        for m in j.get("items", []):
            pd = (m.get("snippet") or {}).get("pollDetails") or {}
            if (pd.get("metadata") or {}).get("status") == "active" or pd.get("status") == "active":
                trouves.append(m["id"])
        page = j.get("nextPageToken")
        if not page or not j.get("items"):
            break
    return list(dict.fromkeys(trouves))


def fermer_message(msg_id):
    r = api("POST", f"{API}/liveChat/messages/transition", params={"id": msg_id, "status": "closed", "part": "snippet"})
    if r.status_code == 200:
        return True
    code, msg = raison(r)
    print(f"(fermeture de {msg_id} : {code} {msg} — déjà fermé ou introuvable, on continue)")
    return False


def fermer(chat, memoire):
    """Ferme le sondage ouvert de ce chat. Renvoie True si quelque chose a été fermé."""
    ferme = False
    if memoire and memoire[1] == chat:
        ferme = fermer_message(memoire[2])
    if not ferme:
        for mid in sondages_actifs(chat):
            ferme = fermer_message(mid) or ferme
    return ferme


def nettoyer(question, options):
    q = " ".join((question or "").split())
    if len(q) > 100:                                   # limite YouTube : coupée proprement au dernier mot entier
        q = q[:100].rsplit(" ", 1)[0].rstrip(" ,;:-") + "…"
        q = q[:100]
    opts = [" ".join(o.split()) for o in (options or "").split("|")]
    opts = [o for o in opts if o][:4]
    return q, opts


def publier(chat, q, opts):
    corps = {"snippet": {"liveChatId": chat, "type": "pollEvent",
                         "pollDetails": {"metadata": {"questionText": q, "options": [{"optionText": o} for o in opts]}}}}
    return api("POST", f"{API}/liveChat/messages", params={"part": "snippet"}, json=corps)


# ---------------------------------------------------------------- actions
def sans_direct(attente):
    """Pas de direct en cours (podcast ou script lu en ENREGISTREMENT, répétition…) : ce n'est pas une erreur.
    Le run s'annule lui-même → « annulé » (gris), jamais un échec rouge ; l'appli Prompteur reconnaît « annulé » et met les
    sondages en pause sans bandeau ni message (elle revérifie discrètement au chapitre suivant : si le direct démarre, ils
    reprennent tout seuls). Si l'annulation est impossible : échec comme avant (l'appli affiche alors l'avertissement)."""
    resume(f"### ⏸ Aucun direct en cours (attendu {attente} s) : sondage non publié — normal si tu enregistres hors live.",
           "Run annulé exprès : l'appli Prompteur met les sondages en pause sans te déranger.")
    rid, tok = os.environ.get("GITHUB_RUN_ID", ""), os.environ.get("GITHUB_TOKEN", "")
    if rid and tok:
        try:
            r = requests.post(f"https://api.github.com/repos/{REPO}/actions/runs/{rid}/cancel", timeout=20,
                              headers={"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json"})
            if r.status_code in (202, 409):
                time.sleep(120)            # l'annulation arrive pendant cette attente
            else:
                print(f"(annulation refusée : {r.status_code})")
        except requests.RequestException as e:
            print(f"(annulation impossible : {e})")
    stop("Aucun direct en cours sur la chaîne : sondage non publié.")


def ouvrir():
    q, opts = nettoyer(os.environ.get("QUESTION"), os.environ.get("OPTIONS"))
    if not q or len(opts) < 2:
        stop("Sondage mal écrit : il faut une question et 2 à 4 réponses séparées par « | ».")
    try:   # 27/12/2026 : l'appli demande une attente courte quand elle a déjà constaté « pas de direct » (enregistrement)
        attente = max(0, min(180, int((os.environ.get("ATTENTE") or "180").strip())))
    except ValueError:
        attente = 180
    direct, chat = direct_en_cours(attente)
    if not chat:
        sans_direct(attente)
    memoire = lire_memoire()
    if memoire and memoire[1] == chat and memoire[3] == q.replace("|", "/"):
        resume(f"### ✅ Ce sondage est déjà en ligne : « {q} » (rien renvoyé, pas de doublon)")
        return
    if memoire and memoire[1] == chat:     # règle du 28/12 : un seul sondage, du début à la fin du live
        resume(f"### ✅ Sondage gardé : « {memoire[3]} » (un seul par live). Pour en changer : action « cloturer », puis « ouvrir ».")
        return
    fermer(chat, memoire)
    r = publier(chat, q, opts)
    if r.status_code != 200:
        code, msg = raison(r)
        if code == "preconditionCheckFailed" or "active poll" in msg.lower():
            # un sondage inconnu est encore épinglé (lancé à la main, mémoire perdue) : on le cherche, on le ferme, on réessaie
            for mid in sondages_actifs(chat):
                fermer_message(mid)
            time.sleep(2)
            r = publier(chat, q, opts)
            code, msg = raison(r) if r.status_code != 200 else ("", "")
        if r.status_code != 200:
            if code == "quotaExceeded":
                stop("Quota YouTube du jour épuisé : sondage non publié (le quota revient demain).")
            if code == "liveChatDisabled":
                stop("Le chat de ce direct est désactivé : impossible d'y publier un sondage.")
            stop(f"YouTube a refusé le sondage ({code}) {msg}")
    mid = r.json().get("id", "")
    ecrire_memoire(direct, chat, mid, q)
    resume(f"### 📊 Sondage en ligne : « {q} »", "", *[f"- {o}" for o in opts])


def fermer_action(vraiment=False):
    direct, chat = direct_en_cours(0)
    memoire = lire_memoire()
    if chat and not vraiment:      # « fermer » envoyé tout seul par le Prompteur à chaque sujet : le sondage reste en ligne
        resume("### 📊 Sondage gardé ouvert jusqu'à la fin du live (un seul par live). Fermeture à la main : action « cloturer ».")
        return
    if not chat:
        if memoire:
            ecrire_memoire("", "", "", "")
        resume("### Aucun direct en cours : rien à fermer.")
        return
    ok = fermer(chat, memoire)
    ecrire_memoire("", "", "", "")
    resume("### ✅ Sondage fermé : les résultats sont dans le chat." if ok else "### Aucun sondage ouvert : rien à fermer.")


if __name__ == "__main__":
    TOK = jeton()
    action = (os.environ.get("ACTION") or (sys.argv[1] if len(sys.argv) > 1 else "")).strip().lower()
    if action == "ouvrir":
        ouvrir()
    elif action in ("fermer", "cloturer"):
        fermer_action(vraiment=action == "cloturer")
    else:
        stop(f"Action inconnue : « {action} » (ouvrir ou fermer).")
