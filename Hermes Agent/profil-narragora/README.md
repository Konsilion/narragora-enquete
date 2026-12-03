# Profil Narragora

Le profil Narragora est le compagnon d'enquête du poste, commun à toutes les enquêtes. Il s'installe une seule fois, sous le nom `narragora`, et porte l'ensemble du dispositif : la stack, les services, les dépôts et toutes les enquêtes. Son dossier de travail est `~/.narragora/` ; chaque enquête est un dépôt Git sous cette racine, créé depuis le template officiel des enquêtes et cloné dans `~/.narragora/<nom-enquete>/`. Il conduit la vague d'enquête de bout en bout, de la stratégie au graphe Kumu, étapes 0 à 6, et exploite la banque mémoire Hindsight `hermes-narragora` (port retenu au déploiement, 8888 par défaut).

Le profil est auto-porteur. À l'ouverture d'une enquête, il vérifie si les conteneurs nécessaires existent déjà (Qdrant, Hindsight, LightRAG, réseau commun), les crée s'ils sont absents, s'y connecte s'ils sont présents. Plusieurs enquêtes simultanées partagent la même stack, nommée `narragora`.

## Installation

Un seul profil pour tout le poste, installé une fois sous le nom `narragora`. Dans un clone du dépôt officiel de Narragora :

```bash
hermes profile install "Hermes Agent/profil-narragora" --name narragora
```

La forme non interactive de l'agent, avec `-y` et `CRAWL4AI_API_TOKEN` exporté depuis le `.env` de la stack, vit dans la skill Gérer le profil et les enquêtes.

Le manifest porte le nom `narragora`, l'option `--name narragora` fixe le nom du profil installé, et son allowlist `distribution_owned` limite l'import aux fichiers de la distribution (les dossiers `tools/` et `kumu/` portés par la documentation restent hors de l'installation). À l'installation, le profil reçoit le bloc modèle du profil qui l'installe (le profil Default de Hermes), il tourne dès sa création sur le modèle du poste (le fournisseur et le modèle actifs de `narragora-config.yaml`). Le modèle et le niveau de raisonnement sont à l'appréciation de l'utilisateur, réglés dans son bloc `profils_hermes` par `llm-config.py` ou à la main par `hermes model`, le fichier livré montrant l'état du poste qui l'a produit. La clé API du fournisseur vit dans le `.env` du profil, assemblé à l'installation. Le dossier de travail du profil est `~/.narragora/`, fixé par la clé officielle `terminal.cwd` ; chaque dépôt d'enquête (créé ou rejoint) vit sous cette racine. L'instance LightRAG de l'enquête tourne sur le premier port libre à partir de 9621, attribué à la création, dans la stack du poste.

## Les clés

Les clés des services (MISTRAL_API_KEY, OLLAMA_API_KEY, OPENROUTER_API_KEY, BRAVE_SEARCH_API_KEY, ZOTERO_API_KEY, MINERU_API_KEY, CRAWL4AI_API_TOKEN) vivent dans le `.env` du profil, jamais dans le chat. L'identifiant de la bibliothèque Zotero de groupe, `ZOTERO_GROUP_ID`, vit dans le `.env` du `Bibliotheque/RAG/` de chaque dépôt d'enquête, une bibliothèque de groupe par enquête. Les réglages LLM (fournisseur, endpoint, modèle par application) se pilotent dans `narragora-config.yaml` à la racine de la distribution, appliqué par `tools/llm-config.py`.
