# Le miroir de maintenance du dépôt officiel

Le dossier `Hermes Agent/enquete/` est la zone libre du dépôt officiel Narragora, l'appropriation propre de cette enquête qu'est le dépôt officiel lui-même (voir la documentation, section Hermes Agent, page [Enquête focus](../../Bases%20de%20connaissance/Documentation/docs/pages/ressources/hermes-agent/profil-enquete/index.md)). L'équipe du dépôt y a déposé les skills de maintenance du dispositif (documentation, ontologies, outillage), lues par le profil Narragora installé sur le poste du mainteneur.

## Les skills de maintenance

- `skills/narragora-docs` : l'écriture et la vérification des pages du site de documentation.
- `skills/audit-documentation` : l'audit de cohérence complet de la documentation.
- `skills/narragora-git` : le travail sur le dépôt officiel et la pile ontologique.
- Le déploiement et la gestion de la stack Docker du poste vivent désormais dans la distribution : skill `gerer-la-stack` (`Hermes Agent/profil-narragora/skills/gerer-la-stack/`).

Les outils de maintenance vivent dans `tools/` : `recenser-commits.py` (ABox d'introspection), `ttl_to_graph_multi.py` (graphe du pont), `controler-derive-profil.py` (contrôle de dérive des profils installés).

## Le gestuel du mainteneur

Le mainteneur travaille avec le même profil Narragora que tous, son droit d'écriture sur le dépôt officiel se gère côté GitHub. Le dépôt officiel se maintient dans le clone permanent `~/.narragora/narragora/`, chaque passe se valide par un build strict. Le push passe par un askpass temporaire qui lit `~/.github-token`, jamais par une ligne de commande. Le template officiel des enquêtes (dépôt Konsilion/narragora-enquete) vit dans son clone permanent `~/.narragora/narragora-enquete/`, conduit selon la même procédure multi-dépôts. Le token GitHub ne se colle jamais dans le chat ni dans un fichier de distribution.
