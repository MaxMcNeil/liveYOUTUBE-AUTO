"""COÛTS DE PRODUCTION vs REVENUS — partie du tableau de bord YouTube.

Chaque run qui appelle l'IA (War Room, Video to Shorts, OSINT, Vid-o-presse, Montage…) garde son coût 90 jours dans ses
« artifacts » GitHub (cout-ia-*). « Après le live → programmer » garde aussi qui a fabriqué quelle vidéo (artifact production).
Ici on additionne, pour la période : coût réel (0 $ tant que tout est gratuit) et coût « si Gemini payant (2.5 Flash) »,
par workflow, puis par vidéo / Short à côté de ce qu'elle a rapporté. GitHub ne coûte rien (dépôts publics). Aucune IA ici.
Jeton : PUBLI_TOKEN (lecture des dépôts). Sans lui, la partie est simplement absente."""
import io
import json
import os
import re
import zipfile

import requests

DEPOTS = (os.getenv("DEPOTS_COUTS") or "MaxMcNeil/Push-overlay MaxMcNeil/OSINT-teleprompter- MaxMcNeil/Vid-o-presse-finder "
          "MaxMcNeil/Montage-LV-final").split()
ICI = os.getenv("GITHUB_REPOSITORY", "MaxMcNeil/liveYOUTUBE-AUTO")
AR = re.compile(r"golfe|faceless|arab|gulf", re.I)
FR = re.compile(r"war room du jour|war room visible|build video|émission radio|montage", re.I)


def _gh(url, tok, **kw):
    return requests.get(url if url.startswith("http") else f"https://api.github.com/{url}",
                        headers={"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json"}, timeout=60, **kw)


def _artifacts(depot, tok, prefixe, debut):
    out = []
    for page in range(1, 6):
        r = _gh(f"repos/{depot}/actions/artifacts", tok, params={"per_page": 100, "page": page})
        if r.status_code != 200:
            print(f"::warning::coûts : artifacts de {depot} illisibles (HTTP {r.status_code})")
            break
        a = r.json().get("artifacts", [])
        for x in a:
            if x["name"].startswith(prefixe) and not x.get("expired") and x["created_at"][:10] >= debut:
                out.append(x)
        if len(a) < 100 or (a and a[-1]["created_at"][:10] < debut):
            break
    return out


def _lire(x, tok, fichier):
    r = _gh(x["archive_download_url"], tok)
    if r.status_code != 200:
        return None
    try:
        z = zipfile.ZipFile(io.BytesIO(r.content))
        n = next((n for n in z.namelist() if n.endswith(fichier)), None)
        return json.loads(z.read(n)) if n else None
    except Exception:
        return None


def calculer(debut, fin, chaine, revenus_videos=None, infos=None):
    """→ dict {runs, par_workflow, videos, total} ou None (pas de jeton)."""
    tok = os.getenv("PUBLI_TOKEN")
    if not tok:
        return None
    runs, noms = {}, {}
    for depot in DEPOTS:
        for x in _artifacts(depot, tok, "cout-ia", debut):
            j = _lire(x, tok, "cout-ia.json")
            if not j:
                continue
            rid = str((x.get("workflow_run") or {}).get("id", ""))
            k = (depot, rid)
            if k not in noms:
                rr = _gh(f"repos/{depot}/actions/runs/{rid}", tok)
                noms[k] = rr.json().get("name", "?") if rr.status_code == 200 else "?"
            c = runs.setdefault(k, {"depot": depot.split("/")[-1], "workflow": noms[k], "date": x["created_at"][:10],
                                    "appels": 0, "lus": 0, "ecrits": 0, "reel": 0.0, "si25": 0.0, "chaine": None})
            for r_ in j.get("runs", []):
                c["appels"] += r_["tot"]["appels"]; c["lus"] += r_["tot"]["lus"]; c["ecrits"] += r_["tot"]["ecrits"]
                c["reel"] += r_.get("reel", 0); c["si25"] += r_.get("si25", 0)
    # qui a fabriqué quelles vidéos (Après le live → programmer)
    prods = []
    for x in _artifacts(ICI, tok, "production", debut):
        j = _lire(x, tok, "production.json")
        if j:
            prods.append(j)
    for p in prods:
        for r_ in [*(p.get("runs") or []), p.get("run_script") or {}]:
            k = (r_.get("depot", ""), str(r_.get("id", "")))
            if k in runs:
                runs[k]["chaine"] = p.get("chaine")
    for c in runs.values():
        if not c["chaine"]:
            c["chaine"] = "ar" if AR.search(c["workflow"]) else "fr" if FR.search(c["workflow"]) else "les deux"
    mes = [c for c in runs.values() if c["chaine"] in (chaine, "les deux")]
    par = {}
    for c in mes:
        w = par.setdefault(f'{c["workflow"]} ({c["depot"]})' + (" · commun" if c["chaine"] == "les deux" else ""),
                           {"runs": 0, "appels": 0, "lus": 0, "ecrits": 0, "reel": 0.0, "si25": 0.0})
        w["runs"] += 1
        for m in ("appels", "lus", "ecrits", "reel", "si25"):
            w[m] += c[m]
    cout = lambda r_: runs.get((r_.get("depot", ""), str(r_.get("id", ""))), {})
    videos = []
    for p in prods:
        if p.get("chaine") != chaine:
            continue
        s = cout(p.get("run_script") or {})
        d = [cout(r_) for r_ in p.get("runs") or []]
        n = max(1, len(p.get("videos") or []))
        if p.get("replay_id"):
            videos.append({"id": p["replay_id"], "type": "live", "titre": p.get("titre_live") or "", "reel": s.get("reel", 0), "si25": s.get("si25", 0)})
        for v in p.get("videos") or []:
            videos.append({"id": v["id"], "type": v["type"], "titre": v.get("titre", ""),
                           "reel": sum(x.get("reel", 0) for x in d) / n, "si25": sum(x.get("si25", 0) for x in d) / n})
    for v in videos:
        rv = (revenus_videos or {}).get(v["id"], {})
        v["revenus"], v["vues"] = rv.get("estimatedRevenue"), rv.get("views")
        if infos and v["id"] in infos and not v["titre"]:
            v["titre"] = infos[v["id"]]["titre"]
    tot = {m: sum(w[m] for w in par.values()) for m in ("runs", "appels", "lus", "ecrits", "reel", "si25")}
    return {"par_workflow": par, "videos": videos, "total": tot}


def usd(x):
    return "—" if x is None else (f"{x:.4f} $" if 0 < x < 0.01 else f"{x:.2f} $")


def markdown(c, revenus):
    if not c:
        return ["", "## 💶 Coûts de production vs revenus", "", "_Jeton PUBLI_TOKEN absent : coûts non calculés._"]
    t = c["total"]
    L = ["", "## 💶 Coûts de production vs revenus", "",
         f"- Coût IA réel de la période : **{usd(t['reel'])}** ({t['runs']} run(s), {t['appels']} appels IA) — GitHub : 0 $ (dépôts publics)",
         f"- Si Gemini était payant (2.5 Flash) : **{usd(t['si25'])}**"]
    if revenus is not None:
        L.append(f"- Revenus de la période : **{usd(revenus)}** → bilan **{usd(revenus - t['reel'])}** "
                 f"(avec Gemini payant : {usd(revenus - t['si25'])})")
    if c["par_workflow"]:
        L += ["", "| Workflow | Runs | Appels IA | Coût réel | Si Gemini payant |", "|---|---:|---:|---:|---:|"]
        L += [f"| {k} | {w['runs']} | {w['appels']} | {usd(w['reel'])} | {usd(w['si25'])} |"
              for k, w in sorted(c["par_workflow"].items(), key=lambda x: -x[1]["si25"])]
    if c["videos"]:
        L += ["", "| Vidéo | Type | Coût réel | Si Gemini payant | Vues | Revenus |", "|---|---|---:|---:|---:|---:|"]
        L += [f"| {v['titre'][:50].replace('|', '/')} | {v['type']} | {usd(v['reel'])} | {usd(v['si25'])} | {v['vues'] if v['vues'] is not None else '—'} | {usd(v['revenus'])} |"
              for v in c["videos"]]
    return L


def html_(c, revenus, esc):
    if not c:
        return ""
    t = c["total"]
    h = [f"<h2>💶 Coûts de production vs revenus</h2><div class='k'><div><small>Coût IA réel</small><b>{usd(t['reel'])}</b></div>"
         f"<div><small>Si Gemini payant</small><b>{usd(t['si25'])}</b></div>"]
    if revenus is not None:
        h.append(f"<div><small>Revenus</small><b>{usd(revenus)}</b></div><div><small>Bilan</small><b>{usd(revenus - t['reel'])}</b></div>")
    h.append("</div><small>GitHub : 0 $ (dépôts publics).</small>")
    if c["par_workflow"]:
        h.append("<div class='tw'><table><tr><th>Workflow</th><th>Runs</th><th>Coût réel</th><th>Si Gemini payant</th></tr>" + "".join(
            f"<tr><td>{esc(k)}</td><td>{w['runs']}</td><td>{usd(w['reel'])}</td><td>{usd(w['si25'])}</td></tr>"
            for k, w in sorted(c["par_workflow"].items(), key=lambda x: -x[1]["si25"])) + "</table></div>")
    if c["videos"]:
        h.append("<h2>Coût de chaque vidéo / Short vs ce qu'elle a rapporté</h2><div class='tw'><table><tr><th>Vidéo</th><th>Coût</th><th>Si payant</th><th>Vues</th><th>Revenus</th></tr>" + "".join(
            f"<tr><td>{esc(v['titre'][:60])} <small>({v['type']})</small></td><td>{usd(v['reel'])}</td><td>{usd(v['si25'])}</td>"
            f"<td>{v['vues'] if v['vues'] is not None else '—'}</td><td>{usd(v['revenus'])}</td></tr>" for v in c["videos"]) + "</table></div>")
    return "".join(h)
