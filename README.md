# Enquête Narragora

> **Ce README est la fiche de présentation de l'enquête.** Créé depuis le template officiel des enquêtes, il porte uniquement les trois axes de l'enquête : territoire, temporalité, thématique. Le profil Enquête les y consigne au cadrage, l'enquêteur les valide. Les vagues ne s'y consignent pas, elles se lisent dans leurs traces : commits, corpus, narrations, `individus.ttl`, `commits.ttl`. Seuls les dossiers `TBox/`, `ABox/` et `RAG/` sont propres au dispositif, le reste du dépôt vous appartient.

Ce dépôt est le dépôt Git d'une enquête Narragora. Il est cloné dans `~/.narragora/enquetes/<nom-enquete>/` à l'ouverture de l'enquête (voir [Ouvrir une enquête](https://konsilion.github.io/Narragora/ressources/hermes-agent/profils-enquete/ouvrir-enquete/)).

Il est conduit par le profil Enquête de Hermes Agent, dont le dossier de travail est la racine de ce dépôt. La documentation complète du dispositif vit dans le dépôt officiel de Narragora, elle ne voyage pas dans les dépôts d'enquête.

## Contenu du dépôt

| Chemin | Rôle |
|---|---|
| `TBox/`, `ABox/` | Le paquet ontologique de l'enquête (le pont et ses imports, le thésaurus, les ABox `commits.ttl` et `individus.ttl`) |
| `RAG/` | L'instance LightRAG de l'enquête, corpus mutualisé entre les membres (voir son [README](RAG/README.md)) |

## Le paquet ontologique

Le paquet vit à la racine du dépôt, en deux dossiers. Chaque enquête repart de la même TBox que le dépôt officiel, le pont `TBox/narragora-ontologie.ttl` et ses imports épinglés dans `TBox/Imports/`.

- `ABox/commits.ttl` : l'ABox d'introspection du dépôt. Le script `git2commits.py` (outils du profil Enquête) la régénère depuis `git log`.
- `ABox/individus.ttl` : le vocabulaire et les individus des vagues d'enquête. Toute saisie y est additive, une vague ne retire rien.
- `ABox/Thesaurus/thesaurus-narragora.ttl` : le thésaurus de Narragora, fichier de données. Il se charge à côté du pont dans Protégé, jamais importé par lui.

## Le corpus RAG

Le dossier `RAG/` porte l'instance LightRAG de l'enquête. Le corpus mutualisé voyage avec le dépôt, les vecteurs vivent dans le Qdrant du poste. Le gestuel complet vit dans le [README du dossier](RAG/README.md).
