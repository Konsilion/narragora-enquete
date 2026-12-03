---
name: synchronisation-rag
description: "Use when synchroniser le corpus de l'instance LightRAG avec le dossier Zotero RAG."
---

# Synchroniser le corpus

Skill du domaine LightRAG, appelée par la skill `interroger-rag`. Elle porte la synchronisation entre le dossier « RAG » de la bibliothèque Zotero de l'enquête et le corpus de son instance LightRAG locale. L'instance visée est celle de l'enquête en cours, l'instance de la Documentation (port 9621) ou l'instance propre à l'enquête (port attribué à sa création).

## Ce que fait l'agent

1. Il rejoue les écarts entre Zotero et LightRAG, un acte à la demande, jamais automatique. Le dossier Zotero « RAG » de la bibliothèque de groupe IMPORTE les documents ; le tag `narragoRAG` posé sur la pièce jointe `.md` INDEXE le document (le sert dans les requêtes). Le tag se pose sur l'ATTACHMENT, jamais sur l'item parent — un tag sur l'item parent ne s'indexe pas (leçon VPS : 47 docs figés à cause de ça). Une pièce jointe `.md` fait un document, la pièce jointe fait foi, jamais le PDF binaire (un PDF passe d'abord par la conversion MinerU).

2. LES TROIS ÉTATS d'un document :
   - présent dans le dossier + tag `narragoRAG` sur l'attachment → importé ET indexé (servi) ;
   - présent dans le dossier, sans tag → importé mais NON indexé (désindexation cache préservé : `delete_file` et `delete_llm_cache` faux, réactiver est quasi gratuit) ;
   - absent du dossier → désactivé : même désindexation cache préservé, jamais de purge totale (décision du professionnel).

3. Le miroir relit l'état réel des deux côtés puis rejoue les écarts, il est idempotent. À froid, quand l'état réel des deux côtés correspond à l'état désiré, il ne fait rien (sortie « 0 écart »). Le dossier « RAG » est résolu par nom à chaque exécution, sa clé change d'une bibliothèque à l'autre (`RAG_COLLECTION_NAME`, défaut « RAG »).

4. LE REGISTRE LOCAL, réponse au piège d'idempotence : après une ingestion texte, rien ne persiste dans `data/inputs/` — LightRAG ne conserve pas la source des ingesta texte, « importé non indexé » est indétectable depuis LightRAG seul et une sync suivante re-ingérerait les non-tagués en boucle. Le registre `Bibliotheque/RAG/registre_narragoRAG.json` (un par instance, dans le dépôt à côté du corpus mutualisé, VERSIONNÉ en Git) mémorise les slugs déjà importés, avec horodatage. Le miroir n'ingère jamais un slug enregistré comme importé sauf s'il est tagué et réellement absent de l'inventaire LightRAG (indexation demandée) ; un présent-sans-tag déjà importé reste importé (registre) et désindexé, rien à faire. Le registre s'écrit en sync, jamais en dry-run, et se lit dans tous les cas. Geste conservateur : les slugs abandonnés par le dossier y restent, marqués désactivés — la trace d'un import ne se perd pas. Exception arbitrée : un slug d'essai (donnée factice ingérée pour tester le miroir, jamais une inscription de l'enquête) se retire du registre sur ordre de l'enquêteur — la trace conservatrice ne vaut que les slugs réels.

   Éditer le registre à la main n'arrive qu'après avoir relu l'état réel des deux côtés : l'inventaire LightRAG (`POST /documents/paginated` en JSON, `{"page": 1, "limit": 1000}` — l'endpoint `/documents/list` n'existe pas) et le dossier Zotero « RAG ». Retirer une ligne sans ce contrôle peut masquer un document encore servi ou une pièce jointe orpheline ; les deux côtés propres, la suppression est une pure hygiène.

5. La désindexation préserve la source et le cache d'extraction LLM (`delete_file` et `delete_llm_cache` faux), réactiver est quasi gratuit. Le DELETE et la réactivation sont asynchrones, le script interroge le service jusqu'à purge ou réapparition réelle, ne pas couper ce polling. Mesuré sur l'instance locale v1.5.8 : ingestion première ~40 s jusqu'à processed, réactivation après désindexation cache-préservé processed en 5 s.

## La procédure de synchronisation

1. Relire l'état du dépôt avant tout, `git pull --rebase` depuis sa racine (le gestuel de mutualisation complet vit dans le `README.md` du dossier `Bibliotheque/RAG/` du dépôt).

2. Lancer le miroir de cette skill, à sec puis en sync, sur le port de l'instance. Pour une enquête, le port se lit dans son bloc profilé dans le compose du poste (la ligne `ports` du bloc, forme `127.0.0.1:<port>:9621`) ; `GET /health` sur le port confirme l'instance et son champ `auth_mode` dit si l'instance attend un en-tête `X-API-Key`. Le défaut reste 9621, l'instance de la Documentation :

```bash
python3 skills/synchronisation-rag/scripts/miroir.py --port <port>   # dry-run, rien n'est écrit
python3 skills/synchronisation-rag/scripts/miroir.py sync --port <port>
```

3. Le script lit la bibliothèque dans l'environnement (`ZOTERO_GROUP_ID`, `ZOTERO_API_KEY`), et la clé de l'instance dans `Bibliotheque/RAG/.env` du dépôt (`LIGHTRAG_API_KEY`) quand elle existe — une instance locale sans authentification tourne sans clé, le script n'envoie alors aucun en-tête `X-API-Key`. La clé `ZOTERO_API_KEY` vient du `.env` du profil, l'identifiant `ZOTERO_GROUP_ID` se lit dans le `.env` du `Bibliotheque/RAG/` du dépôt de l'enquête et s'exporte avant l'appel. Le `--rag-dir "Bases de connaissance/Bibliotheque/RAG/"` n'est PAS optionnel : sans lui le script lit 0 slug au registre et écrit `registre_narragoRAG.json` à la racine du dépôt (intrus à fusionner dans `Bibliotheque/RAG/` puis supprimer). Signal d'alerte : un dry-run annonçant « registre : 0 slugs » alors que `Bibliotheque/RAG/registre_narragoRAG.json` est non vide = mauvais chemin, relancer avec `--rag-dir "Bases de connaissance/Bibliotheque/RAG/"`. Sortie prose par défaut, `--json` pour l'agent, codes de sortie 0 = accord, 1 = écarts restants, 2 = erreur d'usage ou d'API.

4. Committer l'état du corpus et du registre (`git add "Bases de connaissance/Bibliotheque/RAG/"`), puis pousser par le gestuel authentifié de la skill Git du profil (le dépôt est privé, le push nu échoue). Le corpus versionné est la base partagée, la communauté hérite de l'index sans repayer l'extraction LLM. Le professionnel décide des moments de commit et de push, l'agent rend compte.

5. Si le pull a amené du corpus, les vecteurs du poste sont à reconstruire par l'outil officiel `lightrag-rebuild-vdb` (service LightRAG arrêté, le gestuel vit dans le `README.md` du dossier `Bibliotheque/RAG/`). L'arrêt et la relance du service relèvent de la gestion de la stack du poste, propre au profil, le détail vit dans la skill Gérer la stack (`Hermes Agent/profil-narragora/skills/gerer-la-stack/SKILL.md`).

6. En cas de conflit d'ingestion (deux membres ont importé en parallèle), le merge de l'index ne se fait pas proprement, c'est permis. L'état qui n'a pas été retenu au merge se réimporte depuis ses sources, la reconstruction des vecteurs suit le merge.

## Les limites

- Pour préciser cette skill, lire le document de même nom dans le dossier
  `Hermes Agent/profil-narragora/` du dépôt de l'enquête, s'il existe.
  Ses éléments complètent la skill, ils ne la contredisent jamais.

## Le rôle du professionnel ou de l'enquêteur

Demander les synchronisations, poser ou retirer le tag `narragoRAG` sur les attachments pour indexer ou désindexer, et décider des moments de commit et de push. L'agent rejoue les écarts et rend compte de chaque action jouée.
