# Gabarit du dossier de vague

Ce dossier est le gabarit du dossier Zotero d'une vague. À l'ouverture d'une vague, le profil Enquête crée le dossier « vague N » sous la racine « en cours » de la bibliothèque de groupe et en recopie la structure ci-dessous, les collections et notes modèles comprises. Les placeholders en italique se remplacent au fil de la vague. Les fichiers décrits ici sont des modèles de notes Zotero, pas des fichiers du dépôt : le dossier sert de référence, la copie vit dans Zotero.

## Un gabarit, aucune donnée

Ce dossier est un **gabarit** : il ne porte aucune information d'état de la bibliothèque (racines « en cours » et « terminées », notes des racines) ni aucun corpus, ces informations vivent dans la bibliothèque Zotero de l'enquête. Il porte la structure recopiable seule.

## La structure recopiée

```
vague N/
├── 1 - Strategie & Corpus initial/
│   ├── (corpus initial : prompt d'enquête, premier corpus)
│   └── note « Stratégie de la vague »
├── 2 - Enquete & Corpus final/
│   └── note « Compte rendu d'enquête »
└── 3 - Narration & Graphe/
    ├── 1 - Avant Kumu/
    │   └── Narratives/
    │       ├── Fragments/
    │       └── item « Narration vague N - v1 »
    │           └── notes narratives (« Narrative n°1 », « Narrative n°2 », …)
    └── 2 - Apres Kumu/
        ├── Narratives/
        │   └── Fragments/
        └── item « Narration vague N - v2 »
```

Chaque collection porte son numéro de phase, la numérotation fait foi :

1. **« 1 - Strategie & Corpus initial »** : la stratégie, son cadrage et le corpus initial de la vague. Y vit la note modèle « Stratégie de la vague », remplie au cadrage (étape 0) puis complétée par l'agent de ses requêtes web.
2. **« 2 - Enquete & Corpus final »** : les inscriptions collectées et le corpus déplacé depuis la phase 1. Y vit la note modèle « Compte rendu d'enquête », remplie à la fin de la collecte.
3. **« 3 - Narration & Graphe »** : la narration et le graphe. Ses sous-collections séparent le avant et l'après Kumu. « 1 - Avant Kumu » porte les pièces jointes des fichiers de travail (`individus.ttl`, `import-kumu.xlsx`, `export-kumu.xlsx`, `commits.ttl`) et la sous-collection « Narratives », qui porte l'item « Narration vague N - v1 » et la sous-collection « Fragments ». « 2 - Apres Kumu » porte pareillement ses pièces jointes et une sous-collection « Narratives », qui porte la sous-collection « Fragments » ; l'item « Narration vague N - v2 » vit directement dans « 2 - Apres Kumu », pas dans « Narratives ».

Les collections racines « 1 - Avant Kumu » et « 2 - Apres Kumu » portent les pièces jointes des fichiers de travail — `individus.ttl`, `import-kumu.xlsx`, `export-kumu.xlsx`, `commits.ttl` —, ils y vivent comme avant et ne déménagent pas dans « Narratives » ni « Fragments ». La sous-collection « Narratives » de chaque côté porte les items et fragments de narration : celle de « 1 - Avant Kumu » porte l'item « Narration vague N - v1 », celle de « 2 - Apres Kumu » reste vide d'item — la v2 vit directement dans la collection racine. La sous-collection « Fragments » porte les fragments de citation (voir la section « Les fragments de citation ») : il en existe une sous chaque « Narratives », avant comme après Kumu, et le gabarit les porte des deux côtés — la structure recopiée à l'ouverture d'une vague les comprend, la skill Établir la stratégie d'enquête les recopie.

## La note « Stratégie de la vague »

Modèle déposé dans « 1 - Strategie & Corpus initial » au cadrage :

```html
<h1>Stratégie de la vague</h1>
<h2>Introduction</h2>
<p><em><Introduction de la vague : question de départ, intentions de l'enquêteur, cadre de travail.></em></p>
<h2>Corpus initial</h2>
<h3>Items Zotero initiaux</h3>
<p><em><Un paragraphe par item du premier corpus : désignation, description, lien avec la question de départ.></em></p>
<h3>URLs initiaux</h3>
<p><em><Un paragraphe par URL initiale : origine, raison de la sélection.></em></p>
<h2>Requêtes internet</h2>
<h4>Requête 1</h4>
<p><em><Description de la requête web faite par l'agent IA.></em></p>
<h5>Liens retenus à explorer</h5>
<ul>
<li><em><Liste à puces des URLs retenus, issue de la requête.></em></li>
</ul>
<h4>Requête 2</h4>
<p><em><Description de la requête web faite par l'agent IA.></em></p>
<h5>Liens retenus à explorer</h5>
<ul>
<li><em><Liste à puces des URLs retenus, issue de la requête.></em></li>
</ul>
<h4>Requête …</h4>
<p><em><Autant de requêtes que la stratégie en exige.></em></p>
```

## La note « Compte rendu d'enquête »

Modèle déposé dans « 2 - Enquete & Corpus final » au lancement de la collecte :

```html
<h1>Compte rendu d'enquête</h1>
<p>Ce document présente les éléments remontés par la phase d'enquête sur la base de la stratégie de la vague.</p>
<h2>Sources sélectionnées et retournées</h2>
<p><em><À remplir à la fin de la collecte : la trace entre la requête et le corpus retenu.></em></p>
<h3>Sources inaccessibles</h3>
<p><em><À remplir à la fin de la collecte : les sources injoignables, pour garder la trace des tentatives.></em></p>
<h3>Sources écartées et justifications</h3>
<p><em><À remplir à la fin de la collecte : les sources écartées et les hypothèses prises par l'agent pendant l'enquête.></em></p>
```

## La narration

« Narration vague N - v1 » vit dans la sous-collection « Narratives » de « 1 - Avant Kumu » ; « Narration vague N - v2 » vit directement dans « 2 - Apres Kumu », pas dans sa sous-collection « Narratives ». Ce sont des items Zotero de type « article de revue », sans créateur ni métadonnée.

La narration vit dans les **notes narratives** attachées à l'item : « Narrative n°1 », « Narrative n°2 », etc., autant que nécessaire. Chaque note — une « narrative » — traite une histoire et mobilise des sources du corpus final (événements, acteurs, etc.), comme les chapitres d'un livre. Les narrations citent désormais des **fragments d'inscription** — les items de la sous-collection « Fragments », voir la section suivante — plutôt que les inscriptions du corpus final directement. Le nombre de narratives se juge à l'ampleur de la connaissance à mobiliser.

Les fichiers de travail (`individus.ttl`, `import-kumu.xlsx`, `export-kumu.xlsx`, `commits.ttl`) vivent dans les collections racines « 1 - Avant Kumu » et « 2 - Apres Kumu », pas dans « Narratives » ni « Fragments » et pas attachés à l'item narration.

« Narration vague N - v2 » est la version consolidée de la narration après le passage dans Kumu : mise en accord avec le peuplement mis à jour du retour de Kumu, relue et validée par l'enquêteur.

## Les fragments de citation

La sous-collection « Fragments », sous chaque « Narratives » (avant comme après Kumu), porte les **fragments de citation** : des items Zotero de type « document », un par citation retenue, qui portent les mêmes métadonnées que l'inscription du corpus final qu'ils citent (créateurs, champ extra « Type Narragora »), liés à elle par la relation « connexe », et qui portent chacun une note enfant avec la citation exacte et sa localisation. Le gestuel de création vit dans la skill Conduire la vague du profil Enquête.
