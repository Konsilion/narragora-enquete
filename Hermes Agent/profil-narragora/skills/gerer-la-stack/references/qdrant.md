# Qdrant, l'index vectoriel du poste

Qdrant porte l'index vectoriel des instances LightRAG du poste. Il se déploie avec l'instance de la Documentation, par le compose racine :

```bash
docker compose -f ~/.narragora/docker-compose.yml up -d qdrant lightrag
```

Probe de santé :

```bash
curl -s http://127.0.0.1:6333/readyz
```

Chaque instance LightRAG isole ses vecteurs par son `WORKSPACE` (une enquête fixe `WORKSPACE=enquete-<nom-enquete>`, jamais `documentation`), aucune enquête ne voit les vecteurs d'une autre. Les instances le joignent par le réseau `narragora_commun`, par son nom de service `qdrant` — l'URL vue du conteneur est `http://qdrant:6333`, pas l'adresse publiée du poste.

Aucun profil ne l'interroge directement : seul LightRAG y écrit et y lit, Qdrant n'a pas de skill d'usage propre. Le gestuel de gestion vit dans la documentation Narragora, section Hermes Agent, page Gérer la stack.
