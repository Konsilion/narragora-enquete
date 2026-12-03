---
name: enquete-mise-a-jour
description: "Use when rafraîchir le profil depuis sa source officielle."
---

# Mettre à jour le profil

Skill du domaine maintenance du profil. Elle porte le rafraîchissement du profil depuis sa source officielle, pour charger les évolutions du standard (conduite en session, skills, fichiers d'identité) sans toucher aux données de l'enquête.

## Ce que fait l'agent

Il relance l'installation de la distribution depuis sa source enregistrée (le dossier `profil-narragora` du dépôt officiel de Narragora, cloné sur le poste), par la commande officielle :

```bash
yes | hermes profile update <nom-enquete>
```

La commande recharge les fichiers détenus par la distribution (`SOUL.md`, `README.md`, les skills), préserve le `config.yaml` du poste (sauf `--force-config`) et ne touche jamais aux données de l'enquêteur (mémoires, sessions, auth, `.env`, clés). Un profil déjà installé ne charge pas les évolutions du standard tout seul : les fichiers installés restent figés jusqu'à cette mise à jour.

## La procédure

1. Vérifier l'état de la source du profil, la commande relit le dossier enregistré à l'installation :

```bash
hermes profile info <nom-enquete>
```

2. S'assurer que le clone du dépôt officiel est à jour, la source du profil est son dossier `profil-narragora` :

```bash
git -C ~/.narragora/narragora pull
```

3. Contrôler la dérive du profil avant tout rafraîchissement, la commande compare la copie installée à sa source :

```bash
python3 ~/.narragora/narragora/"Hermes Agent/profil-narragora/tools/controler-derive-profil.py" <nom-enquete>
```

Une dérive détectée arrête la procédure et se signale à l'enquêteur, il la trie avec l'équipe (reversement vers la source ou suppression de la copie). Une copie strictement en retard sur la source n'est pas une dérive à trancher, l'update l'absorbe.

4. Lancer la mise à jour et la laisser finir :

```bash
yes | hermes profile update <nom-enquete>
```

5. Contrôler la fidélité du profil après l'update, même commande, le verdict attendu est « PROFIL FIDÈLE ». Un verdict de dérive se signale à l'enquêteur, aucune divergence ne s'écrase sans tri.

6. Rendre compte à l'enquêteur de la version servie et inviter à ouvrir une nouvelle session, les fichiers d'identité et les skills chargent au démarrage de chaque session : un profil mis à jour en cours de session ne le voit qu'à la suivante.

## Les limites

- Pour préciser cette skill, lire le document de même nom dans le dossier
  `Hermes Agent/profil-narragora/` du dépôt de l'enquête, s'il existe.
  Ses éléments complètent la skill, ils ne la contredisent jamais.

- La commande préserve tout ce qui n'est pas détenu par la distribution, les réglages du poste (modèle, niveau de raisonnement, `terminal.cwd`) et les données de l'enquêteur ne se perdent pas à la mise à jour.
- La mise à jour ne touche ni à l'instance LightRAG de l'enquête, ni à sa banque mémoire Hindsight, ni au dépôt Git de l'enquête, ils vivent hors du profil.
- L'agent Enquête ne modifie jamais la source, la distribution vit dans le dépôt officiel de Narragora, son évolution appartient à l'équipe.

## Le rôle de l'enquêteur

Décider du rafraîchissement, en session ou à la demande de l'équipe. Il n'y a rien à régler d'autre, la commande est sans risque pour les données de l'enquête.

## La division des responsabilités

La maintenance du standard (cette distribution : `SOUL.md`, les skills, la documentation du standard) appartient à l'équipe — le profil consomme son standard, il ne le maintient pas, et un profil déjà installé ne relit jamais sa distribution de lui-même : son rafraîchissement passe par cette commande, à la demande de l'équipe. Le dépôt de l'enquête, lui, appartient à l'enquêteur et à son équipe : le profil en tient le pull et le push de collaboration (skill `enquete-git`), le standard ne touche jamais à ce dépôt, le dépôt ne touche jamais au standard — deux mondes, deux gestuels, aucune confusion.
