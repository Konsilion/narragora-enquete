# Doctrine des deux populations de l'ABox Git

Source de foi : `TBox/Imports/Imports_Locaux/git-crm.ttl` (commentaire de la classe `git:Commit`), `ABox/commits.ttl` et `ABox/individus.ttl` (en-têtes), `Hermes Agent/enquete/tools/recenser-commits.py` et `Hermes Agent/profil-narragora/tools/consigner-cloture-vague.py`. Tout s'y relit avant d'être affirmé — les numéros ci-dessous bougent avec les éditions.

## Deux fichiers, deux populations, aucune fusion

| | `commits.ttl` | `individus.ttl` |
|---|---|---|
| Nature | ABox d'introspection : la trace des gestes | ABox de contenu : les saisies de l'enquête |
| Population | Individus `git:Commit` (un par commit Git), acteurs auteurs (`E39`), vagues (`git:Branch`), merges (`git:Merge`), dépôt (`crmdig:D1`) | Acteurs, places, propositions/tensions (`nar:Proposition`, `E13`), dépôts cités, spans temporels |
| Qui écrit | `recenser-commits.py` (dépôt officiel, mode régénération) et `consigner-cloture-vague.py` (dépôts d'enquête, mode additif strict) | L'enquêteur / profil, additif, jamais amputé (merge = union de graphes) |

- **Aucun triplet ne relie un commit à son contenu** : « c'est Git qui porte l'adresse du contenu, aucun lien axiomatique entre les deux » (git-crm.ttl, classe `git:Commit`). L'articulation est conceptuelle, dans la doctrine, pas dans le graphe.
- Les deux fichiers partagent la base d'IRI `nar:` et les mêmes préfixes : **un seul graphe au chargement** (union de graphes, cf. git-crm.ttl). Union à l'exécution, jamais fusion de fichiers : chacun garde sa population, son vérificateur et sa génération.

## `commits.ttl` du dépôt officiel : le recensement par `recenser-commits.py`

- **Tout `git log --reverse`, sans aucun filtre** : pas de sélection des commits qui touchent l'ABox ou `individus.ttl`. Une prémisse de tri des commits est fausse par construction — le script lit le log entier.
- Par commit : individu `git:Commit` (IRI `commit` + 12 premiers caractères du hash), `git:hash` (SHA-1 complet), `crm:P3_has_note` (message), `git:auteur` → `E39_Actor`, `git:le` → `E52_Time-Span` (P82a/P82b = date du commit), `git:dansDepot` → dépôt `crmdig:D1_Digital_Object`.
- Idempotent : IRI stable dérivée du hash, un re-run ne duplique rien.
- Garde anti-écrasement : le script refuse de régénérer un fichier contenant des blocs « VAGUE », `git:Branch`, `git:Merge` ou rattachements `P9i` — jamais contourner la garde à la main, régénérer ailleurs puis réutiliser l'outillage de clôture.

## `commits.ttl` des dépôts d'enquête : la clôture par `consigner-cloture-vague.py`

- Lancé à la clôture d'une vague, quand `verifier-individus.py` est au vert ; **mode additif strict** (append, jamais de réécriture), re-parse rdflib du fichier complet après append.
- Consigne : un individu `git:Branch` (la vague, E4_Period), les commits propres à la vague (`merge^1..merge^2` si fusionnée, sinon `merge-base..vague`) — le travail interne de groupe n'est pas enregistré —, un `git:Merge` si la vague est fusionnée (`P134_continued` vers le sommet de vague), et le rattachement `crm:P9i_forms_part_of` de chaque commit à sa vague.
- Un commit déjà recensé par `recenser-commits.py` ne reçoit **que** le rattachement ; les IRIs sont partagées entre les deux scripts (idempotence), elles vivent dans le module partagé `profil-narragora/tools/abox_git.py`.
- Le régime de chaque script suit le dépôt : le dépôt officiel (histoire linéaire, pas de vagues) est le terrain de `recenser-commits.py` ; les dépôts d'enquête (histoire en vagues) celui de `consigner-cloture-vague.py`, qui écarte structurellement `recenser-commits.py` dès la première clôture.
