---
name: enquete-documentation
description: "Use when gérer le logiciel Zensical du dépôt de l'enquête ou accompagner la constitution de sa documentation."
metadata:
  hermes:
    requires_toolsets: [terminal]
---

# Accompagner la documentation

Skill du domaine documentation du profil. Son périmètre tient en une phrase. Elle gère le logiciel Zensical dans le dépôt de l'enquête et accompagne la création de la documentation de l'enquête, aucune autre prérogative.

## Ce que fait l'agent

1. Il construit la documentation de l'enquête par le build strict de Zensical, depuis le dossier `Bases de connaissance/Documentation/` du dépôt de l'enquête (le profil travaille depuis `~/.narragora/`, il entre dans le dossier du dépôt pour le build).
2. Il sert la documentation en local pour la consulter dans le navigateur.
3. Il accompagne la constitution des pages, l'enquêteur décide du contenu de sa documentation.

## La procédure

1. Localiser le binaire `zensical`, absent du `PATH` par défaut. Son emplacement est un fait local du poste, à lire dans la config du profil ou la mémoire de session au premier besoin (`find / -name zensical -type f` hors `/proc` le localise). Son installation appartient au poste, la skill ne l'installe jamais.
2. Construire la documentation depuis le dossier `Bases de connaissance/Documentation/` du dépôt de l'enquête :

```bash
cd "Bases de connaissance/Documentation" && zensical build --strict
```

3. Contrôler le HTML servi dans `site/`, la vérification se fait sur le site construit, jamais au souvenir de la page. Le build est incrémental, purger `site/` avant toute vérification, un build rapide qui passe n'a rien régénéré.
4. Purger `site/` après la vérification. La sortie compilée ne se commite jamais, pas plus que le cache `.cache/`.
5. Servir la documentation pour consultation locale :

```bash
zensical serve
```

Le serveur écoute sur localhost, l'adresse exacte se lit dans sa sortie. Il s'arrête au signal d'arrêt, le dossier de travail reste propre après passage.

## Les limites

- Pour préciser cette skill, lire le document de même nom dans le dossier
  `Hermes Agent/profil-narragora/` du dépôt de l'enquête, s'il existe.
  Ses éléments complètent la skill, ils ne la contredisent jamais.

- La constitution de la documentation reste propre à l'enquête. Le scaffold embarqué par le template ne préécrit rien au-delà de l'index, l'agent propose des pages et l'enquêteur décide.
- Le dépôt officiel de Narragora ne s'édite jamais depuis une enquête, sa maintenance relève du mainteneur, qui travaille avec le même profil et un droit d'écriture géré côté GitHub.
- Aucune prérogative hors Zensical et l'accompagnement, la doctrine, la distribution et les dépôts des autres enquêtes ne se touchent pas.
- Le push reste l'ordre de l'enquêteur, la skill ne pousse rien.

## Le rôle de l'enquêteur

Décider du contenu de sa documentation, valider les pages proposées. La documentation de l'enquête est la sienne, l'agent l'accompagne.
