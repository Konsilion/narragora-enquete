---
name: enquete-crawl4ai
description: "Use when conduire l'étape de collecte de la vague d'enquête, crawler ou scraper le web, ramener une page en Markdown depuis une URL."
metadata:
  hermes:
    requires_toolsets: [terminal]
    required_environment_variables:
      - name: CRAWL4AI_API_TOKEN
        description: Jeton du serveur Crawl4AI du poste
        required_for: l'appel de l'API locale du serveur
---

# Crawler le web avec Crawl4AI

Skill du domaine collecte du profil. Elle porte l'usage du serveur Crawl4AI du poste pour ramener les inscriptions depuis les URLs identifiées à la stratégie. Elle est appelée par la skill Conduire la vague d'enquête à l'étape de collecte, elle ne se substitue pas à elle. Le service appartient à la stack du poste, que le profil crée par la skill Gérer la stack si elle est absente.

## Ce que fait l'agent

1. Il vérifie le serveur avant de s'en servir, puis il ramène le contenu des URLs retenues par la stratégie, pages web, articles, rapports, en Markdown par la requête de crawl.
2. Il cible la collecte, une page donnée par requête, en crawl simple ou en deep-crawl borné quand la stratégie demande d'explorer les liens autour d'une page de départ.
3. Il dépose le contenu ramassé dans la vague, chaque inscription rejoint la collection « 2 - Enquete & Corpus final » selon la procédure de la skill Conduire la vague d'enquête.

Le crawl n'est jamais automatique : il ne démarre qu'à l'ordre explicite de l'enquêteur (« crawle/scrape le web »), après sa relecture des pistes remontées par les requêtes Brave. Les requêtes seules ne déclenchent jamais le crawl, ni le scrap, ni aucun dépôt dans le corpus final.

## Le serveur du poste

Le service est déjà déployé sur le poste à l'installation, rien à installer, rien à déployer. Le service vit dans la stack du poste, que le profil crée par la skill Gérer la stack si elle est absente, il interroge l'API locale du service, écoute en local sur le port 11235 :

```bash
curl -s http://localhost:11235/health
```

Toute requête au-delà de la probe de santé porte le jeton du poste en en-tête `Authorization: Bearer`, la valeur vit dans le `.env` du profil, jamais dans le chat. Une requête sans jeton est rejetée (HTTP 401). Un jeton lu du `.env` peut garder ses guillemets (`CLE="valeur"`) : les retirer à la lecture, un jeton servi avec ses guillemets reçoit le même 401.

## La procédure de crawl

1. Lire les URLs à collecter dans le fichier de cadrage, elles viennent de la stratégie de la vague (requêtes Brave Search validées à la stratégie).
2. Vérifier le service :

```bash
curl -s http://localhost:11235/health
```

3. Ramener une page en Markdown par la requête de crawl :

```bash
curl -s -X POST http://localhost:11235/crawl \
  -H "Authorization: Bearer $CRAWL4AI_API_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"urls": ["https://exemple.fr"], "crawler_config": {"type": "CrawlerRunConfig", "params": {"cache_mode": "bypass"}}}'
```

La réponse porte un tableau `results`, chaque élément contient le Markdown dans `markdown` (objet avec `raw_markdown` et `fit_markdown`), les liens dans `links` (interne et externe), les métadonnées dans `metadata` (titre, description), et le statut dans `success`. La sortie brute est volumineuse (HTML, réseau, console), l'agent n'extrait du JSON que le Markdown et les métadonnées utiles à la vague.

Deux pièges à l'extraction : quand `markdown.raw_markdown` et `fit_markdown` sont vides, le contenu complet vit dans `markdown_with_citations` (les sources en bas de page dans `references_markdown`) — l'y prendre avant de conclure à un échec du crawl. Et une page disparue est servie avec `success: true` et la page 404 du site en contenu : détecter le contenu 404 (bannière « page 404 », « cette page n'existe pas ») et confirmer une fois en navigateur réel avant de déclarer la source inaccessible.
4. Explorer les liens autour d'une page de départ en deep-crawl borné, une seule URL de départ par requête, jamais dans `crawler_configs` :

```json
{
  "urls": ["https://exemple.fr"],
  "crawler_config": {
    "type": "CrawlerRunConfig",
    "params": {
      "deep_crawl_strategy": {
        "type": "BFSDeepCrawlStrategy",
        "params": {"max_depth": 2}
      }
    }
  }
}
```

La page de départ compte pour la profondeur 0 (avec `max_depth: 2`, le crawl ramène la page de départ plus deux niveaux de liens). La profondeur se règle dans la requête, elle est bornée par le plafond du serveur, la valeur demandée est silencieusement ramenée au plafond si elle le dépasse. Le deep-crawl reste rare dans une vague, les graines et les requêtes de la stratégie suffisent le plus souvent.
5. Déposer les contenus ramassés dans la vague selon la procédure de la skill Conduire la vague d'enquête (PDF vers Markdown par MinerU, typage des inscriptions, dépôt dans Zotero).

## Les règles de sécurité

- Le serveur n'est jamais exposé au-delà de localhost, le port 11235 écoute sur 127.0.0.1, ce réglage ne se change pas depuis le profil.
- Le jeton ne quitte jamais le `.env`, il se lit par la variable `CRAWL4AI_API_TOKEN`, jamais en clair dans le chat ni dans un fichier du dépôt.
- Jamais de code JavaScript dans les paramètres `js_code` ou `js_only`, ni dans `hooks`, d'une requête. Ces paramètres exécutent du code arbitraire dans le navigateur du serveur, une faille critique les a touchés avant la version 0.8.0 (corrigée depuis, le poste tourne au-dessus du correctif). Le crawl d'une vague n'en a jamais besoin, une page qui exige du JavaScript sur mesure est signalée à l'enquêteur, elle n'est pas contournée.
- Une page protégée (bot wall, paywall, login) n'est pas forcée. La collecte passe à d'autres sources et rend compte de l'écart.

## Les limites

- Pour préciser cette skill, lire le document de même nom dans le dossier
  `Hermes Agent/profil-narragora/` du dépôt de l'enquête, s'il existe.
  Ses éléments complètent la skill, ils ne la contredisent jamais.

- La skill ramène du contenu, elle ne décide pas de la collecte. Les URLs, les graines et la profondeur relèvent du fichier de cadrage, tout écart constaté se signale à l'enquêteur avant de crawler.
- Le tri, le typage et le dépôt des inscriptions appartiennent à la skill Conduire la vague d'enquête.
- La gestion du service (déploiement, jeton, plafond de profondeur) relève de la stack du poste, gérée par le profil (skill Gérer la stack, `Hermes Agent/profil-narragora/skills/gerer-la-stack/SKILL.md`), le détail vit dans la documentation Narragora, section Hermes Agent, page Gérer la stack.

## Le rôle de l'enquêteur

Aucune validation technique n'est attendue, le service est déjà déployé et la collecte est entièrement portée par l'agent. L'enquêteur relit les inscriptions ramassées avec la narration (fidélité aux sources), le reste de la conduite vit dans la skill Conduire la vague d'enquête.
