# Créer les chunks de la narration

Gestuel de création des chunks Zotero de la vague (étape 9, entre l'extraction des assertions et la rédaction). La narration ne cite plus les inscriptions directement : chaque affirmation renvoie à un **chunk**, lui-même lié à l'inscription du corpus final. Le script `chunk.py` du dossier `tools/` de la distribution est le pivot déterministe de la chaîne affirmation → assertion → chunk → chip : trois passes autour du cache `chunk.json` (localisation, extraction, registration), l'entrée du flux restant le JSON d'assertions.

## Le chunk Zotero

Un chunk est un item Zotero dédié :

- itemType **document**, titre **« Chunk N »** — la numérotation suit la suite des chunks existants de la collection, jamais depuis zéro ;
- déposé dans la sous-collection **« Chunks »** de la vague (sous « Narratives », sous « 1 - Avant Kumu » de « 3 - Narration & Graphe ») ;
- portant les **mêmes métadonnées** que l'inscription citée (créateurs, champ `extra` « Type Narragora », date et éditeur si présents) — le rendu du chip reste celui de l'inscription ;
- lié à l'inscription par la relation **« connexe »** (`dc:relation`, visible des deux côtés) ;
- portant une **note enfant** avec la citation exacte en blockquote et la localisation (« Localisation : p. 12 »).

La chaîne tient d'un bout à l'autre : affirmation → assertion extraite → chunk → chip de citation pointant le chunk ; le chunk renvoie à l'inscription, l'inscription vit dans le corpus final.

## Le JSON d'assertions

Le flux consomme une liste plate d'assertions au schéma strict, le cache `assertion.json` alimenté par l'extraction (gestuel : [narration-corpus.md](narration-corpus.md)) :

```json
[
  {
    "inscription_key": "ABCD1234",
    "citation": "le texte exact cité, verbatim, ponctuation comprise",
    "localisation": "p. 12",
    "assertion": "ce que le passage atteste"
  }
]
```

- `inscription_key` : la clé de l'inscription du corpus final d'où l'assertion est extraite ;
- `citation` : **obligatoire** — le texte exact cité, copié verbatim du document, jamais reformulé ; c'est lui qui alimente le chunk ;
- `localisation` : **obligatoire** — la page du document d'origine (ou la section à défaut) ;
- `assertion` : ce que l'affirmation retiendra du passage.

Une seule assertion sans citation ou sans localisation **rejette le lot entier** : aucune création partielle. (L'objet `{"assertions": [...]}` est aussi accepté.)

## L'appel du flux

```bash
python3 tools/chunk.py localisation --group <valeur du .env> --corpus <clé du corpus final> --assertion-json assertion.json --chunk-json chunk.json
python3 tools/chunk.py extraction --group <valeur du .env> --collection <clé Chunks de la vague> --chunk-json chunk.json
python3 tools/chunk.py registration --group <valeur du .env> --collection <clé Chunks de la vague> --corpus <clé du corpus final> --chunk-json chunk.json
```

- le script s'appelle par son chemin dans le clone d'installation du poste (dossier `tools/` de la distribution, `~/.narragora/narragora/"Hermes Agent/profil-narragora/tools/"`), comme les autres outils de vague — il ne s'installe pas dans le dépôt de l'enquête ;
- l'ordre se tient dans ce sens : la registration n'a des chunks à enregistrer qu'après la localisation (les passages du corpus appuyant chaque assertion, statut « localise » dans le cache) puis l'extraction (la collection « Chunks » relue, les chunks existants fusionnés au cache, statuts « cree » ou « deja_present ») ;
- `--group` : l'identifiant du groupe Zotero, la valeur du `.env` du profil ;
- `--collection` : la clé de la sous-collection « Chunks » de la vague (extraction et registration) ;
- `--corpus` : la clé de la collection « 2 - Enquete & Corpus final » (la localisation balaye déterministement ses `.md`, la registration vérifie chaque inscription avant création) ;
- `--chunk-json` : le cache `chunk.json`, pivot du flux (défaut : `./chunk.json`) ;
- la clé API se lit du `.env` du profil (`ZOTERO_API_KEY`), **jamais affichée**, jamais codée en dur ;
- `--json` en option, pour une sortie structurée avec les clés des chunks.

## Ce que le flux garantit

- pré-validation du lot entier **avant** toute écriture (passe de registration) : un seul chunk fautif rejette le lot entier, exit 1, aucune création partielle ;
- chaque inscription vérifiée contre la collection du corpus final à la registration : une inscription introuvable ou hors corpus est une erreur de l'assertion ;
- **déduplication exacte** par couple (inscription, citation identique au texte près) : un chunk déjà posé n'est pas recréé, la sortie est idempotente ;
- **numérotation à la suite** des chunks existants de la collection ;
- copie des métadonnées de l'inscription (créateurs, champ `extra`, date et éditeur si présents) ;
- relation « connexe » (`dc:relation`) **posée des deux côtés**, chunk et inscription ;
- **note enfant** créée sous le chunk : citation exacte en blockquote, localisation en paragraphe ;
- **vérification après création** : le script relit chaque chunk et sa note enfant, tout écart remonte en erreur ;
- codes de sortie : `0` réussite (créations ou idempotent, zéro erreur), `1` échec, `2` erreur d'usage.

## Le contrôle après exécution

1. Relire la sortie : une ligne par chunk (créé / déjà présent / erreur), puis le bilan. **Exit 0 exigé.**
2. Un chunk en erreur **bloque la rédaction** : corriger le JSON d'assertions et relancer la passe — la registration est idempotente, les chunks déjà posés ne se dupliquent pas.
3. Récupérer les clés des chunks créés (elles vivent dans le cache `chunk.json`, la sortie `--json` les affiche) : les chips de citation les citent, leur CSL JSON alimente le registre des notes (gestuel : [citations-narration.md](citations-narration.md)).
4. **Sauvegarder le cache `chunk.json`** : il alimente le peuplement (argument `--chunk-json chunk.json` de `individu.py extraction`, le raccord vit dans la skill Piloter Kumu). Le gestuel : fichier (JSON) déposé avec les autres fichiers de travail de la vague, jamais dans le dépôt git de l'enquête tant que la vague n'est pas clôturée.

## La reprise d'une narration à l'ancienne doctrine

Une narration dont les chips pointent l'inscription directement (doctrine antérieure) se migre vers la chaîne chunks sans réécriture de zéro :

1. **Inventaire des chips** : décoder chaque `data-citation` de chaque note (`unquote` puis JSON, `citationItems[].uris[]`), relever la clé d'inscription visée et le `locator` éventuel. Vérifier chaque clé contre la collection du corpus final : tout chip hors corpus est un écart de doctrine à rendre à l'enquêteur **avant toute écriture**.
2. **Une assertion par chip** : l'affirmation que le chip source devient l'`assertion`, la citation se copie verbatim du `.md` de l'inscription, la localisation se relève dans le document — le `locator` de l'ancien chip n'est qu'un indice de page à vérifier contre la pagination du markdown, jamais une valeur à recopier. Déléguer l'extraction note par note à des sous-agents (gestuel : [narration-corpus.md](narration-corpus.md)), en leur fournissant le relevé chip par chip. Quand le document visé par un chip n'atteste pas l'affirmation (chip pointant la mauvaise inscription), ne pas forcer l'assertion : re-sourcer sur ce que le document atteste réellement, signaler l'écart à l'enquêteur, et ajuster la phrase de la note à la réécriture pour qu'elle dise ce que le chunk atteste.
3. **Créer les chunks** par le flux `chunk.py` (localisation, extraction, registration), puis **réécrire chaque note** : chips remplacés par des chips pointant les chunks, registre CSL repeuplé depuis le CSL JSON des chunks, PUT sur la note existante avec version à jour (gestuel : [citations-narration.md](citations-narration.md)).
4. **Construire le mapping chip → chunk par appariement** : chaque entrée du cache `chunk.json` porte `inscription_key`, `citation` et `localisation`, et les clés Zotero des chunks viennent au fil de la registration — apparier chaque chip après avoir vérifié par paires que les trois champs correspondent entre le lot et le cache, avant de remplacer le moindre chip.

## Le chunk côté « 2 - Apres Kumu »

La consolidation de la v2 peut créer de nouveaux chunks : les assertions issus de la mise à jour passent par le même flux `chunk.py`, vers la collection « Chunks » du côté « 2 - Apres Kumu » (sous « Narratives »). La numérotation et la déduplication y suivent les mêmes règles, chaque chunk restant lié à son inscription du corpus final.

## Le retitrage d'un chunk (correction de numérotation)

Le retrait d'un chunk laisse un trou dans la série (« Chunk 2 » en tête après la perte du « 1 »). La correction privilégiée est **minimale, jamais une renumérotation générale** : décaler le chunk que l'enquêteur désigne dans le trou, tout le reste de la série reste en place. Toujours proposer le retitrage et laisser l'enquêteur arbitrer quel chunk décale.

- relire l'item complet par l'API (GET), modifier uniquement le `title`, puis PUT versionné (`If-Unmodified-Since-Version`) avec le **JSON complet de `data`** — l'API Zotero refuse un PUT partiel (« 'itemType' property not provided ») ; retirer `key` et `version` du corps envoyé ;
- relire l'item après écriture : titre conforme, champ `extra` (Type/Citation Narragora) intact ;
- mettre à jour le cache `chunk.json` (champ `chunk_titre`) — le peuplement (`individu.py extraction`) s'y raccorde par la **clé** du chunk, qui ne change pas ;
- rien d'autre ne bouge : les chips de citation des notes pointent la clé du chunk, pas son titre — la narration n'est pas à réécrire.

## Les pièges

- La citation est **verbatim** : une citation reformulée casse la déduplication exacte et fausse le chunk — la copier du document, ponctuation comprise.
- Ne pas confondre les clés dans l'appel : `--collection` reçoit la collection « Chunks » de la vague, `--corpus` la collection du corpus final — l'inversion rejette toutes les assertions.
- Ne pas créer de chunk à la main quand une passe échoue : corriger le JSON d'assertions et relancer, l'idempotence rend le relancement sûr.
- Un chunk prototype posé à la main (sans ligne « Citation Narragora » dans son `extra`) compte pour la numérotation à la suite mais pas pour la déduplication : la numérotation repart après lui, il ne se recrée ni ne se modifie. Son retrait n'appartient qu'à l'enquêteur ; le retrait propre va dans l'ordre : retirer la relation `dc:relation` côté inscription (GET de l'inscription, retrait de l'URI du chunk de la liste des relations, PUT versionné), puis `DELETE /items/<clé>` versionné de l'item — un DELETE sans retrait préalable de la relation laisse une référence morte côté inscription.
- La ligne « Type Narragora : <libellé> (thsna:<Terme>) » d'une inscription doit rester seule sur sa ligne et close à la parenthèse : tout texte ajouté après (annotation « graine », commentaire) casse le parse du type par le script et rend `inscription_type` null dans le cache `chunk.json` — le raccord ABox du peuplement s'en trouve amputé pour toutes les assertions de cette inscription.
- La clé API ne s'affiche jamais dans la sortie, un compte rendu ou un commit — elle vit dans le `.env` du profil.
- Un trou de numérotation ne se comble pas d'office : la renumérotation générale casse le mapping lot ↔ cache du gestuel de reprise et ouvre des collisions de déduplication — proposer le retitrage minimal d'un seul chunk (section « Le retitrage d'un chunk ») et laisser l'enquêteur choisir lequel.
