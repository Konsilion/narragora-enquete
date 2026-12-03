# Le corpus RAG du dépôt

Ce dossier contient l'instance LightRAG du dépôt, celle de l'enquête dans le dépôt d'enquête. Il vit sous la base « Bibliotheque/ » de la catégorie « Bases de connaissance/ », le moteur n'indexe que les éléments traités par la base, il vit donc dans la base. Le dossier porte le nom court `RAG`, plus parlant pour l'équipe, le moteur derrière reste LightRAG. Le corpus mutualisé voyage avec le dépôt. Le KV, le graphe d'entités et le statut des documents vivent dans `data/`, en fichiers JSON versionnés. Les vecteurs ne voyagent pas, ils vivent dans le Qdrant du poste, un conteneur de la stack Docker. C'est la **mutualisation**. Un document importé par un membre, une fois committé et poussé, arrive chez tous avec son graphe et ses chunks, sans que personne repaye l'extraction LLM. Chaque membre reconstruit ses vecteurs localement, un acte quasi gratuit avec `mistralai/mistral-embed-2312`.

## Contenu

| Chemin | Rôle |
|---|---|
| `data/` | Le corpus mutualisé. Le KV, le graphe d'entités et le statut des documents, en fichiers JSON versionnés dans le dépôt. Les caches techniques (`tiktoken`, cache de réponses LLM, verrous) restent locaux. Jamais les vecteurs, ils vivent dans le Qdrant du poste |
| `registre_narragoRAG.json` | Le registre des imports du miroir (slugs déjà importés). Versionné, il voyage avec le corpus. Il naît à la première synchronisation du miroir |
| `env/.env.lightrag` | Les variables officielles de l'instance de ce dépôt (backends de stockage, URL de Qdrant, chunking, modèle et dimensions d'embedding). Versionnées, sans aucun secret |
| `.env.example` | Le gabarit des variables privées du poste, à copier en `.env` (jamais versionné). Porte les hôtes et clés du LLM et de l'embedding, la valeur `WORKSPACE` de l'instance |
| `.gitignore` local | Exclut le `.env` privé du versionnage |

## Les deux couches de variables

**Les variables officielles** (`env/.env.lightrag`) définissent l'identité du corpus, les réglages qui ne doivent JAMAIS diverger d'un poste à l'autre. Les backends de stockage, le modèle et les dimensions d'embedding, la taille et le recouvrement des chunks y sont épinglés. Chaque nom y est le nom officiel lu par le serveur, un nom erroné serait ignoré sans erreur au boot. Le choix de backend est figé à la création de l'instance, LightRAG n'offre aucune migration officielle d'un backend à l'autre. Faire diverger un de ces réglages invalide le corpus versionné dans `data/` ou les vecteurs reconstruits depuis lui. `QDRANT_URL` y pointe sur le conteneur Qdrant de la stack, `http://qdrant:6333`, l'adresse vue du conteneur LightRAG sur le réseau du compose. L'URL vécue depuis le poste, pour un outil lancé hors conteneur, se règle dans le `.env` privé.

**Les variables privées** (le `.env` local, copié depuis `.env.example`, droits restrictifs) restent sur le poste de chaque membre, clés API LLM et embedding, clé `LIGHTRAG_API_KEY` de l'instance, comptes de la webui, secret de jeton, et la variable `WORKSPACE`. Rien de sensible ne quitte le poste. La clé API `LIGHTRAG_API_KEY` est propre à chaque poste, elle n'authentifie que la requête locale. Le Qdrant local n'exige pas de clé, une éventuelle `QDRANT_API_KEY` vivrait dans cette couche, elle aussi.

La variable `WORKSPACE` isole cette instance dans le Qdrant du poste. Le conteneur de la stack héberge les vecteurs de toutes les instances du poste, il n'écrit rien dans `data/`, chaque instance y occupe son propre espace de travail. La valeur est propre au dépôt, une par instance, `documentation` pour celui-ci, `enquete-<nom>` dans un dépôt d'enquête. La variable vit dans le `.env` privé et jamais dans `env/.env.lightrag`, parce qu'elle ne régit que les vecteurs, locaux et jamais mutualisés. La régler sur le poste ne touche pas au corpus partagé.

## La télécommande : le dossier Zotero « RAG »

La synchronisation Zotero↔LightRAG reste un acte à la demande, jamais automatique. Le dossier Zotero « RAG » de l'enquête est la **télécommande** du corpus : le miroir (`miroir.py`, distribution Hermes Agent du dépôt officiel Narragora, skill `synchronisation-rag`) lit la bibliothèque et règle l'instance locale à l'état exact du dossier — le gestuel d'appel vit dans cette skill. La pièce jointe fait toujours foi — jamais le PDF binaire, la conversion MinerU passe d'abord.

Le dossier commande un corpus **trois états**, pilotés par deux signaux : la **présence** de l'item dans le dossier, et le **tag `narragoRAG`** porté par l'attachment `.md` (jamais par l'item parent).

| État | Signal | Effet dans LightRAG |
|---|---|---|
| **Indexé** | Item présent dans le dossier + tag `narragoRAG` sur l'attachment `.md` | Document importé ET indexé — servi à la requête |
| **Importé, non indexé** | Item présent, sans le tag | Document importé mais désindexé (cache-préservé : `delete_file=false`, `delete_llm_cache=false`) |
| **Désactivé** | Item absent du dossier | Désindexation cache-préservée, jamais de purge totale |

Les gestes correspondants :

- **Indexer** un document : glisser l'item dans le dossier « RAG », puis taguer l'attachment `.md` avec `narragoRAG`.
- **Désindexer sans perdre l'import** : retirer le tag de l'attachment `.md`. Le document n'est plus servi, mais son extraction LLM reste en cache — le remettre en tag réactive le document à coût quasi nul.
- **Désactiver** : retirer l'item du dossier. Même désindexation cache-préservée, le document et son cache ne sont jamais purgés du tout.

## Le registre des imports

Le miroir tient `Bibliotheque/RAG/registre_narragoRAG.json`, versionné dans le dépôt à côté du corpus mutualisé. Il mémorise les slugs déjà importés. Il est indispensable : LightRAG ne conserve pas la source des ingesta texte, l'état « importé mais non indexé » est indétectable depuis LightRAG seul — seul le registre le dit. Il voyage avec le corpus, un membre qui rattrape l'état du dépôt rattrape le registre avec.

## Gestuel de mutualisation

La discipline est celle du protocole Git du dépôt, application après application, le LLM appelé par les services du poste.

**Pousser un travail sur le corpus**

```bash
git pull --rebase          # 1. récupérer l'état du dépôt AVANT tout
docker compose -f ~/.narragora/docker-compose.yml stop lightrag   # 2. si le pull amène du corpus, arrêter le conteneur LightRAG
                           #    puis reconstruire les vecteurs (ci-dessous) et relancer
<sync du miroir>         # 3. importer dans l'instance locale : la sync de miroir.py (skill synchronisation-rag, dépôt officiel Narragora)
                           #    écrit le corpus dans data/ ET le registre registre_narragoRAG.json
git add "Bases de connaissance/Bibliotheque/RAG/"           # 4. committer l'état du corpus et du registre
git commit -m "lightrag : <description du lot importé>"
git push                 # 5. pousser authentifié (voir ci-dessous)
```

Le push s'authentifie par le jeton du poste (`~/.github-token`), jamais de jeton dans la ligne de commande. Le dépôt officiel est public en lecture, seul le push l'exige ; un dépôt d'enquête est privé, tirer et pousser l'exigent tous deux. Passer par un askpass temporaire :

```bash
printf '#!/bin/sh\ncase "$1" in\n  *Username*) echo "token" ;;\n  *Password*) cat "$HOME/.github-token" ;;\nesac\n' > "${TMPDIR:-/tmp}/gh_askpass.sh"
chmod 700 "${TMPDIR:-/tmp}/gh_askpass.sh"
GIT_ASKPASS="${TMPDIR:-/tmp}/gh_askpass.sh" GIT_TERMINAL_PROMPT=0 git push
rm -f "${TMPDIR:-/tmp}/gh_askpass.sh"
```

Dans le dépôt officiel, le service LightRAG de ce gestuel est le service `lightrag` de la stack racine. Dans un dépôt d'enquête, c'est le bloc profilé de l'enquête, les commandes portent alors `--profile <nom-enquete>` et visent ce bloc (`docker compose -f ~/.narragora/docker-compose.yml --profile <nom-enquete> stop`).

**Rattraper le corpus d'un autre membre**

```bash
git pull --rebase          # récupère l'état du corpus (KV, graphe, statut des documents) et du registre
docker compose -f ~/.narragora/docker-compose.yml stop lightrag   # arrêter le conteneur LightRAG, l'outil de reconstruction l'exige
```

Les fichiers de `data/` arrivent par le pull, le registre `registre_narragoRAG.json` avec eux — un membre qui rattrape le corpus rattrape la trace des imports. Les vecteurs ne voyagent pas, ils se reconstruisent sur le poste. On arrête d'abord le conteneur LightRAG, l'outil officiel `lightrag-rebuild-vdb` exige son arrêt, tout écrivain concurrent corrompt ou perd des mises à jour. L'outil vit dans l'image LightRAG, il se lance en conteneur jetable, un `docker exec` est impossible sur un conteneur arrêté et l'outil n'est pas installé sur le poste :

```bash
docker run -it --rm \
  --network narragora_commun \
  --env-file "Bases de connaissance/Bibliotheque/RAG/env/.env.lightrag" \
  --env-file "Bases de connaissance/Bibliotheque/RAG/.env" \
  -v "$(pwd)/Bases de connaissance/Bibliotheque/RAG/data:/app/data" \
  -w /app \
  ghcr.io/hkuds/lightrag:v1.5.8 \
  lightrag-rebuild-vdb
```

Il demande d'abord « Has the LightRAG Server been shut down? », on répond `yes`, puis dans son menu on choisit `[4] Rebuild ALL vector storages`. L'outil relit les mêmes variables que le serveur, il reconstruit les trois index vectoriels (`entities_vdb`, `relationships_vdb`, `chunks_vdb`) depuis le graphe et les chunks, les sources autoritaires. Le re-embedding est local et quasi gratuit, il n'appelle que `mistralai/mistral-embed-2312`, l'extraction LLM ne se repaye jamais. Il rejoint le Qdrant du poste par le réseau `narragora_commun`, son `.env` privée porte `QDRANT_URL=http://127.0.0.1:6333` (l'URL du poste, un conteneur jetable sur le réseau du Qdrant résout le nom `qdrant`), une correction éventuelle se fait en ligne de commande par `-e QDRANT_URL=...` si les deux `--env-file` se contredisent. Le conteneur jetable monte `data/` en lecture-écriture, l'outil peut écrire dans le KV si sa vérification de cohérence le réclame.

```bash
docker compose -f ~/.narragora/docker-compose.yml start lightrag   # relancer le serveur
```

En cas de conflit d'ingestion (deux membres ont importé en parallèle), le merge de l'index ne se fait pas proprement, c'est permis. La résolution est simple, l'état qui n'a pas été retenu au merge se réimporte depuis ses sources, le cache LLM du poste fait que la réingestion chez les autres est quasi gratuite. La reconstruction des vecteurs suit le merge, comme après un rattrapage.

## Le choix du modèle LLM, un piège connu

L'extraction qui construit le graphe appelle le LLM en réponse texte simple. Un modèle qui répond en blocs `thinking` puis `text` (les glm-5.x servis via l'API Mistral, entre autres) fait planter l'extraction à la v1.5.8 de LightRAG, le correctif n'est pas publié upstream. Chaque membre règle son `LLM_MODEL` dans le `.env` privé, la valeur sûre est un modèle à réponse texte simple (`mistral-large-latest`, `mistral-small-latest`).

## Vérifier l'instance du dépôt

```bash
curl -s http://127.0.0.1:<port attribué>/health
```

Le port de l'instance de ce dépôt est attribué à la création de l'enquête. Le bloc service profilé ajouté au compose racine porte son port propre.
