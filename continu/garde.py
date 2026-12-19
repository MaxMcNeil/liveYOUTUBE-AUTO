#!/usr/bin/env python3
"""Garde du NON EN CONTINU : il ne doit JAMAIS gêner un vrai direct de la chaîne (même clé de flux).

  garde.py avant          → refuse de démarrer si un direct est déjà en cours sur la chaîne (sortie 3)
  garde.py veille ID      → toutes les 60 s : un autre direct démarre, ou un direct programmé commence dans moins
                            de 10 min → arrête la diffusion continue (ffmpeg) pour lui laisser la place.
"""
import json
import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone


def jeton():
    d = urllib.parse.urlencode({k2: os.environ[k1] for k1, k2 in (("GOOGLE_CLIENT_ID", "client_id"),
                                ("GOOGLE_CLIENT_SECRET", "client_secret"), ("GOOGLE_REFRESH_TOKEN", "refresh_token"))}
                               | {"grant_type": "refresh_token"}).encode()
    return json.load(urllib.request.urlopen(urllib.request.Request("https://oauth2.googleapis.com/token", data=d), timeout=20))["access_token"]


def directs(at, statut):
    u = f"https://www.googleapis.com/youtube/v3/liveBroadcasts?part=snippet,status,contentDetails&broadcastStatus={statut}&maxResults=10"
    return json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"Authorization": f"Bearer {at}"}), timeout=20)).get("items", [])


def main():
    if not all(os.getenv(k) for k in ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "GOOGLE_REFRESH_TOKEN")):
        print("::warning::Autorisation Google absente : impossible de vérifier les autres directs.")
        return 0
    mode = sys.argv[1] if len(sys.argv) > 1 else "avant"
    if mode == "avant":
        at = jeton()
        actifs = directs(at, "active")
        # un ancien « 🔴 EN CONTINU » resté allumé (run coupé/annulé : YouTube le garde « en direct » plusieurs minutes)
        # n'est pas un vrai direct : on le clôt proprement et on démarre. Un seul continu peut tourner à la fois.
        for b in [x for x in actifs if x["snippet"]["title"].startswith("🔴 EN CONTINU")]:
            try:
                urllib.request.urlopen(urllib.request.Request(
                    f"https://www.googleapis.com/youtube/v3/liveBroadcasts/transition?broadcastStatus=complete&id={b['id']}&part=status",
                    data=b"", method="POST", headers={"Authorization": f"Bearer {at}"}), timeout=20)
                print(f"Ancien direct continu « {b['snippet']['title']} » resté allumé : clos.")
            except Exception as e:  # noqa: BLE001
                print(f"Ancien direct continu non clos ({e}) : on continue quand même.")
            actifs.remove(b)
        if actifs:
            print(f"::error::Un direct est DÉJÀ en cours sur la chaîne (« {actifs[0]['snippet']['title']} ») : "
                  "le NON EN CONTINU ne démarre pas pour ne pas le couper. Relance-le après ton direct.")
            return 3
        return 0
    nous = sys.argv[2] if len(sys.argv) > 2 else ""
    while True:
        time.sleep(60)
        try:
            at = jeton()
            # les directs « actifs » ne comptent pas : le direct par défaut de la chaîne s'allume tout seul quand notre
            # flux arrive (c'était lui qui coupait tout). Seuls comptent : un direct PROGRAMMÉ qui approche, et notre
            # propre direct clos par YouTube (un autre direct a pris la clé).
            autre = []
            u = f"https://www.googleapis.com/youtube/v3/liveBroadcasts?part=status&id={nous}"
            fini = bool(nous) and all(x["status"]["lifeCycleStatus"] in ("complete", "revoked") for x in json.load(
                urllib.request.urlopen(urllib.request.Request(u, headers={"Authorization": f"Bearer {at}"}), timeout=20)).get("items", [{"status": {"lifeCycleStatus": "complete"}}]))
            if fini:
                print("⏹ Notre direct a été clos sur YouTube (un autre direct a pris la clé de flux) : arrêt.")
                subprocess.run(["pkill", "-INT", "-f", "x11grab"], check=False)
                return 0
            bientot = [b for b in directs(at, "upcoming") if b["id"] != nous and b["snippet"].get("scheduledStartTime")
                       and (datetime.fromisoformat(b["snippet"]["scheduledStartTime"].replace("Z", "+00:00"))
                            - datetime.now(timezone.utc)).total_seconds() < 600
                       # heure DÉJÀ passée = le direct « par défaut » de la chaîne (toujours « à venir »), pas un vrai direct
                       and (datetime.fromisoformat(b["snippet"]["scheduledStartTime"].replace("Z", "+00:00"))
                            - datetime.now(timezone.utc)).total_seconds() > 0]
        except Exception as e:  # noqa: BLE001
            print(f"  veille : lecture impossible ({str(e)[:80]}), on réessaie")
            continue
        if autre or bientot:
            b = (autre or bientot)[0]
            print(f"⏹ Place au vrai direct « {b['snippet']['title']} » : le NON EN CONTINU s'arrête.")
            subprocess.run(["pkill", "-INT", "-f", "x11grab"], check=False)
            return 0


if __name__ == "__main__":
    sys.exit(main())
