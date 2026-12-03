# Le gestuel du peuplement

Gestuel d'appel du script de peuplement `individu.py` du dossier `tools/` de la distribution : l'extraction des individus depuis les assertions, puis la registration (bloc de vague appendé à `individus.ttl`), et l'export Kumu par la sous-commande `kumu export`. La docstring du script est sa documentation officielle : elle porte le détail mécanique (clés de fusion, gardes, formats de cache), cette référence n'en paraphrase rien, elle donne le geste et renvoie.

## L'appel de base

L'entrée est le JSON d'assertions (l'entrée narration markdown n'existe plus) : l'extraction reçoit `--vague` l'ID de la vague, `--ttl` le chemin d'`individus.ttl`, `--assertion-json` le cache des assertions et `--chunk-json` le registre des chunks Zotero sauvegardé par la vague à la création des chunks ; la registration appende le bloc de vague et l'export en tire le fichier d'import :

```bash
python3 tools/individu.py extraction --vague <vague> --ttl <individus.ttl> --assertion-json assertion.json --chunk-json chunk.json
python3 tools/individu.py registration --vague <vague> --ttl <individus.ttl>
python3 tools/individu.py kumu export --vague <vague> --kumu import-kumu.xlsx
```

Le double stockage (`individus.ttl` + `import-kumu.xlsx`) et le typage fin des acteurs sont décrits dans le corps de la skill [Piloter Kumu](../SKILL.md).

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
