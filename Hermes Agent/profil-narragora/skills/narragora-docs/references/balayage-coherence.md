# Le balayage de cohérence de la documentation

Le chantier « vérifier que la documentation est cohérente » (chemins périmés, doublons, doctrine divergente) se conduit en passes systématiques, jamais page par page au fil de la lecture. Chaque passe grep tout `docs/` en excluant `site/`, `.git/`, `.cache` et l'ABox `commits.ttl` (faits historiques auto-générés, piège 1 des pièges d'édition).

## Les passes

1. **Chemins périmés.** Grep chaque ancien nom de dossier ou de dépôt devenu local. Cibles retirées le 03/12/26, `officiel/narragora`, `officiel/enquete-template`, `enquete-template`, `enquetes/`, `~/.narragora/enquete/`. Cibles historiques, `narragora-documentation` et tout ancien nom de clone. Les URL GitHub (`Konsilion/narragora-enquete`) restent valides, seuls les chemins locaux comptent. Inclure les blocs fence ` ```text `, un renommage recâble la prose et oublie l'arbre de dossier en bloc (piège 18).
2. **Comptes en prose.** Grep les formes numérales (« huit skills », « les trois scripts ») et les confronter au réel : compter les `skills/` de la distribution visée, pas la phrase. Reformuler sans chiffre (piège 11).
3. **Doctrine des clés et secrets.** Grep les localisations de secrets citées (`.hermes/.env`, `.env du profil`, `.env` de la stack) : une seule doctrine fait foi, les pages de branchement des services sont les reste-feux typiques d'une doctrine déplacée.
4. **Phrases fausses corrigées.** Grep l'ancienne phrase exacte de tout chantier de correction passé — elle revit dans les pages sœurs et les gabarits (pièges 6-8).
5. **Liens relatifs.** Vérifier par programme : résoudre chaque cible `](... ` relative au dossier de la page, cible inexistante = lien mort. Pour les fichiers embarqués par inclusion, résoudre depuis la **page d'embarquement**, pas depuis le fichier source (piège 16).
6. **Rendu des pages d'embarquement.** Sonder le HTML servi : le fichier inclus vit entier dans un unique `<pre>` (fence 5 accents), sa première et sa dernière ligne s'y lisent (piège 19). Le build strict ne détecte aucune de ces casses.

## Les pièges du balayage lui-même

- Sonder le HTML servi sur une phrase **unique au fichier embarqué** (sa ligne `description:` du frontmatter), jamais sur sa première phrase de prose : la page d'embarquement la reprend souvent en introduction, et le test croit à une fuite là où c'est la prose de la page (piège 20 des pièges d'édition, [pieges-edition.md](pieges-edition.md)).
- Le build est incrémental : un balayage qui passe sur `site/` sans purge préalable sonde un site périmé. Purger `site/`, rebuild complet, puis sonder.
- Une « dérive » constatée entre la source et une copie installée se lit d'abord en direction : une copie strictement en retard (aucune ligne propre à la copie) est un rattrapage par `hermes profile update`, pas un tranchage — la règle vit dans la skill narragora-git.

## Clôture

Toute correction du balayage suit la procédure de chantier du SKILL.md : grep de l'ancienne phrase sur tout le dépôt avant commit, build strict complet après purge, état servi vérifié. Un balayage qui corrige révèle souvent trois classes de défauts d'un coup — un commit par chantier reste la règle, mais un balayage complet et ses corrections forment un seul chantier éditorial s'ils ne se décomposent pas naturellement.
