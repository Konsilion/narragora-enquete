---
name: enquete-strategie
description: "Use when cadrer la stratégie de la vague d'enquête."
---

# Établir la stratégie d'enquête

Skill du domaine stratégie du profil. Elle porte le cadrage du cahier des charges qui pilote la vague d'enquête.

## Ce que fait l'agent

Sur la base des éléments contenus dans la collection « 1 - Strategie & Corpus initial » de la vague (prompt d'enquête, premier corpus), l'agent précise avec l'enquêteur un fichier de cadrage. Ce fichier, un cahier des charges en somme, sert à piloter l'action de la skill Conduire la vague d'enquête, les trois axes de cadrage de l'enquête (période temporelle, périmètre géographique, thématique enquêtée), les requêtes web à mener, les graines de l'enquête.

La stratégie est le point de départ de la vague. Les inscriptions remontées ensuite dépendent directement de sa qualité.

Le `README.md` du dépôt est la **fiche de présentation de l'enquête** : il porte le projet seul — son cadre, sa question de départ, son corpus initial, ses trois axes (territoire, temporalité, thématique) — en sections à part entière. Le profil l'y écrit au cadrage, l'enquêteur le valide. Les vagues ne s'y consignent pas, elles se lisent dans leurs traces : commits, corpus, narrations, `individus.ttl`, `commits.ttl`. Le détail du cadrage de la vague (graines, requêtes, tableau de vérification) vit dans le dossier Zotero de la vague.

## Les graines et les trois axes

Toute enquête se cadre sur trois axes, la période temporelle, le périmètre géographique et la thématique enquêtée, posés par le fichier de cadrage : le triptyque territoire/thématique/temps, propre à l'enquête. Une **graine** est un nœud de départ de la vague, un événement du territoire à identifier ou une inscription du premier corpus. Les résultats de l'enquête peuvent sortir des trois axes, les graines jamais. Un cadrage où un axe manque est incomplet, il bloque le démarrage de la vague. Les vagues reprennent le triptyque de l'enquête sans le changer : changer un axe n'est pas un ajustement de vague, c'est la création d'une nouvelle enquête.

Chaque graine est vérifiée contre les trois axes avant d'entrer dans la vague. L'agent dépose avec le cadrage un tableau de vérification, une ligne par graine, un verdict dedans ou dehors par axe. Toute graine verdict dehors se signale à l'enquêteur, qui tranche seul (ajuster la graine ou la retirer).

## La procédure de cadrage

1. Actualiser le contexte du dépôt de l'enquête par un `git pull`, aucun travail ne part d'un état périmé.
2. Créer la branche de la vague avant tout autre geste : dès l'ouverture de la vague (étape 0 validé, l'enquêteur demande sa création), une branche `vague-N` naît depuis la branche principale et la vague entière s'y déroule — le dossier Zotero, le cadrage, la collecte, la narration (la règle vit dans la skill Gérer le dépôt Git de l'enquête). L'initialisation de la branche précède le dossier Zotero de la vague, la recopie du gabarit n'y déroge pas.
3. Localiser le dossier de la vague dans la bibliothèque Zotero de groupe de l'enquête, sous la racine « en cours ». Les collections de phase portent leurs numéros, la stratégie vit dans « 1 - Strategie & Corpus initial ». Si le dossier de la vague n'existe pas encore, il se crée en recopiant le gabarit `vague-template/` du dossier `Bases de connaissance/Bibliotheque/` du dépôt : le gabarit porte la structure seule (collections de phase, sous-collections de la narration, notes modèles), aucune information d'état de la bibliothèque — les racines « en cours » et « terminées » et leur contenu vivent dans la bibliothèque Zotero de l'enquête, jamais dans le dépôt. Si le dossier `Bases de connaissance/Bibliotheque/` manque au dépôt de l'enquête, le restaurer depuis le template officiel des enquêtes et le committer : il fait partie de la structure du dépôt. La bibliothèque se lit et s'écrit par l'API Zotero, le gestuel vit dans [references/zotero-api.md](references/zotero-api.md).
4. Si le dossier « vague N » existe déjà sous « en cours » (reprise d'une vague commencée hors standard), ne pas en créer un second : inventorier son contenu par l'API, diagnostiquer section par section ce qui est rempli et ce qui est resté au gabarit (requêtes jamais consignées, compte rendu vide, narrations antérieures à toute collecte), et bâtir le cadrage sur ce contenu existant — l'enquêteur tranche de ce qui se garde.
5. Lire le prompt d'enquête et le premier corpus déposés dans cette collection. Chaque enquête compte une bibliothèque de groupe, jamais une bibliothèque personnelle.
6. Proposer un fichier de cadrage, le cahier des charges de la vague, qui porte les trois axes de cadrage (période temporelle, périmètre géographique, thématique enquêtée), les requêtes web à mener, les graines de l'enquête, les événements du territoire à identifier et les inscriptions du premier corpus.
7. Vérifier chaque graine contre les trois axes, puis déposer dans la collection « 1 - Strategie & Corpus initial » du dossier de la vague le cadrage et son tableau de vérification (une ligne par graine, un verdict dedans ou dehors par axe).
8. Le soumettre à la correction de l'enquêteur, on ajuste les requêtes et les graines, on en ajoute, on en retire, tout verdict dehors se tranche (ajuster la graine ou la retirer), jusqu'à validation.

## Les limites

- Pour préciser cette skill, lire le document de même nom dans le dossier
  `Hermes Agent/profil-narragora/` du dépôt de l'enquête, s'il existe.
  Ses éléments complètent la skill, ils ne la contredisent jamais.

- Le cadrage est l'étape 0 de la vague, il n'est pas une fin en soi. Une fois validé, la collecte appartient à la skill Conduire la vague d'enquête (étapes 1 et 2).
- Aucune requête ne part sans le cadrage, et aucune vague ne démarre sans sa validation.
- Une question de l'enquêteur qui n'est pas une demande d'action se répond sans menu : le menu n'est que la présentation des actions possibles, pas un barrage. Une demande d'action explicite s'exécute, sauf à contourner une étape du standard.
- Le cadrage s'établit au premier échange de l'enquête : l'enquêteur arrive avec une question d'enquête ou un premier corpus, l'agent propose le cadrage dès ce premier message (étape 0), la création de la vague vient ensuite (étape 1 et suivantes).
- Les résultats de l'enquête peuvent sortir des trois axes, les graines jamais. Un cadrage où un axe manque est incomplet, il bloque le démarrage. Les vagues reprennent le triptyque de l'enquête sans le changer : changer un axe n'est pas un ajustement de vague, c'est la création d'une nouvelle enquête.

La vague ne démarre qu'une fois le cadrage validé par l'enquêteur, les trois axes posés et chaque graine vérifiée contre eux.

## Le rôle de l'enquêteur

Préciser et valider le cadrage. C'est la première intervention du human in the loop. On ajuste les requêtes et les graines, on en ajoute, on en retire, tout verdict dehors se tranche. La vague ne démarre qu'une fois le cadrage validé, les trois axes posés et les graines vérifiées.
