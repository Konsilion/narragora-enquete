---
name: enquete-initialisation
description: "Use when initialiser l'enquête à la première session que le profil unique lui consacre : fiche du dépôt, Zotero, clés."
---

# Initialiser l'enquête

Skill du domaine initialisation du profil. Elle porte la première session de l'enquête : la fiche de présentation du dépôt, la bibliothèque Zotero de groupe, les clés des services en ligne.

## Ce que fait l'agent

1. Il écrit le `README.md` du dépôt, la **fiche de présentation de l'enquête** : le projet seul — son cadre, sa question de départ, son corpus initial, ses trois axes (territoire, temporalité, thématique) en sections à part entière. L'enquêteur valide la fiche, elle est le socle des vagues à venir.
2. Il branche la bibliothèque Zotero de groupe de l'enquête, une bibliothèque de groupe, jamais personnelle. Le gestuel de la clé API et de l'identifiant du groupe vit dans la documentation Narragora, section Services en ligne, page Zotero, il ne se répète pas ici.
3. Il initialise les clés des services en ligne dans le `.env` du profil : chaque clé manquante se donne par script à saisie masquée, jamais dans le chat, et son absence se signale à l'enquêteur, elle ne se devine pas. Une clé déposée se vérifie ensuite contre son service vivant, pas sur sa seule présence dans le fichier : une clé refusée par son service est un branchement en échec, il se signale comme une absence.
4. Il rend compte : fiche validée, bibliothèque branchée, clés en place, ce qui reste.

## La procédure

1. Actualiser le contexte du dépôt par un `git pull`, aucun travail ne part d'un état périmé.
2. **Vérifier la stack du poste.** Le profil est auto-porteur, il vérifie si les conteneurs nécessaires existent déjà (Qdrant, Hindsight, LightRAG, réseau commun), les crée s'ils sont absents, s'y connecte s'ils sont présents. Plusieurs enquêtes simultanées partagent la même stack, nommée `narragora`. La mécanique vit dans la skill Gérer la stack (`Hermes Agent/profil-narragora/skills/gerer-la-stack/SKILL.md`), le gestuel complet dans la documentation Narragora, section Hermes Agent, page Gérer la stack.
3. Lire le `README.md` du dépôt : une fiche déjà validée signe une enquête déjà initialisée, l'initialisation ne se rejoue pas. Une fiche vide ou incomplète appelle son écriture avec l'enquêteur.
4. Écrire la fiche avec l'enquêteur, la faire valider, la committer : une saisie est un commit.
5. Brancher la bibliothèque Zotero de groupe : la clé API `ZOTERO_API_KEY` dans le `.env` du profil, l'identifiant `ZOTERO_GROUP_ID` dans le `.env` privé du `Bibliotheque/RAG/` du dépôt de l'enquête, valeurs jamais affichées.
6. Passer en revue les clés des services du `.env` du profil : chaque placeholder vide se donne par script à saisie masquée (`read -rs` sur `/dev/tty`), aucun secret ne transite par le chat, droits 600 sur le fichier. La revue se fait valeur par valeur : une variable présente mais vide (`CLE=`) vaut une variable absente, elle se remplit ou se signale au même titre.
7. Vérifier : le dépôt est propre et poussé, la bibliothèque répond, aucune clé attendue ne manque ni n'est refusée par son service — chaque clé branchée se teste par une requête réelle à son service, le geste de la recherche web vit dans la documentation Narragora, section Services en ligne, page Recherche Web. Une clé refusée remonte à l'enquêteur avant toute vague, pas pendant elle. Rendre compte.

## Les limites

- Pour préciser cette skill, lire le document de même nom dans le dossier
  `Hermes Agent/profil-narragora/` du dépôt de l'enquête, s'il existe.
  Ses éléments complètent la skill, ils ne la contredisent jamais.

- Le dossier `Hermes Agent/enquete/` du dépôt porte les documents libres de l'équipe de l'enquête, hors standard Narragora. Les lire au début de la session s'il s'en trouve.

- L'initialisation précède la première vague : la stratégie d'enquête (étape 0) démarre une fois la fiche validée et les services branchés.
- La création de l'enquête — le dépôt, l'instance LightRAG — appartient au profil unique : le profil `narragora` crée ou rejoint le dépôt de l'enquête, déploie son instance. La banque mémoire, elle, existe une fois pour le poste, créée à l'installation du profil. L'orchestration vit dans la skill Gérer le profil et les enquêtes (`Hermes Agent/profil-narragora/skills/gerer-les-profils/SKILL.md`), la mécanique de la stack et de l'instance dans la skill Gérer la stack (`Hermes Agent/profil-narragora/skills/gerer-la-stack/SKILL.md`).
- Une clé absente ou refusée ne se contourne pas : le service correspondant reste non branché et le point remonte à l'enquêteur.
- Seuls les dossiers `TBox/`, `ABox/` et `Bases de connaissance/Bibliotheque/` du dépôt sont propres au dispositif, le sous-dossier `Bibliotheque/RAG/` de l'enquête compris, le dossier `Bases de connaissance/Documentation/`, scaffold Zensical embarqué par le template, appartient à l'enquête, les dossiers `Hermes Agent/` aussi, le reste du dépôt aussi. Le dossier `Bases de connaissance/Bibliotheque/` porte la logique du lien et le gabarit `vague-template/`, aucune information d'état de la bibliothèque.
- Les vagues ne se consignent pas dans la fiche, elles se lisent dans leurs traces : commits, corpus, narrations, `individus.ttl`, `commits.ttl`.

## Le rôle de l'enquêteur

Valider la fiche de présentation, donner la bibliothèque Zotero de groupe et les clés des services en ligne. C'est la première session consacrée à l'enquête par le profil unique, avant toute vague.
