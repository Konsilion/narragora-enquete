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
    │   ├── « Narrative de la vague - v1 »
    │   └── pièces jointes de l'export (individus.ttl, import Kumu)
    └── 2 - Apres Kumu/
        └── « Narrative de la vague - v2 »
```

Chaque collection porte son numéro de phase, la numérotation fait foi :

1. **« 1 - Strategie & Corpus initial »** : la stratégie, son cadrage et le corpus initial de la vague. Y vit la note modèle « Stratégie de la vague », remplie au cadrage (étape 0) puis complétée par l'agent de ses requêtes web.
2. **« 2 - Enquete & Corpus final »** : les inscriptions collectées et le corpus déplacé depuis la phase 1. Y vit la note modèle « Compte rendu d'enquête », remplie à la fin de la collecte.
3. **« 3 - Narration & Graphe »** : la narration et le graphe. Ses sous-collections séparent le avant et l'après Kumu : « 1 - Avant Kumu » porte la première version de la narration et les pièces jointes de l'export (`individus.ttl`, tableur d'import Kumu) ; « 2 - Apres Kumu » porte la version consolidée de la narration.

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

« Narrative de la vague - v1 » vit dans « 1 - Avant Kumu », « Narrative de la vague - v2 » dans « 2 - Apres Kumu ». Ce sont des items Zotero (type « article de revue ») sans créateur ni métadonnée : la narration vit dans la note attachée et les pièces jointes de la collection. La v1 est la narration produite par la mise en récit, la v2 la version consolidée après le passage dans Kumu.
