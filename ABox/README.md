# ABox

L'ABox de l'enquête : ses individus, ses consignations de commits, son thésaurus, et le fichier d'import Kumu courant.

- `individus.ttl` : l'ABox peuplée, écriture strictement additive, vague après vague.
- `commits.ttl` : l'ABox d'introspection, le regroupement des commits consigné à la clôture de chaque vague.
- `Thesaurus/` : le thésaurus Narragora, dont l'arbre « Type d'inscription ».
- `import-kumu.xlsx` : le fichier d'import Kumu courant, dérivé d'`individus.ttl` par le peuplement.

## Le fichier d'import Kumu dans ABox

Dès que le peuplement crée le fichier `import-kumu.xlsx` (phase « 3 - Narration & Graphe » de la vague), l'agent en copie l'original dans `ABox/` du dépôt Git : la copie bénéficie à l'ensemble des enquêteurs du dépôt. Le flux suit toujours le même ordre — création du fichier d'export, intégration dans `ABox/`, commit sur la branche de la vague, push — sans attendre la clôture. Chaque vague remplace la copie par la sienne : le fichier présent dans `ABox/` est le miroir de l'état courant de l'ABox.
