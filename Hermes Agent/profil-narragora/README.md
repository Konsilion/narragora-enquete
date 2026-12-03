# Profil narragora

Le profil narragora est le compagnon d'enquête de Narragora, le profil commun à toutes les enquêtes. Un profil installé correspond à une enquête, son dossier de travail est le dépôt Git de l'enquête, créé depuis le template officiel des enquêtes et cloné dans `~/.narragora/<nom-enquete>/`. Il conduit la vague d'enquête de bout en bout, de la stratégie au graphe Kumu, étapes 0 à 6, et exploite sa mémoire long terme Hindsight (port retenu au déploiement, 8888 par défaut).

Le profil est auto-porteur. À l'initialisation d'une enquête, il vérifie si les conteneurs nécessaires existent déjà (Qdrant, Hindsight, LightRAG, réseau commun), les crée s'ils sont absents, s'y connecte s'ils sont présents. Plusieurs enquêtes simultanées partagent la même stack, nommée narragora-stack.

## Installation

Un profil par enquête, le profil s'installe donc sous le nom de l'enquête, choisi par l'utilisateur. Dans un clone du dépôt officiel de Narragora :

```bash
hermes profile install "Hermes Agent/profil-narragora" --name <nom-enquete>
```

Le manifest porte le nom générique `narragora`, l'option `--name` installe le profil sous le nom de l'enquête, et son allowlist `distribution_owned` limite l'import aux fichiers de la distribution (les dossiers `tools/` et `kumu/` portés par la documentation restent hors de l'installation). À l'installation, le profil reçoit le bloc modèle du profil qui l'installe (le profil Default de Hermes), il tourne dès sa création sur le modèle du poste (le fournisseur et le modèle actifs de `narragora-config.yaml`), au niveau de raisonnement high (surcharge `agent.reasoning_overrides` appliquée avec le bloc modèle). La clé API du fournisseur vit dans le `.env` du profil, assemblé à l'installation. Chacun peut ensuite régler un autre modèle ou un autre niveau à la main (`hermes model`). Le dépôt de l'enquête (créé ou rejoint) devient le dossier de travail du profil, fixé par la clé officielle `terminal.cwd` sur le clone `~/.narragora/<nom-enquete>/`, l'instance LightRAG de l'enquête tourne sur le port attribué à la création, distinct de 9621, dans la stack du poste.

## Les clés

Les clés des services (MISTRAL_API_KEY, OLLAMA_API_KEY, OPENROUTER_API_KEY, BRAVE_SEARCH_API_KEY, ZOTERO_API_KEY et ZOTERO_GROUP_ID, MINERU_API_KEY, CRAWL4AI_API_TOKEN) vivent dans le `.env` du profil, jamais dans le chat. Les réglages LLM (fournisseur, endpoint, modèle par application) se pilotent dans `narragora-config.yaml` à la racine de la distribution, appliqué par `tools/llm-config.py`.
