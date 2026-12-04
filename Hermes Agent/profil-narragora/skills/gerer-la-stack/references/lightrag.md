# Les instances LightRAG du poste

La mécanique des instances LightRAG de la stack : l'instance de la Documentation, mutualisée, et les blocs services profilés des enquêtes. L'interrogation du corpus et sa synchronisation appartiennent aux skills communes `interroger-rag` et `synchronisation-rag` de la distribution.

## L'instance de la Documentation

Elle tourne avec son index vectoriel Qdrant, démarrés ensemble par le compose racine :

```bash
docker compose -f ~/.narragora/docker-compose.yml up -d qdrant lightrag
```

La variable `LIGHTRAG_DOCUMENT` du `.env` de la stack pointe sur le dossier `Bibliotheque/RAG/` du clone (`~/.narragora/narragora/Bases de connaissance/Bibliotheque/RAG`). Le `.env` privé de ce dossier, jamais versionné, se règle en droits 640 groupe 1000 : le serveur LightRAG lit ce fichier en uid 1000 dans son conteneur, des droits 600 d'un autre utilisateur le font crasher au boot.

Probe de santé :

```bash
curl -s http://127.0.0.1:9621/health
```

## Le bloc service profilé d'une enquête

Une enquête ajoute son instance au compose racine `~/.narragora/docker-compose.yml` par un bloc service profilé, selon le gabarit en exemple commenté du compose versionné (`Hermes Agent/profil-narragora/narragora-stack/docker-compose.yml`) :

- nom du service `lightrag-<nom-enquete>`, attribut `profiles: ["<nom-enquete>"]` ;
- montage bind sur `Bibliotheque/RAG/data` du dépôt de l'enquête, `.env` du dossier en lecture seule, `env_file` sur `Bibliotheque/RAG/env/.env.lightrag`, réseau `commun` ;
- **valeurs littérales du poste** : un bloc profilé ne porte aucune variable requise (`${VAR:?}`), une interpolation manquante casse le fichier entier même profil éteint ;
- premier port libre à partir de `9621`, attribué à la création, vérifié contre les ports en écoute (`ss -tlnp`).

Démarrage par l'option `--profile` suivie du nom de l'enquête :

```bash
docker compose -f ~/.narragora/docker-compose.yml --profile <nom-enquete> up -d
```

Validation par la probe de santé, elle doit répondre 200 :

```bash
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:<port>/health
```

Deux pièges du bloc :

- Le montage du `.env` du `Bibliotheque/RAG/` doit exister avant le `up -d` : le service démarre avec un dossier vide monté sur `/app/.env` sinon.
- Le bloc profilé s'allume par `--profile <nom-enquete>`, les commandes nues (`docker compose down`) ne touchent pas les services profilés — c'est voulu, ne pas « corriger » le compose pour l'activer par défaut.

## Les permissions du dossier data

`Bibliotheque/RAG/data` d'un dépôt d'enquête finit possédé par l'uid 1000 du conteneur (l'entrypoint `chown -R` à chaque boot mais ne touche jamais les modes) ; l'umask du shell qui a cloné (077) y laisse le dossier en 700 et les fichiers suivis en 600 — illisibles pour le compte du poste. Avant de déléguer au profil d'une enquête un geste git qui touche `Bibliotheque/RAG/`, vérifier que le compte lit tout l'arbre (`git -C <dépôt> status` sans avertissement ni erreur) : un fichier suivi illisible bloque le profil en plein geste, il n'a ni sudo ni Docker. Le corpus se versionne dans `data/` (graphe, chunks, entités, état des documents), les caches techniques restent locaux. La réparation des permissions côté poste (chmod/chown sur les fichiers du conteneur) relève de la gestion de la stack du poste — le contenu du dépôt reste seul hors périmètre.

## L'authentification d'une instance

Trois postures :

- **accès invité** : sans `LIGHTRAG_API_KEY` et sans `AUTH_ACCOUNTS`, l'instance tourne en accès invité (webui sans login, API sans en-tête) ;
- **clé API** : `LIGHTRAG_API_KEY` porte l'accès programmatique par l'en-tête `X-API-Key` ;
- **comptes** : `AUTH_ACCOUNTS` porte les comptes de la webui.

La clé se génère (`openssl rand -hex 32`) seulement sur demande du professionnel, jamais sans `AUTH_ACCOUNTS`. Trois pièges :

- Une `LIGHTRAG_API_KEY` définie **sans** `AUTH_ACCOUNTS` bloque la webui (écran « Configuration des comptes requise ») — le serveur ne propose l'invité que sans clé et sans comptes, c'est un choix du WebUI, pas un bug.
- Ne jamais diagnostiquer l'authentification sur le seul `auth_mode: disabled` de `/health` : une requête non authentifiée avec clé configurée n'obtient que les signaux de vie, pas la configuration réelle. Pour reproduire ce que voit l'utilisateur, ouvrir la webui dans un vrai navigateur.
- Un `.env` monté en bind ne se relit pas par `docker compose up -d` (le conteneur n'est pas recréé) : après édition d'un réglage du `.env` du `Bibliotheque/RAG/`, passer par `docker compose restart <service>` et vérifier le nouveau comportement au port publié.

Retirer une `LIGHTRAG_API_KEY` coupe l'accès programmatique qui la porte : avant de la retirer, vérifier qui la lit (la synchro `miroir.py` de la skill `synchronisation-rag` par en-tête `X-API-Key`, au premier chef) et s'assurer que le lecteur tolère l'absence de clé.

## La reconstruction des vecteurs

Après un pull qui amène du corpus, les vecteurs du poste se reconstruisent par l'outil officiel `lightrag-rebuild-vdb`, service arrêté — le gestuel vit dans le `README.md` du dossier `Bibliotheque/RAG/` du dépôt.

Le gestuel de gestion vit dans la documentation Narragora, section Hermes Agent, page Gérer la stack ; le descriptif du service dans la section Logiciels, pages LightRAG et La stack Narragora.
