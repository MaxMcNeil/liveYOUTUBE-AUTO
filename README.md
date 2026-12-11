# Livestream YouTube autonome — @LejournalduNON
**__Prerecorded_lives tte descrptn remplie en cas d' vidéo release 
**__youtube_description.txt juste pour les live des 3 link
Diffusion 100% automatisée sur GitHub Actions, sans serveur/VPS à gérer.

## Deux workflows
Les 3 releases au total, chacune isolée à un seul workflow :

Release (tag)	Utilisée par	Contenu
prerecorded-lives	Prerecorded_Live_Now uniquement	Vidéos à enchaîner
music	Manual one-off live uniquement	Musique de fond (boucle, 30%)
voice	Manual one-off live uniquement	Voix (une fois chacune, volume original)

### 1. Live manuel ponctuel (`manual-one-off-live.yml`)

Rotation en boucle de 3 sites web (dls-monitor, FranceLiveNews,
slideshow — durée par site réglable dans `config.json`, 3 min chacun
par défaut), diffusée en format vertical (1080×1920).

Déclenchement uniquement manuel : Actions → **"Manual one-off live"**
→ **Run workflow**. Pour arrêter avant la fin, annuler le run en
cours (bouton **Cancel workflow**) — le script nettoie proprement à
l'arrêt et YouTube clôture le broadcast automatiquement.

Durée max ~5h50 (limite dure GitHub Actions : 6h par run, pas de vrai
"illimité" possible sur des runners hébergés).

**Playlist audio de fond** (musique + voix), mixée avec le son du
site affiché : voir la section [Playlist audio](#playlist-audio-musique--voix)
plus bas.

### 2. Vidéos préenregistrées à la demande (`prerecorded-live-now.yml`)

Diffuse en direct, à l'instant où vous lancez le workflow, une ou
plusieurs vidéos hébergées dans une **GitHub Release** taguée
`prerecorded-lives` (voir `Prerecorded_lives/README.md` pour la
procédure d'upload — les gros fichiers ne passent pas par git).

- Vidéos enchaînées par ordre alphabétique, sans coupure ni transition
- Aucune boucle : chaque vidéo n'est jouée qu'une fois, arrêt
  automatique à la fin
- Formats/résolutions mélangés uniformisés automatiquement en 1080×1920
- Titre/description personnalisables via `Prerecorded_lives/input_METADATA.txt`
  (laissé vide → défauts YouTube conservés)

**Nouveaux champs (facultatifs — sans y toucher, tout marche comme avant)** :
- `source` : la release `prerecorded-lives` de ce dépôt, **ou** le dernier résultat du workflow « Faceless live arabic »
  de Push-overlay (tu regardes d'abord la vidéo là-bas, puis tu lances le direct ici).
- `chaine` : `fr` (Le Journal du NON) ou `ar` (Gulf think-tank). La chaîne arabe utilise ses propres secrets :
  `YOUTUBE_STREAM_KEY_AR` (obligatoire), et pour le titre automatique `GOOGLE_REFRESH_TOKEN_AR` + `YOUTUBE_STREAM_ID_AR`
  + `Prerecorded_lives/input_METADATA_ar.txt`. Jamais de repli de l'arabe vers les identifiants français.
- Le format du direct (vertical / horizontal) suit celui de la première vidéo.
- **Titre et description automatiques** : avec la source Faceless, la fiche écrite par ce workflow (titre, description,
  tags séparés par des virgules, hashtags) est posée telle quelle sur le direct. Pour la chaîne arabe il faut l'avoir
  autorisée une fois : workflow « Autorisation Google (une seule fois) » avec `chaine = ar` (secret
  `GOOGLE_REFRESH_TOKEN_AR`). Avant de diffuser, le workflow vérifie que la clé de flux appartient bien à la chaîne
  autorisée : jamais un titre sur une chaîne et la vidéo sur une autre.

Déclenchement uniquement manuel : Actions → **"Prerecorded_Live_Now"**
→ **Run workflow**.

**Résultat Faceless** : le direct diffuse toujours la version **verticale** (l'horizontale sert à la première YouTube).

**Maintenant ou programmé** (champ `quand`) :
- `maintenant` (défaut) : comme avant.
- une date et une heure, dans **ton heure locale** : `15/11 21h30`, `demain 21h`, `2026-11-15 21:30`. L'annonce du direct (compte à rebours,
  titre, description) apparaît tout de suite sur la chaîne ; les vidéos sont mises de côté dans la release
  `programme-fr` / `programme-ar` (un nouveau montage Faceless ne les change pas) ; le direct part à l'heure dite.
  Entre 5 min et 30 jours à l'avance. Une nouvelle programmation sur la même chaîne remplace la précédente.
- `annuler` : supprime le direct programmé de la chaîne choisie (annonce comprise).
Un direct « maintenant » lancé avant un direct programmé ne le supprime pas : l'annonce reste, et le direct programmé
part à son heure. L'attente passe par des relais de 5 h 30 (limite GitHub de 6 h par tâche) : seul ce workflow se
relance lui-même, pour son direct programmé — aucune autre exécution automatique.

## Playlist audio (musique + voix)

Concerne uniquement **"Manual one-off live"** (pas les vidéos
préenregistrées). Deux **Releases GitHub** du dépôt, taguées
exactement `music` et `voice`, avec vos fichiers audio en pièces
jointes.

- **`music`** : jouée en boucle, un morceau à la fois, **volume 30 %**.
- **`voice`** : chaque fichier joué **une seule fois**, jamais en
  boucle, **volume d'origine** (aucune modification).

Ordre de lecture : voix 1 → musique 1 → voix 2 → musique 2 → ... →
dernière voix, puis boucle musique seule jusqu'à la fin du live.
Le tri au sein de chaque release se fait par ordre alphabétique des
noms de fichiers (`01-...`, `02-...` pour maîtriser l'ordre).

Mixée automatiquement avec le son du site affiché (bips, alertes) via
un sink PulseAudio partagé. Aucun secret à créer : le token GitHub
nécessaire (`GITHUB_TOKEN`) est fourni automatiquement par Actions.

Si aucune des deux releases n'existe (ou est vide), le live démarre
normalement, simplement sans musique/voix de fond.

## 🔴 Après le live (`apres-live.yml`) — déclenché par l'app Prompteur, jamais par horaire

8 min après la ligne CLÔTURE de ton prompteur, l'app lance **Après le live** :
1. attend la fin réelle du direct (détection de fin), récupère le replay (YouTube bloque GitHub : il passe par ton
   Drive `lives-obs` via Termux) et lance **Video to Shorts** (Push-overlay) ;
2. une fois les Shorts rendus (release `out-chaine-live-<id>` de Push-overlay), **programme** les Shorts sur la bonne
   chaîne, avec titre, description (tags dedans), hashtags, catégorie et miniature ;
3. les reportages 📼 d'un live FR partent au fond vert (« plateau horizontal ») → Montage LV final → **Publication
   automatique** ci-dessous (Première).

### Créneaux des Shorts (heure de Paris)
**Le Journal du NON** : **1 Short par jour**, au créneau top **du jour** (public 40 ans +, mobile) — midi en semaine
(pause déjeuner), 09:30 le week-end. Jamais à moins de 2 h, jamais sur un créneau déjà pris (décalé de 30 min).
Un Short et une Première peuvent sortir le même jour.

| Lun | Mar | Mer | Jeu | Ven | Sam | Dim |
|---|---|---|---|---|---|---|
| 12:00 | 12:00 | 12:00 | 12:00 | 12:00 | 09:30 | 09:30 |

À changer sans toucher au code : variable `CRENEAUX_SHORTS_FR` = 7 heures du lundi au dimanche, ex.
`gh variable set CRENEAUX_SHORTS_FR -b "12:00,12:00,12:00,12:00,12:00,09:30,09:30" -R MaxMcNeil/liveYOUTUBE-AUTO`.
**Gulf Think-Tank** : 2 Shorts par jour (`HEURE_SHORTS_AR`, puis `HEURE_SHORTS_2`, défaut 13:00 et 22:00 heure de Riyad) ;
`SHORTS_PAR_JOUR` force un autre nombre.

## 🎬 Publication automatique (`video-programmee.yml`) — Première horizontale ≤ 48 h

Déclenchée par Montage LV final (et Faceless) à la fin d'un montage, avec le **nom exact de sa release** (jamais la
vidéo d'un autre montage, même si deux finissent en même temps) :
- **Première horizontale** au meilleur créneau des 48 h : d'abord mercredi / jeudi / dimanche, puis mardi / vendredi,
  puis samedi, lundi en dernier ; à jour égal, celui où ton public regarde le plus (tableau de bord). **Jamais deux
  Premières le même jour** (une autre vidéo longue déjà programmée ce jour-là → jour suivant) ; jamais à moins de 90 min.
- **Direct vertical immédiat** si le montage a aussi une version verticale (anti-doublon, attend la fin d'un direct en cours).
- Titre, description avec tags, hashtags, miniature, catégorie : **Le Journal du NON = Actualités et politique (25)**,
  **Gulf Think-Tank = People & Blogs (22)**. Le mot « première » n'est jamais écrit sur une miniature.
- **Lien vers les Shorts** : l'API YouTube ne permet pas de régler la « vidéo associée » d'un Short. Quand la Première
  vient d'un reportage de live, `▶ Vidéo complète : <lien>` est ajouté **en tête de la description** des Shorts du même
  sujet (repérés grâce à `reportages.json`, `publication.json` et `programme.json` de la release Push-overlay).

| Première (Paris) | Lun | Mar | Mer | Jeu | Ven | Sam | Dim |
|---|---|---|---|---|---|---|---|
| heure | 20:30 (à éviter) | 20:30 | 20:30 | 20:30 | 20:30 | 10:30 | 13:30 |

Pourquoi : en semaine, après le dîner et le JT, devant la TV (dans tes barres foncées 18-21 h de YouTube Studio) ;
samedi matin (jamais le samedi soir) ; dimanche 30 min avant ton pic 14-16 h. À changer : variable
`CRENEAUX_PREMIERE_FR` (7 heures du lundi au dimanche). Gulf Think-Tank garde une heure unique (`HEURE_VIDEO_AR`).

## Secrets requis (Settings > Secrets and variables > Actions)

| Secret | Description |
|---|---|
| `YOUTUBE_STREAM_KEY` | Clé de stream, YouTube Studio > Diffuser en direct |
| `YOUTUBE_STREAM_ID` | ID du flux persistant correspondant à cette clé (voir `list_streams.js` ci-dessous pour le retrouver) |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` | Identifiants OAuth (Google Cloud Console, type "Desktop app") |
| `GOOGLE_REFRESH_TOKEN` | Généré une seule fois via le workflow `google-auth-exchange.yml` |
| `PUBLI_TOKEN` | (dans Montage LV final et Push-overlay) jeton GitHub pour déclencher les workflows en chaîne : `gh auth token \| gh secret set PUBLI_TOKEN -R MaxMcNeil/<dépôt>` |
| `GH_PAT` | Fine-grained token (permission Secrets: Read/write) — seulement pour que `google-auth-exchange.yml` puisse enregistrer `GOOGLE_REFRESH_TOKEN` lui-même |

## Autorisation Google (une seule fois)

1. Google Cloud Console → activer **YouTube Data API v3**, créer un
   identifiant OAuth **Desktop app** → `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET`
2. **Écran de consentement OAuth** → **Publish app** (évite l'expiration
   du token au bout de 7 jours en statut "Testing")
3. Construire l'URL :
   ```
   https://accounts.google.com/o/oauth2/v2/auth?client_id=VOTRE_CLIENT_ID&redirect_uri=http://localhost:53682/oauth2callback&response_type=code&scope=https://www.googleapis.com/auth/youtube%20https://www.googleapis.com/auth/yt-analytics.readonly&access_type=offline&prompt=consent
   ```
4. Ouvrir sur votre téléphone, autoriser, copier le `code=` dans la
   barre d'adresse (la redirection échoue à charger, c'est normal)
5. Actions → **"Autorisation Google (une seule fois)"** → coller le code

Le refresh token obtenu est permanent et s'enregistre automatiquement
comme secret — cette étape ne se refait plus jamais.

## Tableau de bord YouTube (statistiques, sans IA)

Workflow **« Tableau de bord YouTube »** : vues, heures regardées, abonnés gagnés/perdus par vidéo, rétention (la minute où
les gens partent), sources du public, et des constats chiffrés. Aucune IA, aucun quota Gemini/Groq.

Une seule fois, pour qu'il puisse LIRE les statistiques :
1. Google Cloud Console (même projet que pour le direct) → API et services → Bibliothèque → **YouTube Analytics API** → Activer.
2. Refaire l'autorisation avec le lien de la section ci-dessus (il contient maintenant `yt-analytics.readonly` en plus de
   `youtube` : le direct continue de marcher), puis Actions → « Autorisation Google (une seule fois) » → coller le code.
   Pour la chaîne arabe : même chose en choisissant la chaîne Gulf think-tank sur l'écran Google, et « ar » dans le workflow.
   Chaîne MONÉTISÉE (revenus, RPM par pays, vidéos qui rapportent) : ajouter `%20https://www.googleapis.com/auth/yt-analytics-monetary.readonly`
   à la fin du scope du lien. Sans ce droit, le tableau marche quand même, sans la partie revenus.

Résultat : dans le run (Summary) et dans Releases → `tableau-de-bord-fr` (ou `-ar`) → `tableau.html`.

## Outil de diagnostic — retrouver le bon YOUTUBE_STREAM_ID

Si le titre/description ne s'appliquent pas (erreur "Stream not found"
dans les logs), le secret `YOUTUBE_STREAM_ID` ne correspond pas à
`YOUTUBE_STREAM_KEY`. Pour le retrouver :

Actions → **"Debug_List_YouTube_Streams"** → **Run workflow** → les
logs listent tous vos flux avec leur ID et leur clé — comparez la clé
affichée dans YouTube Studio pour identifier le bon ID.

## Fichiers du projet

- `orchestrator.js` — pilote la rotation des 3 sites (live manuel)
- `stream_session.sh` — capture d'écran + ffmpeg (live manuel)
- `audio_playlist.sh` — playlist musique/voix de fond (live manuel)
- `push_prerecorded.sh` — enchaîne et diffuse les vidéos préenregistrées
- `create_broadcast_now.js` — titre/description datés (live manuel)
- `create_broadcast_custom.js` — titre/description depuis `input_METADATA.txt` (mode vidéos)
- `list_streams.js` — diagnostic `YOUTUBE_STREAM_ID`
- `config.json` — timing de rotation des sites (live manuel)
- `youtube_description.txt` — texte de description (live manuel)
- `Prerecorded_lives/` — dossier d'accueil du fichier de métadonnées (les vidéos vont en Release, pas ici)

## Notes

- Dépôt public → minutes GitHub Actions illimitées, y compris pour
  des vidéos longues.
- Le direct pousse les vidéos en temps réel (pas plus vite) : une
  vidéo de 1h consomme 1h d'exécution du workflow.
- Limite dure GitHub Actions : 6h max par run.
