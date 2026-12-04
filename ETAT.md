# État — liveYOUTUBE-AUTO

Ce qui bloque, pourquoi, quand ça se débloque et quoi faire.

<!-- workflows:start -->
## Workflows

_Vérifié le 04/12/2026 à 19:30 (heure italienne), automatiquement à la fin de chacun de tes lancements (aucune exécution planifiée)._

- ❌ **Après le live (Shorts + reportages programmés)** : dernier lancement en échec (03/12 à 10:11, failure) · [voir](https://github.com/MaxMcNeil/liveYOUTUBE-AUTO/actions/runs/47073491331)
- ℹ️ **Debug_List_YouTube_Streams** : jamais lancé (ou en cours)
- ✅ **diag artifacts (TEMPORAIRE, branche)** : dernier lancement réussi (04/12 à 08:00) · [voir](https://github.com/MaxMcNeil/liveYOUTUBE-AUTO/actions/runs/47285688156)
- ✅ **diag audit (TEMPORAIRE, branche)** : dernier lancement réussi (03/12 à 10:38) · [voir](https://github.com/MaxMcNeil/liveYOUTUBE-AUTO/actions/runs/47077264564)
- ✅ **diag-client (branche d'essai, jamais sur main)** : dernier lancement réussi (02/12 à 11:01) · [voir](https://github.com/MaxMcNeil/liveYOUTUBE-AUTO/actions/runs/46855561683)
- ✅ **diag publi (TEMPORAIRE, branche)** : dernier lancement réussi (03/12 à 10:26) · [voir](https://github.com/MaxMcNeil/liveYOUTUBE-AUTO/actions/runs/47075987953)
- ✅ **Générer la voix clonée (texte long)** : dernier lancement réussi (13/10 à 19:14) · [voir](https://github.com/MaxMcNeil/liveYOUTUBE-AUTO/actions/runs/38432661279)
- ✅ **Autorisation Google (une seule fois)** : dernier lancement réussi (02/12 à 17:45) · [voir](https://github.com/MaxMcNeil/liveYOUTUBE-AUTO/actions/runs/46928358565)
- ℹ️ **Live — Face Cam Cloné (diffusion YouTube réelle)** : jamais lancé (ou en cours)
- ℹ️ **Manual one-off live** : dernier lancement annulé (29/11 à 13:25) — à la main ou remplacé par un plus récent ; dernier succès le 25/09 à 20:46 · [voir](https://github.com/MaxMcNeil/liveYOUTUBE-AUTO/actions/runs/46262112557)
- ℹ️ **Prerecorded_Live_Now** : dernier lancement annulé (04/12 à 19:30) — à la main ou remplacé par un plus récent ; dernier succès le 01/12 à 12:43 · [voir](https://github.com/MaxMcNeil/liveYOUTUBE-AUTO/actions/runs/47339070020)
- ✅ **Tableau de bord YouTube** : dernier lancement réussi (04/12 à 07:59) · [voir](https://github.com/MaxMcNeil/liveYOUTUBE-AUTO/actions/runs/47285573022)
- ❌ **Test — Live Face Cam Cloné (aperçu, pas de diffusion)** : dernier lancement en échec (23/10 à 15:14, failure), 2 échecs d'affilée — dernier succès le 13/10 à 13:27 · [voir](https://github.com/MaxMcNeil/liveYOUTUBE-AUTO/actions/runs/39959376355)
  - **Cause** : erreur dans le programme (pas un problème de quota ni de clé) (étape « render_preview → Construit content.json (fiches synchronisées sur le vrai minutage) »)
  - **Quoi faire** : à corriger dans le code : transmets la ligne d'erreur ci-dessous
  - Message : `ERREUR : certaines ancres n'ont pas pu être localisées dans le minutage :`

<!-- workflows:end -->
