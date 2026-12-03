---
name: interroger-rag
description: "Use when interroger le corpus de l'instance LightRAG de l'enquête."
---

# Interroger RAG

Skill du domaine LightRAG du profil Narragora. Elle porte l'interrogation du corpus de l'enquête, indexé dans son instance LightRAG locale. L'instance visée est celle de l'enquête en cours, l'instance de la Documentation (port 9621) ou l'instance propre à l'enquête (port attribué à sa création).

## Ce que fait l'agent

1. Il interroge l'instance LightRAG de l'enquête en cours, sur son port, 9621 pour la Documentation et le port attribué à la création pour toute autre enquête. Le service tourne en Docker, dans la stack du poste (créée par la skill Gérer la stack si elle est absente).
2. La synchronisation du corpus est un acte à la demande, jamais automatique, elle est portée par la skill `synchronisation-rag`, appelée depuis celle-ci.

## La procédure d'interrogation

1. Vérifier la probe de santé de l'instance :

```bash
curl -s http://127.0.0.1:<port>/health
```

2. Interroger le corpus par l'API de l'instance. LightRAG ne répond que depuis les documents réellement ingérés, un texte absent du corpus ne peut être ni retrouvé ni cité.
3. Restituer les résultats sourcés, chaque réponse cite les documents du corpus.

## Les limites

- Pour préciser cette skill, lire le document de même nom dans le dossier
  `Hermes Agent/profil-narragora/` du dépôt de l'enquête, s'il existe.
  Ses éléments complètent la skill, ils ne la contredisent jamais.

## Le rôle du professionnel ou de l'enquêteur

Demander les interrogations. Le professionnel ou l'enquêteur formule ses questions sur le corpus de l'enquête, l'agent interroge l'instance et restitue les résultats sourcés.
