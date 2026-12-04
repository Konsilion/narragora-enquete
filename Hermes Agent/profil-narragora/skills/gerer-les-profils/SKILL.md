---
name: gerer-les-profils
description: "Use when installer ou mettre à jour le profil unique, ouvrir, renommer ou fermer une enquête."
---

# Gérer le profil et les enquêtes

Skill du domaine du profil et des enquêtes. Elle porte le cycle de vie du profil unique et des enquêtes qu'il conduit : installation, mise à jour, ouverture, renommage, fermeture. Le profil s'installe une fois par poste. Une enquête ne crée ni profil Hermes, ni banque mémoire.

## Ce que fait l'agent

1. Il installe le profil unique `narragora` : une fois par poste, depuis la distribution `profil-narragora` du dépôt officiel. L'installation s'accompagne de la création de la banque mémoire `hermes-narragora`.
2. Il met à jour le profil unique : rafraîchissement depuis la distribution officielle, contrôle de dérive avant et après. La maintenance du standard (SOUL.md, skills, documentation du standard) appartient à l'équipe — le profil consomme son standard, il ne le maintient pas. Le profil garde la main sur les dépôts d'enquête (pull et push de collaboration avec l'équipe), jamais sur sa propre distribution.
3. Il ouvre une enquête : dépôt, instance LightRAG profilée, port, `.env` du RAG, section de l'instance dans `narragora-config.yaml`. La procédure vit dans la référence de création ([references/creer-enquete.md](references/creer-enquete.md)). L'ouverture ne crée ni profil Hermes ni banque mémoire.
4. Il renomme une enquête : le dossier du dépôt, le bloc compose, la clé `WORKSPACE` du `.env` RAG, la clé de la section `instances_lightrag` et le dépôt distant. Aucun profil Hermes ne se renomme.
5. Il ferme une enquête : arrêt de l'instance, retrait du bloc compose et de sa section `instances_lightrag`. Le dépôt local reste en place. Ni le profil ni la banque mémoire ne s'effacent.
6. Il rend compte à chaque geste : ce qui est fait et vérifié, les écarts signalés, ce qui reste.

Tout geste de cette skill se fonde sur les commandes réelles lues de leur `--help`, et tout verbe API se lit dans l'`openapi.json` du serveur visé avant d'être cité — la procédure décrit le poste tel qu'il fonctionne, jamais un gestuel deviné.

## L'installation du profil unique

Une seule fois par poste. Depuis la racine du clone officiel :

```bash
CRAWL4AI_API_TOKEN="$(grep -E '^CRAWL4AI_API_TOKEN=' ~/.narragora/.env | cut -d= -f2-)" \
  hermes profile install "Hermes Agent/profil-narragora" --name narragora -y
```

L'installateur exige les variables d'environnement à l'installation : exporter `CRAWL4AI_API_TOKEN` lu depuis le `.env` de la stack, et passer `-y` pour sauter la confirmation interactive (sans TTY, l'install s'annule). Les autres clés peuvent déjà être marquées ✓ par l'installateur : le ✓ ne certifie qu'une ligne, jamais une valeur.

Le dossier de travail se fixe juste après l'import, par `hermes -p narragora config set terminal.cwd "$HOME/.narragora"`, et se contrôle par `hermes -p narragora config get terminal.cwd`. La version de référence `MEMORY.md` du dépôt (`Hermes Agent/profil-narragora/MEMORY.md`) se copie dans le dossier du profil avant sa première session, la distribution ne la livre pas.

L'installation s'accompagne de la création de la banque mémoire `hermes-narragora`, une seule pour toutes les enquêtes, gardée pour la vie du poste. Les gestes réels sont ceux de la référence Hindsight de la skill Gérer la stack (`Hermes Agent/profil-narragora/skills/gerer-la-stack/references/hindsight.md`) : créer la banque par l'API (`PUT /v1/default/banks/hermes-narragora`), installer et activer le plugin (`hermes -p narragora plugins install hindsight --yes-deps --enable`, `hermes -p narragora config set plugins.enabled '[hindsight]'`), écrire le `hindsight/config.json` du profil avec le `bankId` `hermes-narragora`, puis vérifier par un tour réel du profil et les stats de la banque. Les mémoires propres à une enquête portent le tag du nom de l'enquête. Aucune banque ne se crée à l'ouverture d'une enquête.

## La procédure de mise à jour

1. Contrôler la dérive du profil avant tout geste : `python3 ~/.narragora/narragora/"Hermes Agent/profil-narragora/tools/controler-derive-profil.py" narragora`. Une dérive détectée se signale au professionnel, il tranche (reversement vers la source ou suppression de la copie) avant la mise à jour — sauf la dérive où la copie est strictement en retard sur la source (aucune ligne propre à la copie) : ce n'est pas une dérive à trancher mais un rattrapage, l'update l'absorbe, aucun tranchage ne s'y attend.
2. Un contrôle en erreur (exit 2, « source introuvable... chemin du distribution.yaml périmé ») se répare avant de reprendre : recâbler la clé `source` du `distribution.yaml` du profil installé vers le chemin actuel de sa distribution, puis relancer le contrôle — un `hermes profile update` sur une source morte échoue sur « Cannot resolve distribution source », la correction de la clé seule débloque la mise à jour et préserve config, mémoires et branchement mémoire.
3. Rafraîchir : `yes | hermes profile update narragora` (le pipe `yes |` passe la confirmation interactive, sans TTY la commande s'annule et la passe se croit faite alors qu'elle a été annulée).
4. Vérifier la fidélité après : même contrôle de dérive, verdict « PROFIL FIDÈLE » attendu. Après la mise à jour, vérifier que le `terminal.cwd`, le `.env` et le branchement mémoire (plugin, `plugins.enabled`, `hindsight/config.json`) sont préservés — un compte rendu de mise à jour le dit explicitement.
5. Rendre compte : version de la distribution appliquée, fichiers rechargés, ce qui est préservé (config, mémoires, sessions, `.env`).

L'audit des apprentissages du profil — ce qu'il a retenu en session et ce qui mérite l'upscalage vers la source de distribution — vit dans [references/auditer-apprentissages-enquete.md](references/auditer-apprentissages-enquete.md).

## L'ouverture d'une enquête

La référence complète vit dans [references/creer-enquete.md](references/creer-enquete.md) — la suivre pas à pas. Vue d'ensemble : vérifier la stack du poste, créer ou rejoindre le dépôt, déployer l'instance LightRAG profilée sur son port, assembler le `.env` privé du `Bibliotheque/RAG/`. L'ouverture ne crée ni profil Hermes ni banque mémoire.

## La procédure de renommage

1. Déplacer le dossier du dépôt : `mv ~/.narragora/<ancien-nom>/ ~/.narragora/<nouveau-nom>/`.
2. Recâbler l'instance LightRAG : nom du service, `profiles:`, montage bind et `env_file` dans le compose racine, port inchangé ou réattribué. Le bloc profilé suit la référence lightrag de la skill Gérer la stack (`Hermes Agent/profil-narragora/skills/gerer-la-stack/references/lightrag.md`). La clé de la section `instances_lightrag` du `narragora-config.yaml` du dépôt suit le nom du conteneur : la réécrire, sinon `llm-config.py` ne retrouve plus l'instance.
3. Recâbler le `.env` du `Bibliotheque/RAG/` du dépôt : `WORKSPACE=enquete-<nouveau-nom>`.
4. Recâbler le dépôt distant : son renommage se décide avec le professionnel.
5. Vérifier : tour réel du profil, health de l'instance.

## La procédure de fermeture

1. Recevoir l'ordre du professionnel, jamais fermer de sa propre initiative. S'assurer que le dépôt local est propre et poussé (les vagues non poussées se signalent, elles ne se ferment pas par-dessus).
2. Arrêter l'instance : `docker compose -f ~/.narragora/docker-compose.yml --profile <nom-enquete> stop` (le service profilé s'éteint, le compose racine continue). La mécanique du service profilé vit dans la référence lightrag de la skill Gérer la stack (`Hermes Agent/profil-narragora/skills/gerer-la-stack/references/lightrag.md`).
3. Retirer le bloc service du compose racine (`--profile` retiré aussi, un bloc orphelin casse le fichier) et sa section sous `instances_lightrag`, une clé sans service fait échouer `llm-config.py` — le gabarit du bloc vit dans la même référence lightrag.
4. Le dépôt local dans `~/.narragora/<nom-enquete>/` reste en place : il appartient à l'enquête. Son sort (archivage, conservation, suppression) revient au professionnel.
5. Rendre compte : instance arrêtée et bloc retiré, dépôt conservé, profil et banque mémoire intacts.

## Les pièges

- Le profil unique et sa banque ne se suppriment pas à la fermeture d'une enquête : arrêter l'instance et retirer le bloc compose suffit. `hermes profile delete` ne se joue jamais dans le cycle d'une enquête.
- `hermes profile delete` ne demande pas si l'instance tourne : si le profil devait être retiré du poste sur ordre explicite, arrêter toutes les instances et retirer leurs blocs avant.
- Le nom de l'enquête se choisit une fois : il touche le dossier du dépôt, le workspace LightRAG, le bloc compose, la clé de sa section `instances_lightrag` et souvent le dépôt distant. Un renommage recâble tout, rien ne suit automatiquement.
- La banque mémoire ne se renomme pas avec l'enquête : elle reste `hermes-narragora`, une seule pour le poste. Aucune banque ne se crée, se renomme ni ne se supprime à l'ouverture ou à la fermeture d'une enquête.
- Le contrôle de dérive se joue avant la mise à jour, pas seulement après : une dérive non triée avant un `hermes profile update` est détruite par lui, sans retour.
- Un écart de doctrine signalé sur le profil (un geste raté dans une session) se diagnostique dans la dernière session du profil (session_search, paramètre `profile`) : le compte rendu du profil dit ce qu'il croit, les messages d'appels d'outils (`role_filter` tool) disent ce qu'il a fait — un blocage se diagnostique sur ces appels, reproduit en direct sur le poste, jamais sur le seul compte rendu. Distinguer l'appel direct d'un service (curl/urllib dans execute_code) de l'outil du poste qui le porte : l'outil embarque les secours du poste (repli sans clé, retry), l'appel direct échoue là où l'outil passe — un blocage sur appel direct ne condamne pas le service. Le correctif de doctrine se porte à la source de la distribution, puis se répercute par mise à jour — jamais sur la copie installée seule. Un profil qui se corrige lui-même en session sème la dérive au contrôle suivant, sa correction locale est perdue au prochain update.
- Les dépôts d'enquête ne se suppriment jamais d'initiative : le dépôt appartient à l'enquête, même fermée.
- Une correction de doctrine éditée dans les sources de distribution (`Hermes Agent/profil-narragora/`) laisse le profil installé en « dérive » au contrôle suivant : vérifier le diff avant de conclure au tranchage — la copie strictement identique moins les nouvelles lignes de la source n'est pas une dérive d'installation parallèle mais le rattrapage attendu, l'`hermes profile update` l'absorbe sans reversement.

## Le rôle du professionnel

Décider de l'installation, de la mise à jour, de l'ouverture, du renommage et de la fermeture. L'agent exécute les gestes et rend compte ; la fermeture d'une enquête ne s'improvise pas en conversation, elle se décide, le dépôt en jeu n'appartient pas au dispositif.
