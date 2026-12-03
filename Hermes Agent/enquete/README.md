# Le miroir de maintenance du dépôt officiel

Le dossier `Hermes Agent/enquete/` est la zone libre du dépôt officiel Narragora, l'appropriation propre de cette enquête qu'est le dépôt officiel lui-même (voir la documentation, section Hermes Agent, page [L'appropriation d'une enquête](../../Bases%20de%20connaissance/Documentation/docs/pages/ressources/hermes-agent/profil-enquete/index.md)). L'équipe du dépôt y a déposé les skills de maintenance du dispositif (documentation, ontologies, outillage), lues par le profil commun installé sur le poste du mainteneur.

## Les skills de maintenance

- `skills/narragora-docs` : l'écriture et la vérification des pages du site de documentation.
- `skills/audit-documentation` : l'audit de cohérence complet de la documentation.
- `skills/narragora-git` : le travail sur le dépôt officiel et la pile ontologique.
- `skills/narragora-lightrag` : le déploiement et la gestion de la stack Docker du poste.
- `skills/narragora-hindsight` : le déploiement et la gestion du service Hindsight.

Les outils de maintenance vivent dans `tools/` : `recenser-commits.py` (ABox d'introspection), `ttl_to_graph_multi.py` (graphe du pont), `controler-derive-profil.py` (contrôle de dérive des profils installés).

## Le gestuel du mainteneur

Le mainteneur travaille avec le même profil commun que tous, son droit d'écriture sur le dépôt officiel se gère côté GitHub. Le dépôt officiel se maintient dans le clone permanent `~/.narragora/narragora/`, chaque passe se valide par un build strict. Le push passe par un askpass temporaire qui lit `~/.github-token`, jamais par une ligne de commande. Le template officiel des enquêtes (dépôt Konsilion/narragora-enquete) vit dans son clone permanent `~/.narragora/narragora-enquete/`, conduit selon la même procédure multi-dépôts. Le token GitHub ne se colle jamais dans le chat ni dans un fichier de distribution.
