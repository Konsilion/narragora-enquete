# Les citations natives dans la narration

Gestuel des chips de citation Zotero dans les notes de la chaîne. Un chip est la forme native de « Insérer une citation » dans l'éditeur de notes Zotero : cliquable, il ouvre l'item cité ; transporté dans un traitement de texte par « Add Note », il reste une citation active. Deux niveaux, deux cibles, aucune exception : le chip d'une note narrative pointe une **Assertion** — jamais un chunk, jamais une inscription —, le chip de la note enfant d'une assertion pointe un **Chunk** — jamais une inscription. Quatre étages, trois liens : narration → chip → Assertion → chip → Chunk → connexe → inscription.

## La forme native

Un chip est un `<span>` portant le payload de citation URL-encodé dans `data-citation`, le texte affiché étant le rendu académique :

```html
<span class="citation" data-citation="<payload>"><span class="citation-item">M. HEBERT, 2024, p. 12</span></span>
```

Le payload est `encodeURIComponent(JSON.stringify(citation))` avec :

```json
{"citationItems": [{"uris": ["http://zotero.org/groups/<ZOTERO_GROUP_ID>/items/<clé de l'item cité>"], "locator": "12", "label": "page"}], "properties": {}}
```

- `uris` : l'URI de l'item cité — la clé de l'**Assertion** dans une note narrative, la clé du **Chunk** dans la note enfant d'une assertion —, forme `http://zotero.org/groups/<ZOTERO_GROUP_ID>/items/<clé>`. Jamais l'URI de l'inscription : la chaîne vers elle passe par la relation `dc:relation` du chunk. Toujours la clé API, jamais un identifiant local ; le champ `id` du format `csljson` porte un préfixe de bibliothèque interne (`<libId>/<clé>`) distinct de l'ID numérique du groupe — les chips se construisent sur `ZOTERO_GROUP_ID` seul.
- `locator` + `label: "page"` : la page, quand l'affirmation renvoie à une page précise — la localisation de l'assertion dans un chip de narration, celle du chunk dans un chip d'assertion. `label` ne s'écrit que si `locator` est présent (c'est la forme exacte de l'éditeur Zotero).
- Le rendu affiché entre parenthèses suit la cascade Zotero : **auteur** > **institution/authority/publisher/websiteTitle** (l'« Organisation ») > **titre entre guillemets français**, suivi de l'année extraite de `date` (premier motif `(19|20)\d{2}`), la page en `p. X` avant la parenthèse fermante. L'assertion comme le chunk recopient les créateurs, la date et l'éditeur de l'inscription : le rendu d'un chip, à l'un ou l'autre niveau, reste celui de l'inscription, il reste lisible. Exemples de rendu : `(M. HEBERT, 2024, p. 12)`, `(Grenoble Alpes Métropole, 2026)`, `(Syndicat mixte du SCoT de la GReG, 2017)`, `(« Titre », 2025)` quand aucune organisation n'est disponible.
- Les données CSL de chaque item cité vivent **une seule fois** dans le registre racine de la note porteuse : `<div data-schema-version="9" data-citation-items="<encodeURIComponent(JSON.stringify([...]))>">`. Chaque entrée : `{"uris": [uri], "itemData": <CSL JSON de l'item cité>}` — les assertions citées dans une note narrative, les chunks cités dans la note enfant d'une assertion.
- Le CSL JSON d'un item cité se récupère par `GET /items?format=csljson&itemKey=<clé>` — une requête, une entrée de registre.
- Toute note porteuse de chips a sa racine en `<div data-schema-version="9" data-citation-items="…">` ; une note du gabarit sans chips garde sa racine `<div data-schema-version="9">` seule.

## Les deux niveaux de chips

| Chip | Où il vit | Cible obligatoire | `locator` | Fautes |
|---|---|---|---|---|
| de narration | note narrative, enfant de « Narration vague N - v1 » | item `Assertion` de la vague | localisation de l'assertion | chunk ou inscription (`CHIP_NON_ASSERTION`) ; assertion d'une autre vague (`CHIP_HORS_COLLECTION`) ; assertion sans chunk (`CHIP_SANS_SOURCE`) |
| d'assertion | note enfant de l'item `Assertion` | item `Chunk` de la vague | localisation du chunk | inscription ou assertion (`CHIP_NON_CHUNK`) ; chunk d'une autre vague (`CHIP_HORS_COLLECTION`) |

Un `document` n'a pas de champ HTML : les chips de l'assertion vivent dans sa note enfant, comme sa localisation. Une narration ne cite jamais un chunk ni une inscription ; une assertion ne cite jamais une inscription. Le chemin est unique et vérifiable : chip → chip → `dc:relation`.

Fautes communes, bloquantes : payload non URL-encodé (`CHIP_NON_ENCODE`) ; URI bâtie sur `<libId>/<clé>` au lieu de l'ID de groupe ; `locator` sans `label` ou l'inverse ; entrée de registre manquante (`REGISTRE_MANQUANT`), en trop (`REGISTRE_ORPHELIN`) ou divergente du span (`REGISTRE_DIVERGENT`) ; note à chips sans racine `data-schema-version` ; texte du chip réécrit à la main.

## Le dépôt d'une note narrative

1. Rédiger la note en HTML, chips compris, dans une variable en mémoire ; chaque affirmation porte son chip, construit sur les clés des **Assertions** citées (enregistrées avant la rédaction, gestuel : [chunks-narration.md](chunks-narration.md)).
2. Peupler le registre `data-citation-items` avec le CSL JSON de chaque assertion citée (une entrée par assertion, dédupliquée par URI).
3. Déposer par `POST /items` (itemType `note`, `parentItem` = l'item « Narration vague N - v1 », `note` = le HTML complet).
4. Relire par `GET /items/<key>` : le HTML relu doit être **identique byte-près** au dépôt ; compter les chips et les entrées de registre, puis vérifier **en chaîne, à trois sauts** : chaque chip de narration pointe un item `Assertion` de la vague ; cet item porte dans sa note enfant les chips de ses chunks, et aucune autre cible ; chaque chunk porte sa relation `dc:relation` vers une inscription du corpus final. Au premier dépôt, Zotero réécrit la note (ordre des attributs du `<div>` racine, re-rendu des chips depuis le registre CSL : le texte affiché devient le rendu natif, ex. `“Titre”, 2018, page 3`) — l'identité byte-près ne peut pas se vérifier contre le HTML soumis. Reprendre le HTML **tel que servi par Zotero** (lu par GET, corrigé au besoin), le réécrire par PUT, puis relire : l'écriture devient idempotente et l'identité byte-près tient.
5. Un chip de narration pointant un chunk ou une inscription (ancienne doctrine) est une erreur à **signaler**, pas à écrire : c'est `CHIP_NON_ASSERTION`. Une assertion visée sans chunk est `CHIP_SANS_SOURCE` : elle n'est pas citable et ne reçoit aucun chip.

## Le dépôt de la note d'assertion

L'item Assertion est un `document` : son `extra` porte `Type Narragora : Document (thsna:Document)`, `Assertion Narragora : <phrase>` et `Inscription : <slug>` ; sa note enfant porte `<p>Localisation : …</p>`, les chips de ses chunks et le registre `data-citation-items` — un `document` n'a pas de champ HTML. `assertion.py registration` déroule les étapes ci-dessous et relit chaque assertion après écriture.

1. Déposer l'item par `POST /items` dans la collection `Assertions` (`1 - Avant Kumu/Narratives/Assertions`), créateurs, date et éditeur recopiés de l'inscription.
2. Déposer sa note enfant : chips construits sur les clés de ses `chunk_keys`, registre peuplé du CSL JSON de chaque chunk, localisation en paragraphe.
3. Relire : les chips citent exactement les clés des `chunk_keys` de l'assertion, le registre couvre chaque URI sans orphelin, la localisation est présente. Une assertion sans chunk n'est pas citable : elle porte le tag `non-sourcée` et ne reçoit aucun chip de narration.

## La migration des notes d'une vague (remplacement des chips)

Réécrire une note existante dont les chips changent de cible (migration vers la chaîne à quatre étages, consolidation) est un PUT du `data` complet, pas un POST : GET de la note pour l'objet et sa version, remplacement du champ `note` et des seuls spans de chips, PUT avec `If-Unmodified-Since-Version`. Le corps textuel hors chips et registre doit rester **byte-identique** — remplacer les spans un à un par substitution d'intervalles, en amont de tout déplacement d'indice (remplacer du dernier au premier), et repeupler le registre `data-citation-items` en une seule substitution. Un chip de narration qui visait un chunk ou une inscription se remplace par un chip visant l'**Assertion** qui porte ce chunk ; un chip d'assertion qui visait une inscription se remplace par un chip visant le **Chunk**. Puis relire : le HTML servi doit être byte-identique au HTML soumis, la version incrémentée.

## Les pièges

- Ne pas confondre les **deux cibles** : un chip de note narrative cite l'**Assertion**, un chip de note d'assertion cite le **Chunk** ; ni l'un ni l'autre ne cite l'inscription, la chaîne vers elle passant par la relation `dc:relation` du chunk. Un chip de narration monté sur un chunk ou une inscription est `CHIP_NON_ASSERTION` ; un chip d'assertion monté sur une inscription est `CHIP_NON_CHUNK` — erreurs à signaler, jamais à écrire.
- Le `data-citation` est **URL-encodé** (`encodeURIComponent`), pas du JSON brut : un payload non encodé casse le HTML de la note entière.
- Le registre `data-citation-items` vit sur le `<div>` racine et uniquement là : Zotero ne le lit que depuis un `div[data-schema-version]` de premier niveau. Une note qui n'a pas cette racine se voit ajouter le wrapper par le dépôt, jamais en cours de route.
- Ne pas réécrire le HTML du rendu du chip après coup : Zotero re-rend le chip à l'affichage depuis le registre CSL ; le texte entre `<span class="citation-item">` est le rendu natif.
- `POST /items` traite 10 items par requête au maximum (voir le gestuel API général).
- Les chips multi-citations (plusieurs `citationItems` dans un même payload) se séparent par `;` dans le rendu ; chaque item garde son URI propre.
- Toujours vérifier, après dépôt, que la version de l'item a changé et que le HTML relu est identique : un PUT partiel ou une version périmée écrase silencieusement des chips (gestuel de version par item : `If-Unmodified-Since-Version`).
