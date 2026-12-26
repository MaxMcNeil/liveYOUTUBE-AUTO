"""À lancer UNE FOIS dans Termux : transforme le jeton Meta de l'Explorateur (valable 1 h) en jeton de PAGE qui
n'expire pas, trouve ta page Facebook et ton compte Instagram, et range les 3 secrets dans liveYOUTUBE-AUTO
(FB_PAGE_ID, FB_PAGE_TOKEN, IG_USER_ID) avec gh. Rien n'est affiché ni envoyé ailleurs que chez Meta et GitHub."""
import getpass
import json
import subprocess
import sys
import urllib.parse
import urllib.request

API = "https://graph.facebook.com/v23.0"
DEPOT = "MaxMcNeil/liveYOUTUBE-AUTO"


def get(chemin, **p):
    url = f"{API}/{chemin}?{urllib.parse.urlencode(p)}"
    try:
        with urllib.request.urlopen(url, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        msg = json.load(e).get("error", {}).get("message", str(e))
        sys.exit(f"❌ Meta refuse : {msg}")


print("\n=== Jeton Meta pour Facebook + Instagram (Le Journal du NON) ===\n")
app = input("ID de l'app Meta (Paramètres → De base) : ").strip()
secret = getpass.getpass("Clé secrète de l'app (invisible quand tu colles) : ").strip()
court = getpass.getpass("Jeton de l'Explorateur de l'API Graph (invisible) : ").strip()

long = get("oauth/access_token", grant_type="fb_exchange_token", client_id=app, client_secret=secret,
           fb_exchange_token=court)["access_token"]
pages = get("me/accounts", access_token=long, fields="id,name,access_token,instagram_business_account{id,username}",
            limit=100).get("data", [])
if not pages:
    sys.exit("❌ Aucune page trouvée : dans l'Explorateur, coche bien ta page Facebook en générant le jeton.")
page = next((p for p in pages if "journal du non" in p["name"].lower()), None)
if not page:
    for i, p in enumerate(pages, 1):
        print(f"  {i}. {p['name']} ({p['id']})")
    page = pages[int(input("Numéro de la page du Journal du NON : ")) - 1]
ig = page.get("instagram_business_account") or {}
if not ig.get("id"):
    sys.exit(f"❌ La page « {page['name']} » n'a pas de compte Instagram professionnel relié : Instagram → Paramètres → "
             "Type de compte → Professionnel, puis relie-le à la page (Espace Comptes Meta), et recommence.")
dbg = get("debug_token", input_token=page["access_token"], access_token=f"{app}|{secret}").get("data", {})
print(f"\n✓ Page : {page['name']} ({page['id']})")
print(f"✓ Instagram : @{ig.get('username')} ({ig['id']})")
print("✓ Jeton de page : " + ("n'expire jamais" if not dbg.get("expires_at") else "expire — refais la manip dans 60 jours"))
manque = {"pages_manage_posts", "instagram_content_publish"} - set(dbg.get("scopes", []))
if manque:
    sys.exit(f"❌ Autorisations manquantes dans le jeton : {', '.join(sorted(manque))} — ajoute-les dans l'Explorateur et recommence.")
for nom, val in (("FB_PAGE_ID", page["id"]), ("FB_PAGE_TOKEN", page["access_token"]), ("IG_USER_ID", ig["id"])):
    subprocess.run(["gh", "secret", "set", nom, "-R", DEPOT, "-b", val], check=True)
print(f"\n✅ Secrets rangés dans {DEPOT}. Dernière étape : lance « Réseaux sociaux — installer le relais » (une seule fois).")
