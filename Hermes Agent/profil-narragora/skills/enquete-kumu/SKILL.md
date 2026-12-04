---
name: enquete-kumu
description: "Use when peupler, vérifier ou visualiser le graphe Kumu."
---

# Piloter Kumu

Skill du domaine graphe du profil. Elle porte le cycle complet du graphe, du peuplement par le script au raccordement de la narration après le passage dans Kumu.

## Le peuplement

Le peuplement est lancé une fois la narration complète : **toutes** les narratives rédigées et relues par l'enquêteur. Le peuplement part des assertions que **les narratives citent**, et d'elles seules : l'ensemble se lit dans les chips des notes narratives — le registre CSL de chaque note —, jamais dans la totalité de la collection `Assertions`. Une assertion extraite que le récit n'utilise pas reste une réserve d'extraction dans la collection et n'entre pas dans le graphe ; c'est une règle, pas un choix de session. Ces assertions citées se lisent par leur cache : `assertion.py extraction` reconstruit `assertion.json` depuis Zotero, filtré sur l'ensemble cité — le JSON est un cache de lecture, jamais la source. La garde est dans le script : `individu.py extraction` exige `--narratif` (la clé de l'item « Narration vague N - v1 »), joint les chips des notes au registre de la vague (`--registre`), et **refuse** en code 2 — aucun appel au modèle, aucune écriture, `--dry-run` inclus — un cache qui contient une assertion non citée ou à qui il manque une citée. Chaque assertion porte son inscription (le slug de la pièce `.md`, résolu en clé Zotero) et ses `chunk_keys` ; les notes narratives gardent leurs chips de citation natives **telles quelles** — des chips vers les items Assertion, jamais vers un chunk ni une inscription —, le fichier n'est jamais modifié. Le gestuel des chips vit dans la skill Conduire la vague, référence `Hermes Agent/profil-narragora/skills/enquete-vague/references/citations-narration.md`.

L'appel reçoit en outre `--chunk-json chunk.json` : le cache des chunks Zotero de la vague — lui aussi cache de lecture, produit par `chunk.py` (localisation, extraction) à la création des chunks et sauvegardé par la vague (gestuel : `Hermes Agent/profil-narragora/skills/enquete-vague/references/chunks-narration.md`). Sans lui, le peuplement s'exécute sans raccord : le registre reste vide et la validation « sans chunk, pas de proposition sourcée » est sautée.

Avec un registre, le raccord Zotero-ABox est un miroir complet : toute inscription et tout chunk du registre vivent dans l'ABox.

- Par chunk : un `:TextChunk` (label « Chunk N — titre de l'inscription »), la citation exacte en `crm:P190_has_symbolic_content`, la localisation en `crm:P3_has_note`, `crm:P106i_forms_part_of` vers l'inscription, `crm:P48_has_preferred_identifier` vers son identifiant. L'identité du TextChunk vit par la **clé Zotero** du chunk — la citation est le contenu, pas la clé.
- Par item Zotero peuplé (inscription ou chunk) : un nœud `crm:E42_Identifier` portant l'URI Zotero de l'item (`http://zotero.org/groups/<GID>/items/<CLÉ>`). Les nœuds E42 ne sont pas exportés vers Kumu (plomberie).
- Les propositions portent `:hasChunk` en sus de `:hasSource`.
- Plus aucun TextChunk « Narration source » (le texte de la narration de l'ancien peuplement) : plus aucun lien direct individu-chunk, le raccord passe par les propositions (`:hasChunk`).
- Les tags Zotero du corpus final restent hors ABox : ils servent l'affichage dans Zotero, le peuplement ne les lit pas.

Une proposition sans chunk, ou de clé hors registre, est **rejetée** (doctrine : sans chunk, pas de proposition sourcée). Pour que le rapprochement par titre tienne, le message au modèle reçoit en tête la table `[[CHUNK:CLÉ]]` → titre exact de l'inscription. Le raccord est vérifié par le contrôle iv de `verifier-individus.py` (section [Surveillance](#la-surveillance-de-la-coherence) ci-dessous).

Le peuplement (le modèle du poste et son effort de raisonnement, réglés dans le bloc `outils-abox` de `narragora-config.yaml`, lus à l'exécution par `individu.py`, porté par la sous-commande `extraction`) propose des entités et relations (acteurs, événements, participations, inscriptions, positions...). Chaque acteur reçoit un **typage fin** du peuplement : personne physique (`crm:E21_Person`) ou organisation (`crm:E74_Group`, tout collectif : collectivité, société, syndicat, association, instance, agence) — les deux sous-classes de `crm:E39_Actor` du CIDOC-CRM, exportés vers Kumu comme « Personne » et « Organisation ». Les acteurs des vagues antérieures au typage fin restent `crm:E39_Actor` (exportés « Personne »), leur correction suit le canal ordinaire (saisie dans Kumu puis mise à jour depuis l'export). Les résultats sont stockés à **deux endroits** : `ABox/individus.ttl` (écriture **strictement additive**, aucune modification ni suppression de l'existant) et `import-kumu.xlsx`, **dérivé** d'`individus.ttl` par `individu.py kumu export` (équivalence exacte, format d'import Kumu, feuilles `Elements` et `Connections`). Le script est porté par la documentation, il vit dans le clone d'installation du poste (`~/.narragora/narragora/"Hermes Agent/profil-narragora/tools/"`), comme les autres outils de vague. Les deux pièces jointes sont déposées dans la sous-collection « 1 - Avant Kumu » de la collection « 3 - Narration & Graphe » du dossier de la vague, pas attachées à l'item « Narration vague N - v1 ». Le fichier n'est validé qu'après la relecture de l'enquêteur.

Le gestuel des options utiles à la conduite de l'enquête (sections, gleaning, cache de l'appel, re-run sans repayer) vit dans [references/gestuel-peuplement.md](references/gestuel-peuplement.md). Les homonymes ne peuplent plus en double : la fusion et le rapprochement inter-vagues y sont décrits en gestuel, le détail mécanique vit dans la docstring du script.

Chaque assertion renvoie à ses chunks d'inscription — les chips de sa note enfant —, c'est la grille de peuplement, dépouiller (chaque mention typée correctement), ancrer (chaque proposition rattachée à un événement), proposer (chaque affirmation décomposée, sourcée, reliée à son acte de signature E13), situer (chaque événement rattaché au récit de l'enquête). Le détail de la grille vit dans la documentation Narragora, section Tutoriel, page Peupler l'ontologie.

L'export porte un douzième type « **Narragora** », l'ossature de la vague : la période `nar:vague<N>` et les rôles réifiés `nar:role-*` — la machinerie de l'enquête, pas des entités du terrain. Dans Kumu, décocher « Narragora » dans le filtre Type masque ces nœuds et leurs connexions : le graphe montre alors les liens propres des entités entre elles, hors de l'agrégation artificielle de l'enquête. Un `E4_Period` ou un `:Role` authentique (période historique, rôle saisi à la main) garde son type plein. La taille des entités suit la métrique « degree », en paliers pseudo-logarithmiques (gabarit de vue) : la relancer après chaque import, et après avoir masqué « Narragora » — la métrique ignore les éléments filtrés (guide Metrics de docs.kumu.io), les tailles reflètent alors les seuls liens du terrain.

## Le passage dans Kumu

1. L'agent accompagne l'upload d'`import-kumu.xlsx` dans kumu.io, jusqu'à la carte affichée.
2. L'enquêteur travaille dans Kumu : saisies et corrections manuelles, interprétation du graphe.
3. À son retour, l'enquêteur fournit `export-kumu.xlsx`.
4. L'agent met à jour `individus.ttl` en fonction des **différences entre `import-kumu.xlsx` et `export-kumu.xlsx`**. Le peuplement reste additif : une entité ou une relation présente avant le passage dans Kumu ne peut en être supprimée ni modifiée. Une correction remplace un triplet fautif signalé, elle ne retire pas du correct.

La saisie et la correction manuelles s'appuient sur le template d'import (xlsx à menus déroulants, porté par le clone d'installation du poste, `~/.narragora/narragora/"Hermes Agent/profil-narragora/kumu/"`). Les choix possibles y sont contraints par des listes issues du thésaurus, et chaque colonne correspond à un équivalent dans `individus.ttl` (Label = `rdfs:label`, Type = classe mappée, Source = ID de vague). Le fichier d'import propre à une vague est issu de ce template.

## La surveillance de la cohérence

Après la mise à jour d'`individus.ttl`, l'agent lance le script `verifier-individus.py` (raisonneur HermiT sur le pont ontologique complet), sans choix ni configuration de la part de l'enquêteur. Cinq contrôles :

1. La compatibilité avec le pont (raisonneur).
2. Le caractère strictement additif (aucun individu ni triplet existant modifié ou retiré).
3. Les informations minimales du template d'import Kumu (label, type, description, source) et l'ID de vague renseigné sur chaque nouvelle entrée.
4. Le **raccord Zotero** : toute proposition porte `:hasChunk` vers un `:TextChunk`, tout chunk Zotero (portant `P48`) porte sa citation (`P190`) et son inscription (`P106i`), tout nœud `E42` porte une URI Zotero bien formée.
5. Les **doublons par label normalisé** : deux individus distincts portant des labels homonymes sont listés en avertissement non bloquant — des homonymes légitimes existent, le contrôle les met à vérifier dans Kumu.

Au vert, rien n'a été cassé dans Kumu. Sinon, l'agent signale les triplets fautifs, en précisant les informations fautives — il ne modifie jamais le fichier de sa propre main. La correction se fait par l'humain, directement dans Kumu, et le cycle se refait : nouvel `export-kumu.xlsx`, nouvelle mise à jour, nouvelle vérification, jusqu'à validation.

La surveillance couvre aussi les modifications apportées au graphe dans Kumu, pendant la vague comme après la visualisation. Les déclarations (E13) ne sont enregistrées dans l'ontologie qu'une fois les modifications validées.

## Le raccordement de la narration

Après le retour de Kumu validé (vérification au vert), l'agent examine ce qui a changé dans le peuplement et l'impact sur les narratives. Il propose la mise à jour de la narration pour la mettre en accord avec le nouveau `individus.ttl` : version consolidée **« Narration vague N - v2 »**, déposée dans la sous-collection « 2 - Apres Kumu » de la collection « 3 - Narration & Graphe », mêmes chips de citation native que la v1 (le format de renvoi ne change pas d'une version à l'autre). L'enquêteur relit et valide.

La bascule ne crée aucun objet : les items Assertion de la v1 sont **ajoutés** à `2 - Apres Kumu/Narratives/Assertions` par PUT de leurs `collections`, et restent dans `1 - Avant Kumu/Narratives/Assertions` — un seul item, deux collections, mêmes chips, mêmes tags, même historique. Jamais de POST, jamais de copie : c'est l'appartenance à `2 - Apres Kumu` qui date la bascule, celle à `1 - Avant Kumu` qui atteste la naissance.

La clôture de la vague n'est enclenchable qu'une fois la narration et l'ontologie raccord — pas avant. La clôture elle-même appartient à la skill Gérer le dépôt Git de l'enquête.

## Les limites

- Pour préciser cette skill, lire le document de même nom dans le dossier
  `Hermes Agent/profil-narragora/` du dépôt de l'enquête, s'il existe.
  Ses éléments complètent la skill, ils ne la contredisent jamais.

## Le rôle de l'enquêteur

Travailler dans Kumu et valider. L'enquêteur valide les entités et relations proposées par le script, saisit et corrige à la main dans Kumu (en alternative ou en complément du script), fournit l'export à l'agent, corrige les triplets fautifs signalés jusqu'aux cinq contrôles au vert, puis relit et valide la narration consolidée (« Narration vague N - v2 »). La clôture suit à sa demande explicite, par la skill Gérer le dépôt Git de l'enquête.
