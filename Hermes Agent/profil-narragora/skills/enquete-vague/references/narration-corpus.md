# Mobiliser le corpus pour la narration

Gestuel de préparation de la rédaction (étape 9 de la vague) : rapatrier les sources, en extraire les assertions, puis rédiger. S'applique dès que le corpus final dépasse ce qu'une seule lecture en contexte peut couvrir (à partir de ~10 inscriptions longues).

## Rapatrier les pièces jointes Markdown

1. Lister les items top-level de « 2 - Enquete & Corpus final » (`GET /collections/<key>/items/top`), puis leurs enfants (`GET /items/<key>/children`) : chaque inscription porte son `.md` en attachment `imported_file` de type `text/markdown`.
2. Télécharger par `GET /items/<attachmentKey>/file`, un fichier par inscription, nommé `<clé inscription>.md` dans le répertoire temporaire de session — jamais dans le dépôt de l'enquête.
3. Récupérer dans la même passe le CSL JSON de chaque inscription (`GET /items?format=csljson&itemKey=<clés>` par lots de 10) et le stocker en fichier. Le registre des notes cite désormais les **chunks** : le CSL JSON des chunks se récupère de la même façon, par lots de 10 sur les clés des chunks, une fois ceux-ci créés (le gestuel de création vit dans [chunks-narration.md](chunks-narration.md)).

### Pièges

- Boucler le téléchargement en try/except par fichier : un attachment dont l'upload a échoué sert un 404 sur `GET /items/<key>/file` alors que l'item existe. Ne pas conclure que la pièce jointe est perdue — regarder les autres attachments du même parent : les tentatives d'upload ratées laissent des items attachments résiduels sans fichier, et le bon `.md` est un doublon homonyme (vérifier par le téléchargement réel).
- Le champ `id` du format `csljson` porte un préfixe de bibliothèque interne (`<libId>/<clé>`) distinct de l'ID numérique du groupe : les URI de chips se construisent toujours sur `ZOTERO_GROUP_ID`, jamais sur ce préfixe.

## Extraire les assertions à grande échelle

Au-delà d'une vingtaine d'inscriptions longues (SCoT, SDAGE, rapports), la lecture intégrale dépasse le contexte d'une session : déléguer l'extraction à des sous-agents en parallèle.

1. Découper le corpus en lots thématiques alignés sur les requêtes de la stratégie (acteurs/gouvernance, planification, gestion intégrée, prospective…), 4 à 9 documents par lot, en nommant explicitement chaque fichier à lire et son rôle dans l'enquête.
2. Demander à chaque sous-agent des **assertions localisées** selon un schéma strict : `inscription_key` (le nom de fichier), `localisation` (page du PDF d'origine si visible dans le Markdown, sinon section), `citation` (**obligatoire** — le texte exact cité, copié verbatim du document, ponctuation comprise ; elle n'est jamais reformulée, c'est elle qui alimentera le chunk), `assertion`, `acteurs`, `date` — plus une synthèse par document. La contrainte : rien ne remonte qui n'est pas dans le document.
3. Rapatrier le JSON de chaque lot dès son retour, par le fichier de sortie du sous-agent (le message de restitution peut être tronqué en tête et queue ; le fichier complet est la source). Parser sans présupposer de l'enveloppe : JSON brut ou bloc ```json, l'ouverture se cherche sur `"assertions"`, la fermeture par équilibrage des accolades hors chaînes.
4. Conserver les lots en fichiers JSON du répertoire temporaire : chaque assertion restant rattachée à sa clé d'inscription, à sa citation exacte et à sa localisation — la citation et la localisation alimentent le chunk, la localisation sert de `locator` au chip.

### Du JSON d'assertions aux chunks

Après l'extraction, le JSON d'assertions alimente le flux `chunk.py` **avant toute rédaction** (localisation, extraction, registration autour du cache `chunk.json`) : les chunks créés (une par assertion, dédupliqués par citation exacte) sont ce que les chips citent. Le gestuel complet vit dans [chunks-narration.md](chunks-narration.md).

### Pièges

- Les documents longs convertis par MinerU conservent la pagination d'origine : exiger la localisation par page dès l'extraction, elle alimente la localisation du chunk puis le `locator` du chip — la retrouver après coup coûte une relecture entière.
- La citation se copie **exactement** du document (verbatim, ponctuation comprise), elle n'est jamais reformulée : une citation reformulée casse la déduplication du script et fausse le chunk.
- **Vérifier programmatiquement chaque citation livrée par un sous-agent contre le `.md` source avant de consommer le lot** : même sous contrainte explicite, un sous-agent rend des citations réassemblées — séparateurs inventés entre items de liste, reformulations légères, intertitres omis. Le test : découper la citation sur la chaîne `[…]` puis sur les sauts de ligne, chaque segment doit se retrouver dans le document à la comparaison près des espaces. Une citation discontinue se répare en collation de segments exacts du document joints par `[…]`, intertitres compris — le `.md` est le document, ses `##` compris.
- **Valider le vérificateur sur une citation connue verbatim avant de croire ses négatifs** : une erreur dans son découpage (classe de caractères au lieu de la chaîne littérale `[…]`) produit des faux écarts qui font réparer des citations saines.
- Un lot volumineux (trois documents de plus de 150 Ko) prend plusieurs minutes de plus que les autres : les sous-agents rendent la main un à un, traiter chaque lot à son retour plutôt que d'attendre l'ensemble.
