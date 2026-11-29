# Zotero

La bibliothèque Zotero de groupe est la mémoire partagée de l'enquête : chaque vague s'y déroule de bout en bout, avec l'humain. Ce dossier porte le lien entre le dépôt Git et cette bibliothèque. Il contient le gabarit du dossier de vague, `vague-template/`, que le profil Enquête recopie à l'ouverture de chaque vague.

## La bibliothèque de l'enquête

Chaque enquête compte **une bibliothèque de groupe Zotero**, jamais une bibliothèque personnelle. Son branchement (clé API, identifiant du groupe) vit dans le `.env` du profil Enquête, jamais dans ce dépôt.

La bibliothèque porte deux racines :

- **« en cours »** : les vagues en construction et de négociation.
- **« terminées »** : les vagues mergées dans la branche principale, qui ne se renégocient plus.

Chaque racine porte une note qui la décrit : celle de « en cours » précise que les processus de traduction au sein des vagues ne s'y suivent pas, seules les inscriptions intermédiaires portent de l'information sur le processus en cours ; celle de « terminées » précise qu'une nouvelle vague peut mener des assertions la concernant.

## Le dossier de vague

Quand une vague démarre — nouvelle branche Git, nouveau dossier dans Zotero —, le profil Enquête crée le dossier de la vague sous la racine « en cours », nommé « vague N », en recopiant le contenu de `vague-template/` : les collections de phase, les sous-collections de la narration et les notes modèles qu'ils portent. Les placeholders en italique se remplacent au fil de la vague, les éléments propres à la vague (corpus, narration, pièces jointes) s'y déposent.

À la clôture, le merge ramène la vague sur la branche principale et le dossier Zotero quitte la racine « en cours » pour la racine « terminées ». Une vague mergée ne se renégocie plus, discutable uniquement par les vagues suivantes.

Le détail du rôle de Zotero dans le flux d'enquête vit dans la documentation Narragora, section Ressources, page Zotero.
