---
name: gerer-les-profils
description: "Use when créer, mettre à jour, renommer ou fermer un profil d'enquête."
---

# Gérer les profils

Skill du domaine profils du profil Narragora. Elle porte le cycle de vie des profils d'enquête du poste : création, mise à jour, renommage, fermeture. La création détaillée geste après geste vit dans la référence de création ([references/creer-enquete.md](references/creer-enquete.md)) ; cette skill porte la vue d'ensemble du cycle et les gestes qui n'y figurent pas.

## Ce que fait l'agent

1. Il crée une enquête : création complète du profil et de son équipe (dépôt, instance LightRAG, banque mémoire), selon la référence de création. Il rend compte à la fin, l'initialisation de l'enquête (fiche du dépôt, Zotero, clés) revient au profil à sa première session.
2. Il met à jour un profil d'enquête : rafraîchissement depuis la distribution officielle, contrôle de dérive avant et après. La maintenance du standard (SOUL.md, skills, documentation du standard) appartient à l'équipe — le profil consomme son standard, il ne le maintient pas. Le profil garde la main sur son dépôt d'enquête (pull et push de collaboration avec l'équipe), jamais sur sa propre distribution.
3. Il renomme un profil d'enquête (`hermes profile rename <ancien> <nouveau>`) et recâble l'ensemble des attaches : dossier de travail, dépôt local, instance, banque mémoire, bloc compose.
4. Il ferme une enquête sur ordre du professionnel : arrêt de l'instance, suppression du profil, de la banque mémoire et du bloc compose. Le dépôt local reste en place, il appartient à l'enquête.
5. Il rend compte à chaque geste : ce qui est fait et vérifié, les écarts signalés, ce qui reste.

Tout geste de cette skill se fonde sur les commandes réelles lues de leur `--help`, et tout verbe API se lit dans l'`openapi.json` du serveur visé avant d'être cité — la procédure décrit le poste tel qu'il fonctionne, jamais un gestuel deviné.

## La procédure de création

La référence complète vit dans la référence de création ([references/creer-enquete.md](references/creer-enquete.md)) — la suivre pas à pas. Vue d'ensemble :

1. Vérifier la stack du poste (Qdrant, réseau `narragora_commun`), la créer si elle est absente, s'y connecter si elle est présente. La mécanique vit dans la skill Gérer la stack (`Hermes Agent/profil-narragora/skills/gerer-la-stack/SKILL.md`).
2. Installer le profil depuis la distribution `profil-narragora` du dépôt (`hermes profile install … --name <nom-enquete> -y`, avec `CRAWL4AI_API_TOKEN` exporté).
3. Appliquer le bloc modèle du poste, le `clarify_timeout` illimité, assembler le `.env` du profil, semer la mémoire.
4. Créer ou rejoindre le dépôt (askpass pour le privé), fixer le `terminal.cwd` sur le clone dans `~/.narragora/<nom-enquete>/`.
5. Déployer l'instance LightRAG profilée (bloc compose, port attribué, health check). La mécanique vit dans la référence lightrag de la skill Gérer la stack (`Hermes Agent/profil-narragora/skills/gerer-la-stack/references/lightrag.md`).
6. Créer et brancher la banque mémoire `hermes-<nom-enquete>` (trois gestes : plugin, config, `config.json`). La mécanique vit dans la référence hindsight de la skill Gérer la stack (`Hermes Agent/profil-narragora/skills/gerer-la-stack/references/hindsight.md`).
7. Vérifier par un tour réel du profil, lancé depuis un dossier neutre.

## La procédure de mise à jour

1. Contrôler la dérive du profil avant tout geste : `python3 ~/.narragora/narragora/"Hermes Agent/profil-narragora/tools/controler-derive-profil.py" <nom-enquete>`. Une dérive détectée se signale au professionnel, il tranche (reversement vers la source ou suppression de la copie) avant la mise à jour — sauf la dérive où la copie est strictement en retard sur la source (aucune ligne propre à la copie) : ce n'est pas une dérive à trancher mais un rattrapage, l'update l'absorbe, aucun tranchage ne s'y attend.
2. Un contrôle en erreur (exit 2, « source introuvable... chemin du distribution.yaml périmé ») se répare avant de reprendre : recâbler la clé `source` du `distribution.yaml` du profil installé vers le chemin actuel de sa distribution, puis relancer le contrôle — un `hermes profile update` sur une source morte échoue sur « Cannot resolve distribution source », la correction de la clé seule débloque la mise à jour et préserve config, mémoires et branchement mémoire.
3. Rafraîchir : `yes | hermes profile update <nom-enquete>` (le pipe `yes |` passe la confirmation interactive, sans TTY la commande s'annule et la passe se croit faite alors qu'elle a été annulée).
4. Vérifier la fidélité après : même contrôle de dérive, verdict « PROFIL FIDÈLE » attendu. Après la mise à jour, vérifier que le `terminal.cwd`, le `.env` et le branchement mémoire (plugin, `plugins.enabled`, `hindsight/config.json`) sont préservés — un compte rendu de mise à jour le dit explicitement.
5. Rendre compte : version de la distribution appliquée, fichiers rechargés, ce qui est préservé (config, mémoires, sessions, `.env`).

## La procédure de renommage

1. Renommer le profil : `hermes profile rename <ancien-nom> <nouveau-nom>`.
2. Recâbler le dossier de travail : `hermes -p <nouveau-nom> config set terminal.cwd /home/<utilisateur>/.narragora/<nouveau-nom>/` — le dépôt local se déplace (`mv ~/.narragora/<ancien/ ~/.narragora/<nouveau/`), et le dépôt distant porte le nom de l'enquête, son renommage se décide avec le professionnel.
3. Recâbler l'instance LightRAG : nom du service, `profiles:`, montage bind et `env_file` dans le compose racine, port inchangé ou réattribué. Le bloc profilé suit la référence lightrag de la skill Gérer la stack (`Hermes Agent/profil-narragora/skills/gerer-la-stack/references/lightrag.md`).
4. Recâbler la banque mémoire : la banque `hermes-<ancien-nom>` se renomme par l'upsert `PUT /v1/default/banks/hermes-<nouveau-nom>` (les verbes se lisent dans le `openapi.json` du serveur), puis rebranchement du `hindsight/config.json` du profil, et seulement alors suppression `DELETE /v1/default/banks/hermes-<ancien-nom>` — l'ordre inverse perd la mémoire du profil. Le gestuel des banques suit la référence hindsight de la skill Gérer la stack (`Hermes Agent/profil-narragora/skills/gerer-la-stack/references/hindsight.md`).
5. Recâbler le `.env` du `Bibliotheque/RAG/` du dépôt : `WORKSPACE=enquete-<nouveau-nom>`.
6. Vérifier : tour réel du profil depuis un dossier neutre, health de l'instance, stats de la banque.

## La procédure de fermeture

1. Recevoir l'ordre du professionnel, jamais fermer de sa propre initiative. S'assurer que le dépôt local est propre et poussé (les vagues non poussées se signalent, elles ne se ferment pas par-dessus).
2. Arrêter l'instance : `docker compose -f ~/.narragora/docker-compose.yml --profile <nom-enquete> stop` (le service profilé s'éteint, le compose racine continue). La mécanique du service profilé vit dans la référence lightrag de la skill Gérer la stack (`Hermes Agent/profil-narragora/skills/gerer-la-stack/references/lightrag.md`).
3. Retirer le bloc service du compose racine (`--profile` retiré aussi, un bloc orphelin casse le fichier) — le gabarit du bloc vit dans la même référence lightrag.
4. Supprimer la banque mémoire : `DELETE /v1/default/banks/hermes-<nom-enquete>` sur le serveur du poste, vérifier son absence dans `GET /v1/default/banks`. La mécanique des banques vit dans la référence hindsight de la skill Gérer la stack (`Hermes Agent/profil-narragora/skills/gerer-la-stack/references/hindsight.md`).
5. Supprimer le profil : `hermes profile delete <nom-enquete> -y`. La purge de l'identité de session s'effectue par `hermes profile purge-identity <nom-enquete>` si la sortie le demande.
6. Le dépôt local dans `~/.narragora/<nom-enquete>/` reste en place : il appartient à l'enquête, la fermeture du profil ne détruit pas ses données. Son sort (archivage, conservation, suppression) revient au professionnel.
7. Rendre compte : instance arrêtée et bloc retiré, banque supprimée, profil supprimé, dépôt conservé.

## Les pièges

- Le nom d'un profil d'enquête se choisit une fois : il touche le profil Hermes, la banque mémoire, le workspace LightRAG, le bloc compose et souvent le dépôt distant. Un renommage recâble tout, rien ne suit automatiquement.
- `hermes profile delete` ne demande pas si l'instance tourne : arrêter l'instance et retirer le bloc compose avant, sinon le conteneur orphelin survit au profil.
- Le renommage de la banque mémoire n'est pas atomique : créer la nouvelle banque (upsert), vérifier son existence, rebrancher le `config.json`, et seulement alors supprimer l'ancienne — l'ordre inverse perd la mémoire du profil.
- Le contrôle de dérive se joue avant la mise à jour, pas seulement après : une dérive non triée avant un `hermes profile update` est détruite par lui, sans retour.
- Un écart de doctrine signalé sur un profil d'enquête (un geste raté dans une session) se diagnostique dans la dernière session du profil (session_search, paramètre `profile`) : le compte rendu du profil dit ce qu'il croit, les messages d'appels d'outils (`role_filter` tool) disent ce qu'il a fait — un blocage se diagnostique sur ces appels, reproduit en direct sur le poste, jamais sur le seul compte rendu. Distinguer l'appel direct d'un service (curl/urllib dans execute_code) de l'outil du poste qui le porte : l'outil embarque les secours du poste (repli sans clé, retry), l'appel direct échoue là où l'outil passe — un blocage sur appel direct ne condamne pas le service. Le correctif de doctrine se porte à la source de la distribution, puis se répercute par mise à jour — jamais sur la copie installée seule. Un profil qui se corrige lui-même en session sème la dérive au contrôle suivant, sa correction locale est perdue au prochain update.
- Les dépôts d'enquête ne se suppriment jamais d'initiative : le dépôt appartient à l'enquête, même fermée.
- Une correction de doctrine éditée dans les sources de distribution (`Hermes Agent/profil-narragora/`) laisse les profils installés en « dérive » au contrôle suivant : vérifier le diff avant de conclure au tranchage — la copie strictement identique moins les nouvelles lignes de la source n'est pas une dérive d'installation parallèle mais le rattrapage attendu, l'`hermes profile update` l'absorbe sans reversement.

## Les apprentissages d'un profil d'enquête

L'audit des apprentissages d'un profil d'enquête (ce qu'il a retenu en session et ce qui mérite l'upscalage vers la source de distribution : lecture du ledger du curator et de la banque mémoire, triage doctrine portable / pratique d'enquête / fait local) vit dans [references/auditer-apprentissages-enquete.md](references/auditer-apprentissages-enquete.md).

## Le rôle du professionnel

Décider de la création, du renommage et de la fermeture. L'agent exécute les gestes et rend compte ; la fermeture d'une enquête ne s'improvise pas en conversation, elle se décide, le dépôt en jeu n'appartient pas au dispositif.
