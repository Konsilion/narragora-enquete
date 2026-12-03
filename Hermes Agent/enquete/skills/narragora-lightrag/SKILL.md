---
name: narragora-lightrag
description: "Use when déployer ou gérer la stack Docker du poste et le service LightRAG."
---

# Gestion stack RAG

Skill du domaine LightRAG, propre au miroir de maintenance du dépôt officiel. Elle porte le déploiement et la gestion de la stack Docker du poste. Le déploiement et la gestion de Hindsight sont portés par la skill `narragora-hindsight`, l'interrogation du corpus et sa synchronisation par les skills communes `interroger-rag` et `synchronisation-rag` de la distribution.

## Ce que fait l'agent

1. Il déploie la stack Docker racine du poste dans le dossier caché `~/.narragora/`, l'unique emplacement de tout ce qui est Narragora sur le poste. Le clone du dépôt officiel vit dans `~/.narragora/narragora/`, la stack à la racine, les dépôts des enquêtes directement sous `~/.narragora/<nom-enquete>/`. Il part des modèles officiels de chaque service (l'instance LightRAG du corpus documentation, Qdrant, Crawl4AI, et Hindsight et sa base, portés par la skill `narragora-hindsight`). Les conteneurs gardent leurs données en local sur le poste.
2. Il vérifie chaque service par sa probe de santé. Le gestuel complet vit dans la documentation Narragora, section Services locaux, page La stack Narragora, section Vérifier la stack.
3. La stack déployée et vérifiée, il installe un profil au nom choisi par le professionnel, lui applique le bloc modèle du poste et son niveau de raisonnement (le modèle de Narragora, au niveau high, s'applique à la création), puis crée l'enquête avec lui : le dépôt, l'instance LightRAG, la banque mémoire. La procédure de création vit dans la documentation Narragora, section Hermes Agent, page Gérer les profils, et sa référence de création.

## La procédure de déploiement

1. Créer le dossier caché `~/.narragora/` s'il n'existe pas, sans rien écrire hors de ce dossier.
2. Cloner le dépôt officiel de Narragora (<https://github.com/Konsilion/Narragora>) dans `~/.narragora/narragora/` si ce clone n'existe pas déjà.
3. Copier dans `~/.narragora/` le fichier officiel de la stack depuis le clone, `docker-compose.yml`, et son gabarit `.env.example` (le fichier de la stack vit dans le clone, dossier `Hermes Agent/profil-narragora/narragora-stack/`).
4. Copier le `.env.example` en `.env` (droits d'accès restreints), puis compléter les variables privées du poste. Chaque clé est demandée au professionnel au moment où le déploiement l'appelle, elle vit dans le `.env`, jamais dans le chat. Le token Crawl4AI se génère sur le poste (`openssl rand -hex 32`). Le chemin `LIGHTRAG_DOCUMENT` pointe sur le dossier `Bibliotheque/RAG/` du clone (`~/.narragora/narragora/Bases de connaissance/Bibliotheque/RAG`), dont le `.env` privé est réglé en droits 640 groupe 1000 (le serveur LightRAG lit ce fichier en uid 1000 dans son conteneur, des droits 600 d'un autre utilisateur le font crasher au boot).
5. Déployer service après service, dans l'ordre de la documentation. Hindsight et sa base d'abord, par la skill `narragora-hindsight`, l'instance LightRAG de la Documentation et son Qdrant ensuite, Crawl4AI enfin :

```bash
docker compose -f ~/.narragora/docker-compose.yml up -d qdrant lightrag
docker compose -f ~/.narragora/docker-compose.yml up -d crawl4ai
```

6. Vérifier chaque service par sa probe de santé, toutes doivent répondre :

```bash
curl -s http://127.0.0.1:9621/health       # LightRAG (Documentation)
curl -s http://127.0.0.1:6333/readyz       # Qdrant
curl -s http://localhost:11235/health      # Crawl4AI
```

7. Vérifier l'état de la stack elle-même, les cinq conteneurs doivent être up :

```bash
docker compose -f ~/.narragora/docker-compose.yml ps
```

8. Rendre compte au professionnel, service par service. Créer ensuite l'enquête : installer le profil au nom choisi par le professionnel et créer avec lui le dépôt, l'instance LightRAG, la banque mémoire. Le gestuel complet, geste par geste avec les commandes, vit dans la référence de création de la skill Gérer les profils de la distribution (`Hermes Agent/profil-narragora/skills/gerer-les-profils/references/creer-enquete.md`) — l'installation du profil, le bloc modèle du poste et le `clarify_timeout` illimité, l'assemblage du `.env` du nouveau profil, la création ou le joint du dépôt par askpass, le `terminal.cwd` sur le clone, le bloc service profilé au compose et son port distinct, la banque mémoire créée et branchée, puis le compte sobre au professionnel. L'initialisation de l'enquête elle-même — la fiche du dépôt, la bibliothèque Zotero, les clés des services — revient au profil, à sa première session (skill `enquete-initialisation` de la distribution).

## La création d'une enquête

La procédure de création complète, geste par geste avec les commandes, vit dans la référence de création de la skill Gérer les profils de la distribution (`Hermes Agent/profil-narragora/skills/gerer-les-profils/references/creer-enquete.md`). Règles permanentes :

- Le nom de l'enquête et son statut (nouvelle ou existante) se demandent au professionnel avant tout geste.
- Aucune valeur de clé ne s'affiche jamais : les clés se branchent par grep et copie, la sortie ne montre que des présences ou des longueurs de valeur.
- Le ✓ de l'installateur de profil ne certifie qu'une ligne présente dans l'environnement, pas une valeur : après assemblage du `.env` du nouveau profil, vérifier chaque clé non vide par grep, une clé vide partout devient un placeholder signalé au professionnel.
- `hermes profile install` exige les variables d'environnement à l'installation et une confirmation interactive : exporter `CRAWL4AI_API_TOKEN` lu depuis le `.env` de la stack et passer `-y`.
- Le port de l'instance se choisit distinct de `9621` et des autres enquêtes du poste, vérifié contre les ports en écoute (`ss -tlnp`), puis l'instance se valide par sa probe de santé.
- La banque mémoire Hindsight du profil naît à la création, créée et branchée comme l'instance LightRAG — les trois gestes du branchement mémoire (plugin installé dans le profil, `plugins.enabled`, `hindsight/config.json`) sont distincts et tous obligatoires, le détail vit dans la référence de création et la skill `narragora-hindsight`. Le profil de l'enquête consomme sa banque déjà en place.
- Les clés manquantes du poste se donnent par script, jamais dans le chat : gabarit `templates/brancher-cles.sh` de la skill, le gestuel vit dans la référence de création.
- L'authentification d'une instance suit la règle à trois postures et ses pièges, qui vivent dans la référence de création (section « Pièges d'authentification LightRAG »).
- Retirer la clé d'une instance pour l'accès invité coupe l'accès programmatique qui la porte : avant de retirer une `LIGHTRAG_API_KEY`, vérifier qui la lit (la synchro `miroir.py` par en-tête `X-API-Key`, au premier chef) et s'assurer que le lecteur tolère l'absence de clé.
- `Bibliotheque/RAG/data` d'un dépôt d'enquête finit possédé par l'uid 1000 du conteneur (l'entrypoint `chown -R` à chaque boot mais ne touche jamais les modes) ; l'umask du shell qui a cloné (077) y laisse le dossier en 700 et le fichier suivi `.gitkeep` en 600 — illisibles pour le compte du poste. Avant de déléguer au profil d'une enquête un geste git qui touche `Bibliotheque/RAG/`, vérifier que le compte lit tout l'arbre (`git -C <dépôt> status` sans avertissement ni erreur) : un fichier suivi illisible bloque le profil en plein geste, il n'a ni sudo ni Docker. La réparation des permissions côté poste (chmod/chown sur les fichiers du conteneur) relève de la gestion de la stack du poste — le contenu du dépôt reste seul hors périmètre.

## Retrouver une clé sur le poste

Une question du professionnel sur l'existence ou l'origine d'une clé (« tu as défini X ») ne s'accepte pas et ne se récuse pas de mémoire : elle se tranche par lecture exhaustive du poste, puis se rend comme constat lu — rien à corriger, ou l'écart et son emplacement exact.

- Grepper le préfixe large, insensible à la casse (`CRAWL`, pas la forme supposée) dans tous les porteurs : `.env` de la stack (`~/.narragora/.env`), `.env` de chaque profil (`~/.hermes/profiles/<profil>/.env`), `.env` racine de Hermes, `distribution.yaml` des sources officielles et des profils installés, compose racine, `hermes vault list` — en masquant toute valeur (`sed 's/=.*/=***/'`), une recherche de clé ne fait jamais remonter une valeur.
- `search_files` omet les fichiers porteurs de secrets (`.env`) : une recherche de clé passe par le terminal, sinon l'absence constatée peut être un artéfact de l'outil, pas du poste.
- Une ligne commentée du `.env` racine de Hermes (`# FIRECRAWL_API_KEY=…`) est une ligne standard de l'installateur, désactivée : elle ne se rapporte ni comme clé du poste ni comme geste du profil.
- Une clé exigée se lit dans le `env_requires` du `distribution.yaml` de la distribution du profil visé, jamais dans celui d'un autre profil : le manifest narragora omet `CRAWL4AI_API_TOKEN` à dessein (le profil maintient le dispositif, il n'interroge pas Crawl4AI), le manifest profil-narragora l'exige — un « ne matche aucun manifest » se vérifie d'abord contre le bon manifest.
- Une clé présente dans un `.env` ne certifie rien de sa validité : une valeur refusée par son service (Brave : `SUBSCRIPTION_TOKEN_INVALID`) est un branchement en échec, équivalent à une absence. Une clé qui doit être branchée se teste par une requête réelle à son service (curl en direct, ou l'outil du poste qui la porte), jamais conclue sur la seule présence — et la forme de la valeur (longueur, préfixe attendu du service, ex. `BSA` pour Brave) se sonde sans l'afficher : une valeur de forme fausse signe une saisie ou un copier-coller raté, elle remonte au professionnel comme une clé à redonner.
- La présence d'une même clé dans plusieurs porteurs ne certifie pas une même valeur : comparer par empreinte (md5 de la valeur, jamais la valeur), trois `.env` peuvent porter trois valeurs différentes dont aucune n'est la bonne.

## Le rôle du professionnel

Fournir les clés API. L'agent demande chaque clé au moment où le déploiement l'appelle, le professionnel la fournit. Il valide chaque étape dont l'agent rend compte. Le dossier de travail du profil reste le dossier standard d'un profil Hermes, la stack vit dans `~/.narragora/`.
