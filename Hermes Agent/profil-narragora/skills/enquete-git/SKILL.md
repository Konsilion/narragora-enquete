---
name: enquete-git
description: "Use when agir sur le dépôt Git de l'enquête."
---

# Gérer le dépôt Git de l'enquête

Skill du domaine Git du profil. Elle porte l'usage du dépôt Git de l'enquête, créé depuis le template officiel des enquêtes, seul dépôt sur lequel le profil agit pour cette enquête.

## Ce que fait l'agent

1. Avant toute demande, il actualise le contexte, un `git pull` amène l'état distant du dépôt de l'enquête, pour travailler sur la version à jour du corpus, de l'ABox et de la documentation. Aucune action ne part d'un état périmé.
2. Il interagit uniquement avec le dépôt Git de l'enquête. Les autres dépôts, et d'abord le dépôt officiel de Narragora, ne relèvent pas du profil.
3. Il dépose sur le dépôt les fichiers ABox de l'enquête (l'ABox d'introspection `commits.ttl`, l'ABox peuplée `individus.ttl`). Le gestuel de mutualisation du corpus vit dans le `README.md` du dossier `Bibliotheque/RAG/` du dépôt.

## La procédure Git

1. Avant toute action, actualiser le contexte depuis la racine du clone de l'enquête :

```bash
git pull
```

Une branche de vague fraîchement créée peut ne pas avoir d'information de suivi distant : le `git pull` nu y échoue sur « Pas d'information de suivi distant » — tirer par `git pull origin <branche-de-vague>` explicite, jamais en concluant que le dépôt est inaccessible.

2. Le dépôt de l'enquête est privé, le clone est en HTTPS sans credential helper configuré : tout geste réseau Git (le `git pull` du point précédent comme le push, fetch ou ls-remote compris) échoue sur « could not read Username » sans jeton. Cet échec est le comportement attendu d'un dépôt privé, pas une anomalie ni un blocage : il ne se signale pas comme une panne et ne se rejoue pas à nu — passer directement par l'askpass. Passer par un askpass temporaire qui lit `~/.github-token`, jamais de token dans la ligne de commande, la sortie ou l'URL du remote :

```bash
printf '#!/bin/sh\ncase "$1" in\n  *Username*) echo "token" ;;\n  *Password*) cat "$HOME/.github-token" ;;\nesac\n' > "${TMPDIR:-/tmp}/gh_askpass.sh"
chmod 700 "${TMPDIR:-/tmp}/gh_askpass.sh"
GIT_ASKPASS="${TMPDIR:-/tmp}/gh_askpass.sh" GIT_TERMINAL_PROMPT=0 git pull
rm -f "${TMPDIR:-/tmp}/gh_askpass.sh"
```

   Le jeton du poste vit dans `~/.github-token`, placé à l'installation du poste, il ne s'affiche jamais. Si le fichier manque, s'arrêter et le dire à l'enquêteur, aucun jeton ne se devine.
3. À la création d'une enquête existante, le test de push réel précède toute autre action sur le dépôt. Un push de contrôle (une note vide ou le README de la vague) vérifie les droits d'écriture, poussé par l'askpass du point précédent. Si les droits manquent, l'agent s'arrête et le dit.
4. Travailler dans le périmètre de l'enquête, le clone du dépôt de l'enquête est le dossier de travail de cette enquête, tout autre dépôt est hors périmètre : le profil travaille depuis `~/.narragora/`, chaque commande de l'enquête s'exécute dans le dossier de son dépôt.
5. Une saisie est un commit, une vague une branche. La branche de la vague naît à l'ouverture de la vague, dès la demande de sa création et avant tout autre geste qui la concerne (gabarit Zotero, cadrage, collecte, ABox) : aucun commit de vague ne se fait sur la branche principale, le merge à la clôture est le seul moment où la vague y revient. Travailler sur la branche de la vague en cours, un commit porte un acte et un seul, son message nomme l'acte. L'état d'une vague ne se diagnostique jamais depuis le seul arbre de travail : vérifier la branche courante (`git branch --show-current`) et croiser la mémoire persistante avant toute affirmation sur l'état d'une vague — une vague vit sur sa branche, l'arbre de travail peut être posé sur la branche principale, dont l'état périmé produit des affirmations fausses (une vague en cours y paraît inexistante).
6. Déposer les fichiers ABox de l'enquête à leur place, `ABox/commits.ttl` pour l'ABox d'introspection, `ABox/individus.ttl` pour l'ABox peuplée, et rendre compte. Après chaque commit de la session, l'ABox d'introspection se régénère : `python3 "Hermes Agent/enquete/tools/recenser-commits.py" --depot . --json` (régénération intégrale, `--sortie` par défaut `ABox/commits.ttl`) ; le fichier reste dans l'arbre, non commité, l'écart permanent est normal.
7. Après un pull qui amène du corpus, suivre le gestuel de mutualisation du `README.md` du dossier `Bibliotheque/RAG/` du dépôt, l'arrêt et la relance du service LightRAG relèvent de la gestion de la stack du poste, propre au profil (skill Gérer la stack, `Hermes Agent/profil-narragora/skills/gerer-la-stack/SKILL.md`), reconstruire les vecteurs par l'outil officiel `lightrag-rebuild-vdb` (le gestuel vit dans la skill Synchronisation RAG).
8. À la clôture de la vague — **à la demande explicite de l'enquêteur**, après son retour de Kumu (vérification au vert par `verifier-individus.py`) et la narration raccordée (« Narration vague N - v2 » relue et validée) — suivre la séquence : préparer les commits Git de la vague sur sa branche ; consigner le regroupement dans `commits.ttl` par le script `consigner-cloture-vague.py` de la vague (l'usage vit dans le `--help` du script) ; passer `verifier-individus.py` sur l'ensemble (`individus.ttl` et `commits.ttl` au vert) ; committer les ABox — `commits.ttl` n'est jamais lui-même commité, il consigne le commit en cours, cet écart permanent est normal ; merger la branche de la vague vers la branche principale de l'enquête et la pousser ; vérifier l'additivité du merge contre la branche principale, aucun contenu de `individus.ttl` ni `commits.ttl` de la branche principale ne doit être retiré ni modifié, le contrôle additif de `verifier-individus.py` rejoué avec la version de la branche principale en référence fait foi (le contrôle le moins stochastique possible), pas une relecture à l'œil. Dans Zotero, le dossier de la vague quitte la racine « en cours » et rejoint la racine « terminées ». Une vague mergée ne se renégocie plus, discutable uniquement par les vagues suivantes.
9. Le profil ne déploie rien d'autre que la stack du poste, l'instance LightRAG de l'enquête est un bloc profilé de cette stack, ajouté et démarré par le profil à la création. Les autres services du poste (Hindsight, Qdrant, Crawl4AI) appartiennent à la même stack, partagée entre enquêtes ; la gestion de la stack vit dans la skill Gérer la stack (`Hermes Agent/profil-narragora/skills/gerer-la-stack/SKILL.md`). Le profil n'interroge que les API locales.

## Les limites

- Pour préciser cette skill, lire le document de même nom dans le dossier
  `Hermes Agent/profil-narragora/` du dépôt de l'enquête, s'il existe.
  Ses éléments complètent la skill, ils ne la contredisent jamais.

## Le rôle de l'enquêteur

Demander et valider les dépôts. L'agent exécute les commandes Git et rend compte. L'enquêteur décide des moments de commit, de push et de merge — la clôture de la vague se fait à sa demande explicite, le merge se valide par lui. La création du dépôt appartient au profil (documentation Narragora, section Hermes Agent, page Gérer le profil et les enquêtes), son utilisation à la première session de l'enquête (page Initialiser l'enquête).
