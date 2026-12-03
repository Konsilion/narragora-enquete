# Le serveur Crawl4AI du poste

Le serveur de crawling se déploie en dernier dans l'ordre de la stack, par le compose racine :

```bash
docker compose -f ~/.narragora/docker-compose.yml up -d crawl4ai
```

Le jeton `CRAWL4AI_API_TOKEN` se génère sur le poste (`openssl rand -hex 32`) et vit dans le `.env` de la stack, jamais dans le chat. Sans jeton, le serveur se lie au loopback interne au conteneur et le port publié reste muet (connection reset) — le jeton est obligatoire depuis la v0.9.

Le drapeau `CRAWL4AI_ALLOW_DEEP_CRAWL` est fixé par le compose lui-même : les requêtes d'enquête bornent ensuite la profondeur (`max_depth`), le compose n'a pas à être retouché.

Probe de santé :

```bash
curl -s http://localhost:11235/health
```

Le serveur n'est jamais exposé au-delà de localhost, le port 11235 écoute sur 127.0.0.1, ce réglage ne se change pas depuis le profil.

L'usage du crawling (collecte d'une vague, requêtes, deep-crawl) appartient à la skill `enquete-crawl4ai` de la distribution. Le gestuel de gestion vit dans la documentation Narragora, section Hermes Agent, page Gérer la stack ; le descriptif du service dans la section Logiciels, page Crawl4AI.
