# Bibliotheque

> **Disclaimer.** Ce dossier est la base « Bibliotheque/ » de la catégorie « Bases de connaissance/ », le nom de la base décrit sa nature, pas son contenant. L'outillage actuel est Zotero, seul outil testé dans le PoC.

La bibliothèque Zotero de groupe est la mémoire partagée de l'enquête : chaque vague s'y déroule de bout en bout, avec l'humain. Ce dossier porte le lien entre le dépôt Git et cette bibliothèque.

## Un template, rien de plus

Ce dossier est un **template**. Il ne porte aucune information d'état : ni racine « en cours », ni racine « terminées », ni note, ni corpus. Ces informations vivent dans la bibliothèque Zotero de l'enquête, jamais ici. Le dossier porte deux choses, c'est tout :

1. **La logique** du lien avec Zotero, décrite ci-dessous.
2. **Le gabarit `vague-template/`**, le modèle du dossier de vague que le profil Enquête recopie à l'ouverture de chaque vague.

## La logique du lien Zotero

Chaque enquête compte **une bibliothèque de groupe Zotero**, jamais une bibliothèque personnelle. Son branchement (clé API, identifiant du groupe) vit dans le `.env` du profil Enquête, jamais dans ce dépôt.

La bibliothèque porte deux racines :

- **« en cours »** : les vagues en construction et de négociation.
- **« terminées »** : les vagues mergées dans la branche principale, qui ne se renégocient plus.

Quand une vague démarre — nouvelle branche Git, nouveau dossier dans Zotero —, le profil Enquête crée le dossier de la vague sous la racine « en cours », nommé « vague N », en recopiant le contenu de `vague-template/`. À la clôture, le merge ramène la vague sur la branche principale et le dossier Zotero quitte la racine « en cours » pour la racine « terminées ». Une vague mergée ne se renégocie plus, discutable uniquement par les vagues suivantes.

Le dossier de la vague n'est pas la seule structure de la bibliothèque : elle porte aussi le dossier **« RAG »**, la télécommande du corpus LightRAG de l'enquête — un item qui y vit avec sa pièce jointe `.md` est importé dans l'instance, le tag `narragoRAG` sur la pièce jointe l'indexe. Le dossier se résout par son nom, il ne se recopie pas à l'ouverture des vagues. Le gestuel complet vit dans le `README.md` du dossier `Bibliotheque/RAG/` du dépôt.

Le détail du rôle de Zotero dans le flux d'enquête vit dans la documentation Narragora, section Ressources, page Zotero.
