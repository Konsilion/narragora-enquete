# Le gestuel du peuplement

Gestuel d'appel du script de peuplement `individu.py` du dossier `tools/` de la distribution : l'extraction des individus depuis les items Assertion lus par leur cache, puis la registration (bloc de vague appendé à `individus.ttl`), et l'export Kumu par la sous-commande `kumu export`. La docstring du script est sa documentation officielle : elle porte le détail mécanique (clés de fusion, gardes, formats de cache), cette référence n'en paraphrase rien, elle donne le geste et renvoie.

## L'appel de base

L'entrée est l'ensemble des **assertions que les narratives citent**, et rien d'autre — et c'est le script qui le fait respecter : `individu.py extraction` lit les chips des notes de l'item de narration nommé par `--narratif`, les joint au registre de la vague (`--registre`, défaut : le cache avec `.registre.json`), et **refuse** — code 2, aucun appel au modèle, aucune écriture — si le cache soumis contient une assertion non citée ou s'il manque une citée. Une assertion enregistrée dans `Assertions` qu'aucune narrative ne cite est une réserve d'extraction, jamais une entrée de graphe. Le filtrage du cache reste donc le geste préalable, et `--liste-non-citees` en donne la liste complète (identifiant, slug, titre) sans appeler le modèle ; la garde vérifie ensuite le résultat, --dry-run inclus. L'extraction reçoit `--vague` l'ID de la vague, `--ttl` le chemin d'`individus.ttl`, `--assertion-json` le cache filtré — cache de lecture, jamais source — et `--chunk-json` le cache des chunks Zotero sauvegardé par la vague à leur création, cache de lecture lui aussi. Les deux fichiers ne portent que la trace d'idempotence — clés, `chunk_keys`, citation d'origine —, jamais l'état, qui vit dans Zotero. La registration appende le bloc de vague et l'export en tire le fichier d'import :

```bash
python3 tools/individu.py extraction --vague <vague> --ttl <individus.ttl> --narratif <clé de l'item Narration> --registre <registre.json> --assertion-json assertion.json --chunk-json chunk.json
python3 tools/individu.py registration --vague <vague> --ttl <individus.ttl>
python3 tools/individu.py kumu export --vague <vague> --kumu import-kumu.xlsx
```

Deux options servent la garde avant l'écriture : `--dry-run` l'exécute sans rien écrire, `--liste-non-citees` nomme les assertions à retirer du cache (identifiant, slug, titre) et s'arrête là.

Le double stockage (`individus.ttl` + `import-kumu.xlsx`) et le typage fin des acteurs sont décrits dans le corps de la skill [Piloter Kumu](../SKILL.md).

Les inscriptions se nomment par leur **slug** : le champ `zotero_key` d'`individu.py` s'appelle désormais `inscription_slug` et reçoit le nom de fichier de la pièce `.md` de l'inscription sans extension, résolu en clé Zotero au moment de l'écriture.

Le peuplement ne touche pas aux chips : ceux des notes narratives citent les items Assertion, ceux de la note enfant d'une assertion citent ses chunks — jamais une inscription, la chaîne vers elle passant par la relation `dc:relation` du chunk.

## La bascule par ajout

La bascule après Kumu ne crée aucun objet : les mêmes items Assertion sont **ajoutés** à `2 - Apres Kumu/Narratives/Assertions` par PUT de leurs `collections`, sans être retirés de `1 - Avant Kumu/Narratives/Assertions` — un seul item, deux collections, mêmes chips, mêmes tags. Jamais de POST, jamais de copie ; l'appartenance à `Apres` date la bascule, celle à `Avant` atteste la naissance.

## Les homonymes ne peuplent plus en double

Deux règles de bon sens, l'une par vague, l'autre entre les vagues :

- **Intra-vague** : deux entités de même label dans la même extraction ne peuplent qu'un individu. Le suffixe « -2 » ne s'applique plus par défaut, il ne tire que sur les collisions résiduelles vraies, chacune avec avertissement.
- **Inter-vagues** : un acteur, lieu ou inscription déjà peuplé par une vague antérieure est **réutilisé** — son IRI existant sert, il n'est pas redéclaré et sa vague d'origine reste la sienne (décision du professionnel : blocs de vagues propres, pas de seconde `nar:deVague`). Son typage stocké gagne : une nature divergente produit un avertissement, jamais un second type. Une note nouvelle est appendée en commentaire, l'addition pure. Les événements ne se réutilisent jamais : un événement est propre à sa vague.

Le bilan de l'extraction liste fusions et réutilisations. Un suspect de quasi-doublon (label presque identique) ne fusionne jamais automatiquement : il produit un avertissement « à vérifier dans Kumu », et le contrôle v de `verifier-individus.py` liste les homonymes au vérificateur.

## Les options utiles à l'enquête

- `--sections` : force l'extraction par sections du lot d'assertions. Au-delà d'un seuil automatique (12000 caractères), le découpage s'active seul : un long lot se traite mal en une seule passe. Ce seuil porte sur la longueur du lot d'assertions soumis au modèle, or ce lot n'a pas de titres markdown : le découpage produit typiquement une seule section, et le mode peut ne jamais se déclencher en multi-sections sur ce format.
- `--gleaning` : une relance unique « qu'as-tu manqué » après la passe d'extraction (assemblée avant la fusion, jamais mise en cache), pour rattraper l'entité oubliée. Ignoré en mode sections avec avertissement (décision du professionnel : une relance par section coûterait trop cher).
- Cache de l'appel : le JSON brut de l'extraction est conservé à côté du ttl (`<nom du ttl>.vague<N>.llm.json`). Un re-run repart du cache, sans réseau ni clé, un peuplement qui échoue à la validation se rejoue sans repayer l'appel ; un JSON en cache invalide se purge et se re-rappelle une fois, jamais plus. `--force-llm` ignore le cache et rappelle le modèle.

## Le re-run

Une vague déjà enregistrée se relance sans risque : la branche idempotente de `registration` repère le bandeau de vague déjà posé et n'appelle ni l'API ni le modèle, elle n'append rien. C'est aussi le gestuel de régénération de l'export après une correction manuelle du ttl : relancer `individu.py kumu export`, l'export seul est régénéré depuis le ttl, sans appel d'API.
