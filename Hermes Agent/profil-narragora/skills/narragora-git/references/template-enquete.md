# Généraliser un artefact d'enquête vers le template

Le template des enquêtes (`~/.narragora/narragora-enquete/`) naît de la généralisation d'artefacts réels d'enquêtes vivantes. Ce fichier porte les règles de généralisation et le gestuel de lecture Zotero.

## Règles de généralisation

- Partir de l'artefact réel, jamais d'une restitution de mémoire : la structure de la vague 1 d'une enquête se lit dans sa bibliothèque Zotero, les notes modèles compris, avant d'écrire le moindre fichier du template.
- Neutraliser les noms propres et le contexte d'enquête (noms de territoires, d'organismes, de personnes) : le gabarit doit être indépendant de toute enquête. Un titre qui nomme l'enquête se renomme vers l'équivalent générique, le renommage se signale au professionnel dans le compte rendu.
- Corriger une coquille du modèle réel en la signalant, pas en la recopiant pour « fidélité ».
- Conserver par contre les identifiants techniques tels quels (noms de collections avec leur orthographe d'origine), la cohérence avec les skills et la documentation prime sur l'harmonisation typographique.
- Les placeholders se marquent en italique dans les notes modèles, chaque placeholder dit ce qu'il attend, pas un champ vide.
- Un gabarit de structure Zotero se décrit en Markdown dans le template (structure, notes modèles en blocs `html`), pas en fichiers séparés par note : la bibliothèque est la copie exécutoire, le dépôt porte la référence.
- Le dossier template du lien Zotero (`Bases de connaissance/Bibliotheque/`) porte la logique et le gabarit seuls, jamais d'information d'état de la bibliothèque : ni racine « en cours » ni « terminées », ni note de racine, ni corpus. L'état vit dans le Zotero de l'enquête, le template n'est pas une bibliothèque — l'ouvrir par une phrase « un template, rien de plus » qui borne sa portée.
- Une structure de collections annoncée par le professionnel se vérifie par l'API AVANT de figer le gabarit — le parentage renvoyé par l'API (`data.parentCollection`) fait foi sur l'arborescence, pas le récit : une inversion parent/enfant dans la description orale s'y voit immédiatement et évite de figer un gabarit faux. La bibliothèque peut aussi diverger de ce que le professionnel décrit (collection de travail encore là, item rattaché ailleurs) — relire l'arbre réel complet (items et pièces jointes compris, pas seulement les collections) et faire valider la structure figée par le professionnel avant d'écrire le gabarit.

## Lire la bibliothèque Zotero d'une enquête

Les clés vivent pour partie dans le `.env` du profil (`~/.hermes/profiles/narragora/.env`), clé `ZOTERO_API_KEY`, et pour l'identifiant de groupe dans le `.env` du `Bibliotheque/RAG/` du dépôt d'enquête, clé `ZOTERO_GROUP_ID`. Les lire en silence, ne jamais afficher leur valeur ni les écrire dans un fichier du dépôt.

Gestuel :
1. `GET /groups/<id>/collections?limit=100` — l'arbre complet des collections, `data.parentCollection` donne l'arborescence, `data.name` le nom, `meta.numItems` le remplissage.
2. `GET /groups/<id>/collections/<key>/items` — les items d'une collection, filtrer `data.deleted`.
3. `GET /groups/<id>/items/<key>` — le détail d'une note, son contenu HTML vit dans `data.note`.
4. `GET /groups/<id>/items/<key>/children` — les notes enfants et pièces jointes d'un item.

En-têtes requis : `Zotero-API-Key` et `Zotero-API-Version: 3`. Toute écriture par l'API est un acte d'enquête, pas de template : la lecture seule suffit à la généralisation, une écriture dans la bibliothèque d'une enquête depuis le dépôt officiel ne se fait jamais.

## Intégrer la doctrine dans la même passe

Un chantier de généralisation ne s'arrête pas au template : la doctrine portée par le nouveau dossier s'intègre à la documentation officielle et aux skills sources dans la même passe, sous peine de dire deux choses différentes. Les cibles types : la page du service dans `docs/pages/ressources/services-en-ligne/`, la page d'initialisation du profil (`enquete-initialisation.md`, qui liste les dossiers propres au dispositif), l'encadré doctrine de `logique-systeme.md`, le tutoriel (`index.md`, le mécanisme touché), le tableau des dépôts de `forge-git.md`, et les skills sources de la distribution sous `Hermes Agent/profil-narragora/skills/` (celles qui consomment le gabarit : stratégie, conduite de vague). Après édition, un build strict complet depuis `Documentation/` fait foi — un build anormalement rapide après purge se vérifie par `grep` du HTML servi (`site/...`) sur une phrase nouvelle, l'absence de la phrase dans le HTML servi signifie un build incrémental trompeur.

## Périmètre

Le template vit dans son clone permanent, les dépôts des enquêtes sous `~/.narragora/` ne se modifient jamais — ils servent de source de lecture, pas d'écriture. Le build strict s'applique au scaffold « Documentation/ » du template, le build du dispositif reste propre au dépôt Narragora.