# Les citations natives dans la narration

Gestuel des chips de citation Zotero dans les notes narratives. Un chip est la forme native de « Insérer une citation » dans l'éditeur de notes Zotero : cliquable, il ouvre l'item cité ; transporté dans un traitement de texte par « Add Note », il reste une citation active. La narration s'appuie dessus pour sa contrainte de renvoi : chaque affirmation porte son chip, chaque chip pointe un **chunk** de la collection « Chunks » de la vague — jamais l'inscription directement, la chaîne vers l'inscription passant par la relation « connexe » (`dc:relation`) du chunk.

## La forme native

Un chip est un `<span>` portant le payload de citation URL-encodé dans `data-citation`, le texte affiché étant le rendu académique :

```html
<span class="citation" data-citation="<payload>"><span class="citation-item">M. HEBERT, 2024, p. 12</span></span>
```

Le payload est `encodeURIComponent(JSON.stringify(citation))` avec :

```json
{"citationItems": [{"uris": ["http://zotero.org/groups/<ZOTERO_GROUP_ID>/items/<clé du chunk>"], "locator": "12", "label": "page"}], "properties": {}}
```

- `uris` : l'URI du **chunk** cité, forme `http://zotero.org/groups/<ZOTERO_GROUP_ID>/items/<clé du chunk>` — jamais l'URI de l'inscription directement : le chip cite le chunk, la chaîne vers l'inscription passe par la relation `dc:relation` du chunk. Toujours la clé API, jamais un identifiant local ; le champ `id` du format `csljson` porte un préfixe de bibliothèque interne (`<libId>/<clé>`) distinct de l'ID numérique du groupe — les chips se construisent sur `ZOTERO_GROUP_ID` seul.
- `locator` + `label: "page"` : la page, quand l'affirmation renvoie à une page précise (la localisation du chunk). `label` ne s'écrit que si `locator` est présent (c'est la forme exacte de l'éditeur Zotero).
- Le rendu affiché entre parenthèses suit la cascade Zotero : **auteur** > **institution/authority/publisher/websiteTitle** (l'« Organisation ») > **titre entre guillemets français**, suivi de l'année extraite de `date` (premier motif `(19|20)\d{2}`), la page en `p. X` avant la parenthèse fermante. Le chunk porte les mêmes créateurs et la même date que l'inscription : le rendu d'un chip pointant un chunk reste celui de l'inscription, il reste lisible. Exemples de rendu : `(M. HEBERT, 2024, p. 12)`, `(Grenoble Alpes Métropole, 2026)`, `(Syndicat mixte du SCoT de la GReG, 2017)`, `(« Titre », 2025)` quand aucune organisation n'est disponible.
- Les données CSL de chaque chunk cité vivent **une seule fois** dans le registre racine de la note : `<div data-schema-version="9" data-citation-items="<encodeURIComponent(JSON.stringify([...]))>">`. Chaque entrée : `{"uris": [uri], "itemData": <CSL JSON du chunk>}`.
- Le CSL JSON d'un chunk se récupère par `GET /items?format=csljson&itemKey=<clé du chunk>` — une requête, une entrée de registre.
- Toute note porteuse de chips a sa racine en `<div data-schema-version="9" data-citation-items="…">` ; une note du gabarit sans chips garde sa racine `<div data-schema-version="9">` seule.

## Le dépôt d'une note narrative

1. Rédiger la note en HTML, chips compris, dans une variable en mémoire ; chaque affirmation porte son chip, construit sur les clés des **chunks** cités (créés avant la rédaction, gestuel : [chunks-narration.md](chunks-narration.md)).
2. Peupler le registre `data-citation-items` avec le CSL JSON de chaque chunk cité (une entrée par chunk, dédupliquée par URI).
3. Déposer par `POST /items` (itemType `note`, `parentItem` = l'item « Narration vague N - v1 », `note` = le HTML complet).
4. Relire par `GET /items/<key>` : le HTML relu doit être **identique byte-près** au dépôt ; compter les chips et les entrées de registre, puis vérifier **en chaîne** : chaque chip pointe un chunk de la collection « Chunks » de la vague ; chaque chunk porte sa relation `dc:relation` vers une inscription ; chaque inscription cible vit dans le corpus final. Au premier dépôt, Zotero réécrit la note (ordre des attributs du `<div>` racine, re-rendu des chips depuis le registre CSL : le texte affiché devient le rendu natif, ex. `“Titre”, 2018, page 3`) — l'identité byte-près ne peut pas se vérifier contre le HTML soumis. Reprendre le HTML **tel que servi par Zotero** (lu par GET, corrigé au besoin), le réécrire par PUT, puis relire : l'écriture devient idempotente et l'identité byte-près tient.
5. Un chip pointant une inscription directement (ancienne doctrine) est une erreur à **signaler**, pas à écrire : un chunk absent de la chaîne, ou une inscription citée sans chunk, est un échec de la contrainte de renvoi.

## La migration des notes d'une vague (remplacement des chips)

Réécrire une note existante dont les chips changent de cible (migration vers les chunks, consolidation) est un PUT du `data` complet, pas un POST : GET de la note pour l'objet et sa version, remplacement du champ `note` et des seuls spans de chips, PUT avec `If-Unmodified-Since-Version`. Le corps textuel hors chips et registre doit rester **byte-identique** — remplacer les spans un à un par substitution d'intervalles, en amont de tout déplacement d'indice (remplacer du dernier au premier), et repeupler le registre `data-citation-items` en une seule substitution. Puis relire : le HTML servi doit être byte-identique au HTML soumis, la version incrémentée.

## Les pièges

- Ne pas confondre **clé du chunk et clé de l'inscription** dans le payload du chip : le chip cite le chunk, la chaîne vers l'inscription passe par la relation `dc:relation` du chunk, pas par le chip. Un chip monté sur la clé de l'inscription est l'ancienne doctrine, c'est une erreur à signaler, pas à écrire.
- Le `data-citation` est **URL-encodé** (`encodeURIComponent`), pas du JSON brut : un payload non encodé casse le HTML de la note entière.
- Le registre `data-citation-items` vit sur le `<div>` racine et uniquement là : Zotero ne le lit que depuis un `div[data-schema-version]` de premier niveau. Une note qui n'a pas cette racine se voit ajouter le wrapper par le dépôt, jamais en cours de route.
- Ne pas réécrire le HTML du rendu du chip après coup : Zotero re-rend le chip à l'affichage depuis le registre CSL ; le texte entre `<span class="citation-item">` est le rendu natif.
- `POST /items` traite 10 items par requête au maximum (voir le gestuel API général).
- Les chips multi-citations (plusieurs `citationItems` dans un même payload) se séparent par `;` dans le rendu ; chaque item garde son URI propre.
- Toujours vérifier, après dépôt, que la version de l'item a changé et que le HTML relu est identique : un PUT partiel ou une version périmée écrase silencieusement des chips (gestuel de version par item : `If-Unmodified-Since-Version`).
