---
name: utiliser-hindsight
description: "Use when chercher ou retenir les souvenirs du profil."
---

# Utiliser Hindsight

Skill du domaine mémoire, commune aux profils de Narragora. Elle porte l'usage de la mémoire long terme du profil qui l'appelle, sa banque mémoire dans le serveur Hindsight du poste. Le service vit dans la stack du poste, que le profil crée par la skill Gérer la stack si elle est absente.

## Ce que fait l'agent

1. Avant tout chantier, il cherche dans les souvenirs de la banque mémoire du profil (stratégies validées, arbitrages, événements retenus des chantiers passés). Un point déjà arbitré ne se re-discute pas, il se retrouve et il s'applique.
2. En cours de chantier, il confronte chaque souvenir à l'état actuel des fichiers. La mémoire peut décrire un état périmé, les fichiers font foi.
3. Après le chantier, il retient ce qui doit survivre, la décision d'arbitrage, sa raison, le réglage retenu.

## La procédure mémoire

1. Vérifier le service avant de s'en servir, Hindsight écoute en local sur le port retenu au déploiement, 8888 par défaut (le serveur tourne en Docker dans la stack du poste, créée par la skill Gérer la stack si elle est absente) :

```bash
curl -s http://localhost:8888/health
```

2. Avant tout chantier, chercher dans les souvenirs de la banque mémoire du profil par l'outil `hindsight_recall` (recherche sémantique, mots-clés, graphe d'entités). Un point déjà arbitré ne se re-discute pas, il se retrouve et il s'applique.
3. En cours de chantier, confronter chaque souvenir à l'état actuel des fichiers. La mémoire peut décrire un état périmé, les fichiers font foi.
4. Après le chantier, retenir par l'outil `hindsight_retain` ce qui doit survivre, la décision d'arbitrage, sa raison, le réglage retenu. Au besoin, synthétiser un raisonnement à travers les souvenirs par l'outil `hindsight_reflect`. Les trois outils et le fonctionnement du service vivent dans la documentation Narragora, section Services locaux, page Hindsight.
5. Une entrée qui fait autorité sur la conduite du travail (convention, standard, règle) n'entre dans la banque qu'une fois arbitrée par l'humain du profil, le professionnel ou l'enquêteur.
6. Écrire librement le reste, l'agent écrit dans sa banque mémoire sans solliciter l'humain à chaque entrée, c'est une convention permanente de Narragora. Une banque mémoire par profil, les souvenirs d'un profil n'entament pas ceux des autres profils du poste.

## Les limites

- Pour préciser cette skill, lire le document de même nom dans le dossier
  `Hermes Agent/profil-narragora/` du dépôt de l'enquête, s'il existe.
  Ses éléments complètent la skill, ils ne la contredisent jamais.

- `MEMORY.md` porte les notes de travail bornées du profil, Hindsight la mémoire long terme des chantiers, l'un ne remplace pas l'autre.
- Une consigne « retiens que » confiée en conversation alimente le portrait de l'humain (`USER.md`), pas la banque mémoire.
- La mémoire entre sessions est portée par l'agent seul, des deux côtés de la boucle, l'humain n'écrit pas dans la banque.

## Le rôle du professionnel ou de l'enquêteur

Valider les arbitrages durables. L'agent écrit librement dans sa banque mémoire (convention permanente de Narragora), mais une entrée qui fait autorité sur la conduite du travail n'y entre qu'une fois arbitrée par le professionnel ou l'enquêteur.
