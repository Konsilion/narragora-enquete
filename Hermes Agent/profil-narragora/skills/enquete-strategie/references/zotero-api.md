# Lire la bibliothèque Zotero de l'enquête

Gestuel de lecture et d'écriture de la bibliothèque Zotero de groupe par l'API web. Sert à localiser le dossier d'une vague, inventorier son contenu, diagnostiquer rempli/gabarit avant une reprise, et déposer inscriptions et pièces jointes.

## Le branchement

- La clé `ZOTERO_API_KEY` vit dans le `.env` du profil, l'identifiant `ZOTERO_GROUP_ID` dans le `.env` privé du `Bibliotheque/RAG/` du dépôt de l'enquête, une bibliothèque de groupe par enquête, valeurs jamais affichées (le gestuel d'installation vit dans la skill Initialiser l'enquête).
- Le branchement se contrôle par la **valeur**, pas par la présence de la ligne : une variable présente et vide (`ZOTERO_GROUP_ID=`) répond 400 comme une clé refusée, et le diagnostic part alors dans la mauvaise direction.
- Un `ZOTERO_GROUP_ID` absent ou vide se retrouve sans passer par l'interface web : la table `groups` du Zotero local (`~/Zotero/zotero.sqlite`, colonnes `groupID`, `libraryID`, `name`) porte l'ID numérique attendu. Lire une copie du fichier en lecture seule par le module `sqlite3` de Python (`mode=ro`), l'outil en ligne de commande n'étant pas garanti sur le poste.
- Base de toutes les requêtes : `https://api.zotero.org/groups/<ZOTERO_GROUP_ID>/`, en-tête `Zotero-API-Key`. Toujours la bibliothèque de groupe, jamais la bibliothèque personnelle.

## Les lectures utiles

- Collections : `GET /collections?format=json&limit=50` — une entrée par collection, `data.key` est l'identifiant stable, `data.name` le nom, `data.parentCollection` la parente (faux pour une racine).
- Items d'une collection : `GET /collections/<key>/items?format=json&limit=50` ; items de premier niveau seulement : `GET /collections/<key>/items/top`.
- Note complète d'un item : `GET /items/<key>?format=json`, le texte vit dans `data.note`.
- Les notes sont du HTML (`<h1>`, `<p>`, `<em>`…) : retirer les balises pour lire, les garder intactes pour comparer au gabarit.
- Compter les items d'une collection : la liste des collections ne porte aucun compte, lire l'en-tête `Total-Results` d'un `GET /collections/<clé>/items/top?limit=1`. Pour dénombrer la bibliothèque entière, paginer `GET /items?format=json&limit=100&start=N` (notes, pièces jointes et documents compris) : `items/top` ne rend que les parents.
- Enfants d'un item (notes narratives attachées, pièces jointes) : `GET /items/<clé>/children?format=json&limit=100`, `includeTrashed=1` pour inclure la corbeille. Une narration paraît vide tant que ses enfants n'ont pas été lus.
- Journal des suppressions : `GET /deleted?since=1` rend les **clés** des collections et items supprimés depuis cette version, jamais leur contenu — une bibliothèque d'apparence complète peut avoir perdu son historique, et une corbeille vide rend la suppression définitive.

### Résoudre le slug d'une inscription en clé d'item

Le cache d'assertions nomme son inscription par un **slug** (le nom de fichier du `.md` sans extension), Zotero par une **clé d'item** : le pont se lit dans la bibliothèque, jamais dans une table tenue à la main. Prendre les parents de la collection du corpus final (`GET /collections/<clé>/items/top`, paginé par `start`), puis pour chacun ses enfants (`GET /items/<clé>/children`) : le slug est le `filename` de la pièce jointe `.md` sans extension. Contrôler que chaque slug du cache trouve exactement un parent et qu'aucun parent ne reste sans slug ; un compte qui ne tombe pas juste signale une inscription sans pièce jointe ou un doublon de nom, et la registration s'arrête là plutôt que de créer des chunks orphelins.
La pièce jointe est un **enfant** de l'inscription : chercher un slug parmi les `items/top` ne rend rien, et conclure à l'absence du document serait faux.

## Les pièges

- Ne jamais recopier une clé de collection à la main d'un appel à l'autre : une clé mal retranscrite renvoie un 404 indistinguable d'une collection absente. Construire le dictionnaire nom → clé dans le même programme et piocher dedans.
- Le gabarit de vague crée des collections homonymes de part et d'autre (« Narratives », « Assertions » et « Chunks » existent sous « 1 - Avant Kumu » comme sous « 2 - Apres Kumu ») : viser une sous-collection par sa clé, jamais par son nom seul — une lecture sur l'homonyme de l'autre côté rend une collection vide ou étrangère.
- Une lecture `collections/<clé>/items?limit=50` mêle parents et pièces jointes et s'arrête net au plafond : une collection de 26 inscriptions et 24 pièces jointes rend exactement 50 entrées, et les items au-delà paraissent dépourvus de `.md`. Toute conclusion sur la présence ou l'absence d'une pièce jointe se prend sur une lecture paginée (`limit=100` puis `start`), item par item par `/children`, jamais sur un lot unique — un faux écart de tagging part ensuite dans le compte rendu remis à l'enquêteur.
- `ZOTERO_GROUP_ID` est l'ID numérique du groupe, jamais son nom ou son slug : un slug dans l'URL renvoie 400 « Invalid group ID ». L'ID numérique se lit sur la page du groupe (zotero.org/group/<slug>) ou par `/users/<userID>/groups` avec la clé API.
- Le `zotero.sqlite` local (`~/Zotero/`) n'est qu'un instantané de synchronisation : ses identifiants numériques (`collectionID`) ne sont pas les clés de l'API, et son état peut prendre du retard sur la bibliothèque de groupe. L'API est la source de vérité ; l'instantané ne sert qu'à l'exploration en lecture, jamais à écrire. Seule exception : la table `groups` (`groupID`), qui porte bien l'identifiant numérique attendu par l'API.
- Une section de note encore en italique `<em>` ou entre `<...>` est un placeholder du gabarit, pas du contenu : diagnostiquer rempli/vide section par section avant de reprendre une vague, et le dire à l'enquêteur.
- Dans un script qui itère, ne jamais réutiliser le nom de la variable qui porte la clé API : une boucle `for key, url in ...` écrase la clé et l'API répond ensuite 403 « Invalid key ». Nommer les secrets distinctement (`ZKEY`).

## L'écriture

Les dépôts (cadrage, inscriptions, narrations) passent par la même API en écriture, avec gestion de version par item. Le gestuel de dépôt d'une pièce jointe fichier :

1. Créer l'item attachment **sans** `filename`/`md5` préremplis (sinon l'autorisation d'upload échoue en 412) : `POST /items` avec `itemType: attachment`, `linkMode: imported_file`, `parentItem`, `title`, `contentType` (ex. `text/markdown`), `charset: utf-8`.
2. Autorisation d'upload : `POST /items/<key>/file` en **form-encoded** (`md5`, `filename` URL-encodé, `filesize`, `mtime`, `zip=0`) avec en-tête `If-None-Match: *`. La réponse porte `url`, `contentType`, `prefix`, `suffix`, `uploadKey`.
3. Upload S3 : `POST` sur `auth['url']` du corps `prefix` + contenu binaire + `suffix`, avec le `Content-Type` fourni (qui inclut la boundary — ne pas en fabriquer une).
4. Enregistrement : `POST /items/<key>/file` en **form-encoded** `upload=<uploadKey>&md5=<md5>` avec `If-None-Match: *` → 204.
5. Vérifier par `GET /items/<key>/file` (200 = le fichier est servi) et comparer octet par octet au fichier local.

### Les pièges d'écriture

- `POST /items` traite **10 items par requête** au maximum : au-delà, la réponse compte les succès sans créer les excédents. Découper les dépôts en lots de 10.
- Le champ éditeur d'un `report` est `institution`, jamais `publisher` (rejeté en 400 : « 'publisher' is not a valid field for type 'report' »).
- Réponse de `POST /items` : lire `success` (`{index: "KEY"}`, des chaînes), pas `successful` (le même index y pointe vers l'objet complet — l'indexer comme une chaîne lève une erreur de type).
- `PUT /items/<key>` exige l'objet `data` **complet** de l'item, pas le seul champ modifié (400 sinon) ; porter `If-Unmodified-Since-Version` à la version courante.
- `DELETE /items/<key>` exige aussi `If-Unmodified-Since-Version` à la version **courante** de l'item (412 avec une version périmée).
- Une pièce jointe au `filename` et au `md5` nuls est un envoi échoué resté accroché à son parent : taguée `narragoRAG`, elle compte pour un document de plus et brouille les inventaires. Avant de la mettre à la corbeille (`DELETE`, récupérable), vérifier que ces deux champs sont bien vides et qu'un autre attachment du même parent porte le fichier réel.

Seuls des fichiers texte (`.md`, `.json`) sont joints — jamais de PDF binaire (l'espace de stockage en ligne est limité) ; le PDF d'une inscription convertie par MinerU se supprime après dépôt du `.md`.

## Les citations natives dans les notes

Les notes de la chaîne portent des **chips de citation Zotero natifs** (la forme que produit « Insérer une citation » dans l'éditeur de notes) : `<span class="citation" data-citation="…">`, registre CSL `data-citation-items` sur le `<div>` racine de la note porteuse. Deux niveaux, deux cibles : le chip d'une note narrative pointe un item **Assertion** (jamais un chunk, jamais une inscription) ; le chip de la note enfant d'une assertion pointe un **Chunk** (jamais une inscription), la chaîne vers l'inscription passant par la relation `dc:relation` du chunk — quatre étages, trois liens : narration → chip → Assertion → chip → Chunk → connexe → inscription. Ce gestuel, les codes de faute et le contrôle en chaîne à trois sauts ne vivent pas ici : ils vivent dans la skill Conduire la vague, référence `enquete-vague/references/citations-narration.md`.
