---
name: gerer-la-stack
description: "Use when déployer ou gérer la stack Docker du poste et ses services LightRAG, Hindsight, Qdrant, Crawl4AI, ou créer l'instance LightRAG d'une enquête."
---

# Gérer la stack

Skill du domaine stack du profil Narragora. Elle porte le déploiement et la gestion de la stack Docker du poste et de ses services : l'instance LightRAG de la Documentation, Hindsight et sa base, Qdrant, Crawl4AI. La mécanique de chaque service vit dans les références de la présente skill : [references/lightrag.md](references/lightrag.md), [references/hindsight.md](references/hindsight.md), [references/crawl4ai.md](references/crawl4ai.md), [references/qdrant.md](references/qdrant.md). L'interrogation et la synchronisation du corpus restent portées par les skills communes `interroger-rag` et `synchronisation-rag`, l'usage de la mémoire par le profil par la skill commune `utiliser-hindsight`.

## Ce que fait l'agent

1. Il déploie la stack Docker racine du poste dans le dossier caché `~/.narragora/`, l'unique emplacement de tout ce qui est Narragora sur le poste. Le clone du dépôt officiel vit dans `~/.narragora/narragora/`, la stack à la racine, les dépôts des enquêtes directement sous `~/.narragora/<nom-enquete>/`. Il part des modèles officiels de chaque service. Les conteneurs gardent leurs données en local sur le poste.
2. Il déploie dans l'ordre voulu : Hindsight et sa base d'abord, l'instance LightRAG de la Documentation et son Qdrant ensuite, Crawl4AI enfin. Chaque service se vérifie par sa probe de santé. Le gestuel complet vit dans la documentation Narragora, section Hermes Agent, page Gérer la stack ; l'architecture de la stack dans la section Logiciels, page La stack Narragora.
3. À l'appel de la skill Gérer le profil et les enquêtes (`Hermes Agent/profil-narragora/skills/gerer-les-profils/SKILL.md`), il crée l'instance LightRAG d'une enquête, la recâble au renommage, la retire à la fermeture. La banque mémoire, elle, existe une fois pour le poste.
4. Il rend compte à chaque geste, service par service : ce qui est fait et vérifié, les écarts signalés, ce qui reste.

## La procédure de déploiement

1. Créer le dossier caché `~/.narragora/` s'il n'existe pas, sans rien écrire hors de ce dossier.
2. Cloner le dépôt officiel de Narragora (<https://github.com/Konsilion/Narragora>) dans `~/.narragora/narragora/` si ce clone n'existe pas déjà.
3. Copier dans `~/.narragora/` le fichier officiel de la stack depuis le clone, `docker-compose.yml`, et son gabarit `.env.example` (le fichier de la stack vit dans le clone, dossier `Hermes Agent/profil-narragora/narragora-stack/`).
4. Copier le `.env.example` en `.env` (droits d'accès restreints), puis compléter les variables privées du poste. Chaque clé est demandée au professionnel au moment où le déploiement l'appelle, elle vit dans le `.env`, jamais dans le chat.
5. Déployer service après service, dans l'ordre : Hindsight et sa base d'abord ([references/hindsight.md](references/hindsight.md)), l'instance LightRAG de la Documentation et son Qdrant ensuite ([references/lightrag.md](references/lightrag.md), [references/qdrant.md](references/qdrant.md)), Crawl4AI enfin ([references/crawl4ai.md](references/crawl4ai.md)) — chaque référence porte les commandes de déploiement et la probe de son service.
6. Vérifier chaque service par sa probe de santé, toutes doivent répondre.
7. Vérifier l'état de la stack elle-même, les cinq conteneurs doivent être up. La stack porte le nom de projet compose `narragora`, ses conteneurs en dérivent (`narragora-hindsight-1`, `narragora-qdrant-1`, et ainsi de suite) :

```bash
docker compose -f ~/.narragora/docker-compose.yml ps
```

8. Rendre compte au professionnel, service par service.

## La création d'une instance d'enquête

L'appel vient de la skill Gérer le profil et les enquêtes (`Hermes Agent/profil-narragora/skills/gerer-les-profils/SKILL.md`). L'orchestration de l'ouverture — l'ordre des gestes, le nom de l'enquête, l'attribution du port — vit dans sa référence de création (`Hermes Agent/profil-narragora/skills/gerer-les-profils/references/creer-enquete.md`). La mécanique de service vit dans la présente skill : le bloc service profilé et l'instance LightRAG dans [references/lightrag.md](references/lightrag.md), la banque mémoire unique du poste et son branchement dans [references/hindsight.md](references/hindsight.md) — la banque est créée à l'installation du profil, jamais à l'ouverture d'une enquête. Le gabarit des clés manquantes du profil vit dans [templates/brancher-cles.sh](templates/brancher-cles.sh), les valeurs ne transitent jamais par le chat.

## Retrouver une clé sur le poste

Une question du professionnel sur l'existence ou l'origine d'une clé (« tu as défini X ») ne s'accepte pas et ne se récuse pas de mémoire : elle se tranche par lecture exhaustive du poste, puis se rend comme constat lu — rien à corriger, ou l'écart et son emplacement exact.

- Grepper le préfixe large, insensible à la casse (`CRAWL`, pas la forme supposée) dans tous les porteurs : `.env` de la stack (`~/.narragora/.env`), `.env` du profil (`~/.hermes/profiles/narragora/.env`), `.env` racine de Hermes, `distribution.yaml` des sources officielles et du profil installé, compose racine, `hermes vault list` — en masquant toute valeur (`sed 's/=.*/=***/'`), une recherche de clé ne fait jamais remonter une valeur.
- `search_files` omet les fichiers porteurs de secrets (`.env`) : une recherche de clé passe par le terminal, sinon l'absence constatée peut être un artéfact de l'outil, pas du poste.
- Une ligne commentée du `.env` racine de Hermes (`# FIRECRAWL_API_KEY=***`) est une ligne standard de l'installateur, désactivée : elle ne se rapporte ni comme clé du poste ni comme geste du profil.
- Une clé exigée se lit dans le `env_requires` du `distribution.yaml` de la distribution du profil, jamais dans un autre manifest : un « ne matche aucun manifest » se vérifie d'abord contre le bon manifest.
- Une clé présente dans un `.env` ne certifie rien de sa validité : une valeur refusée par son service (Brave : `SUBSCRIPTION_TOKEN_INVALID`) est un branchement en échec, équivalent à une absence. Une clé qui doit être branchée se teste par une requête réelle à son service (curl en direct, ou l'outil du poste qui la porte), jamais conclue sur la seule présence — et la forme de la valeur (longueur, préfixe attendu du service, ex. `BSA` pour Brave) se sonde sans l'afficher : une valeur de forme fausse signe une saisie ou un copier-coller raté, elle remonte au professionnel comme une clé à redonner.
- La présence d'une même clé dans plusieurs porteurs ne certifie pas une même valeur : comparer par empreinte (md5 de la valeur, jamais la valeur), trois `.env` peuvent porter trois valeurs différentes dont aucune n'est la bonne.

## Le rôle du professionnel

Fournir les clés API, et d'abord la clé du LLM qui sert Hindsight. L'agent demande chaque clé au moment où le déploiement l'appelle, le professionnel la fournit. Il valide chaque étape dont l'agent rend compte. Le dossier de travail du profil est `~/.narragora/`, fixé par `terminal.cwd` : la stack y vit, comme les dépôts et les enquêtes.
