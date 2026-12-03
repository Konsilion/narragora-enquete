# Créer une enquête

La procédure de création d'une enquête, geste après geste, exécutée par le profil installé au nom de l'enquête : le dépôt, l'instance LightRAG, la banque Hindsight. L'initialisation de l'enquête elle-même — la fiche du dépôt, la bibliothèque Zotero, les clés des services — revient à sa première session (skill `enquete-initialisation` de sa distribution) ; ce fichier porte l'exécution concrète de la création et ses pièges.

## Le périmètre

Un dépôt Git créé depuis le template officiel, une instance LightRAG profilée, une banque Hindsight. L'initialisation du périmètre (fiche du dépôt, clés, Zotero) revient au profil à sa première session, une fois que le profil a fixé son dossier de travail, créé ou rejoint le dépôt, déployé l'instance et créé et branché la banque mémoire.

## La procédure

1. **Demander le nom et le statut de l'enquête.** Le nom est un mot unique, le statut détermine la suite : nouvelle enquête → création du dépôt depuis le template, existante → clone et test de push réel.
2. **Vérifier la stack du poste avant tout geste** (`docker compose -f ~/.narragora/docker-compose.yml ps`) : le profil est auto-porteur, il vérifie si les conteneurs nécessaires existent déjà (Qdrant, Hindsight, LightRAG, réseau `narragora_commun`), les crée s'ils sont absents, s'y connecte s'ils sont présents. Plusieurs enquêtes simultanées partagent la même stack, nommée narragora-stack.
3. **Installer le profil** depuis la racine du clone :

```bash
CRAWL4AI_API_TOKEN="$(grep -E '^CRAWL4AI_API_TOKEN=' ~/.narragora/.env | cut -d= -f2-)" \
  hermes profile install "Hermes Agent/profil-narragora" --name <nom-enquete> -y
```

   L'installateur exige les variables d'environnement à l'installation : exporter `CRAWL4AI_API_TOKEN` lu depuis le `.env` de la stack, et passer `-y` pour sauter la confirmation interactive (sans TTY, l'install s'annule). Les autres clés peuvent déjà être marquées ✓ par l'installateur : le ✓ ne certifie qu'une ligne, jamais une valeur.

4. **Appliquer le bloc modèle du poste.** Lire `model`, l'entrée `providers` correspondante et la surcharge `agent.reasoning_overrides` dans le config du profil installateur (`hermes -p <profil-installateur> config get …`), puis les écrire dans le config du nouveau profil par `hermes -p <nom-enquete> config set …` : `model.default`, `model.provider`, `model.key_env`, `model.base_url`, `model.api_mode`, les clés `providers.<provider>.*` et `agent.reasoning_overrides.<modèle> high`. Poser aussi le temps d'attente des questions à illimité : `hermes -p <nom-enquete> config set agent.clarify_timeout 0`, puis `hermes -p <nom-enquete> config get agent.clarify_timeout` pour vérifier (la valeur résolue par défaut est 90, pas celle du config racine : un config de profil n'hérite pas du config racine, la clé ne se propage ni par héritage ni par installation, elle se pose sur chaque profil).
5. **Assembler le `.env` du nouveau profil.** Le profil ne lit que son propre `.env`. Y brancher, sans jamais afficher de valeur :
   - les clés citées dans `key_env` et les clés des services, copiées depuis le `.env` du profil installateur (`~/.hermes/profiles/<profil-installateur>/.env`) ;
   - `CRAWL4AI_API_TOKEN`, copié du `.env` de la stack (`~/.narragora/.env`) ;
   - une clé absente ou vide partout sur le poste (vérifier longueurs dans les `.env` connus et l'environnement, jamais afficher les valeurs) devient un placeholder vide dans le `.env` et un point signalé au professionnel.
   Droits 600 : `umask 077` avant l'écriture, `chmod 600` après.
6. **Semer la mémoire.** Copier la version de référence `MEMORY.md` du dépôt (`Hermes Agent/profil-narragora/MEMORY.md`) dans le dossier du nouveau profil avant sa première session.
7. **Créer ou rejoindre le dépôt.** Le dépôt d'enquête est privé : cloner et tester le push passent par l'askpass du point 8, le gestuel authentifié complet vit dans la skill `enquete-git` (poussée dans le dépôt officiel).
   - **Enquête nouvelle.** Générer le dépôt depuis le template officiel `Konsilion/narragora-enquete` par l'API GitHub (POST `repos/Konsilion/narragora-enquete/generate`, champ `name`, visibilité demandée au professionnel si non tranchée), puis le cloner. Vérifier l'identité du compte par `GET /user` au besoin.
   - **Enquête existante.** Cloner le dépôt (askpass, point 8), puis vérifier les droits d'écriture par un test de push réel, poussé par le même askpass (gabarit du point 8, `git clone` remplacé par `git push`) ; sans droit, s'arrêter et le dire. Un push nu échoue sur « could not read Username » même avec les droits : l'échec d'authentification n'est pas un manque de droits, distinguer les deux avant de conclure.
   Le clone vit dans `~/.narragora/<nom-enquete>/`.
8. **Cloner un dépôt privé par l'askpass.** Le dépôt d'enquête est privé : le clone anonyme échoue sur « could not read Username ». Passer par l'askpass temporaire qui lit `~/.github-token`, jamais de token dans la ligne de commande :

```bash
ASKPASS=$(mktemp); printf '#!/bin/sh\ncat ~/.github-token\n' > "$ASKPASS"; chmod +x "$ASKPASS"
GIT_ASKPASS="$ASKPASS" GIT_TERMINAL_PROMPT=0 git clone https://github.com/<org>/<nom>.git ~/.narragora/<nom-enquete>
rm -f "$ASKPASS"
```

9. **Fixer le dossier de travail.** `hermes -p <nom-enquete> config set terminal.cwd /home/<utilisateur>/.narragora/<nom-enquete>/`. Puis ouvrir `Bibliotheque/RAG/data` au compte du poste : `chmod 755 "Bases de connaissance/Bibliotheque/RAG/data" && chmod 644 "Bases de connaissance/Bibliotheque/RAG/data/.gitkeep"` dans le clone. L'umask du poste de clonage (077 en général) laisse le dossier en 700 et le fichier suivi en 600, puis l'entrypoint officiel de l'image LightRAG en prend possession à chaque boot (`chown -R` en uid 1000) sans jamais toucher les permissions — git ne peut alors plus traverser le dossier ni lire `.gitkeep` : avertissements à chaque statut, et le profil ne peut plus `git add` un fichier suivi. Le geste se fait avant le premier `up -d`, quand le dossier appartient encore au compte, et ne se refait pas : l'entrypoint préserve les permissions.
10. **Créer le `.env` privé du `Bibliotheque/RAG/` du dépôt.** Le clone ne porte que `.env.example`. Recopier les réglages du poste depuis le `.env` du `Bibliotheque/RAG/` de la Documentation (même `LLM_BINDING`, `LLM_MODEL`, `EMBEDDING_BINDING_HOST`, `EMBEDDING_BINDING_API_KEY` et `LLM_BINDING_API_KEY`), et fixer `WORKSPACE=enquete-<nom-enquete>` — jamais `documentation`. L'hôte et la clé d'embedding copiés doivent servir le modèle épinglé dans le `.env.lightrag` du dépôt d'enquête : si la Documentation a basculé sur un autre fournisseur d'embedding, accorder l'épinglage (modèle et dimension) avant la première ingestion. La clé `LIGHTRAG_API_KEY` est **facultative** : l'invité n'existe que sans clé ET sans `AUTH_ACCOUNTS`, une instance locale sans les deux tourne en accès invité (webui sans login, API sans en-tête) — la générer (`openssl rand -hex 32`) seulement sur demande du professionnel, jamais sans `AUTH_ACCOUNTS` au risque de bloquer la webui (voir Pièges). Attention au piège documenté dans `.env.example` : un modèle qui répond en blocs thinking (glm-5.x) fait crasher l'extraction en v1.5.8, rester sur un modèle à réponse texte simple. Droits : `chmod 640` ; le groupe 1000 s'obtient par `chgrp 1000`, ou, si le compte n'y a pas droit et que sudo demande son mot de passe, par une ACL `setfacl -m u:1000:r <fichier>` (le propriétaire peut la poser, l'uid 1000 du conteneur lit le fichier).
11. **Ajouter le bloc service profilé au compose racine** `~/.narragora/docker-compose.yml`, selon le gabarit en exemple commenté du compose versionné (`Hermes Agent/profil-narragora/narragora-stack/docker-compose.yml`) : nom `lightrag-<nom-enquete>`, `profiles: ["<nom-enquete>"]`, montage bind sur `Bibliotheque/RAG/data`, `Bibliotheque/RAG/.env` en lecture seule et `env_file` sur `Bibliotheque/RAG/env/.env.lightrag`, réseau `commun`. **Valeurs littérales du poste** : un bloc profilé ne porte aucune variable requise (`${VAR:?}`), une interpolation manquante casse le fichier entier même profil éteint. Attribuer le port : distinct de `9621` et des ports des autres enquêtes, vérifié contre les ports en écoute (`ss -tlnp`).
12. **Déployer et vérifier l'instance.**

```bash
docker compose -f ~/.narragora/docker-compose.yml --profile <nom-enquete> up -d
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:<port>/health   # doit répondre 200
```

13. **Créer la banque mémoire Hindsight et brancher le profil.** Selon la skill `narragora-hindsight` : créer la banque `hermes-<nom-enquete>` par l'API du serveur du poste (l'upsert `PUT /v1/default/banks/<banque>)`, installer le plugin Hindsight dans le nouveau profil (`hermes -p <nom-enquete> plugins install hindsight --yes-deps --enable`), l'activer dans son config (`hermes -p <nom-enquete> config set plugins.enabled '[hindsight]'`), écrire son `hindsight/config.json` sur le serveur du poste et la banque, puis vérifier par un tour réel du profil que le tour s'y inscrit. Les trois gestes sont distincts et tous obligatoires — le plugin installé, le config activé, le `config.json` — un seul manque et le profil répond juste mais n'écrit rien.
14. **Rendre compte sobrement.** Une ligne d'ouverture — l'enquête est prête, le profil répond, l'instance et la mémoire sont en place — puis les points qui demandent une décision (clés manquantes, bibliothèque Zotero à créer, visibilité du dépôt) et rien d'autre. Les 13 gestes qui précèdent se sont vérifiés au fil de l'eau : leur détail ne remonte pas, seuls leurs échecs et leurs décisions remontent. Le câblage du périmètre (clés, Zotero) revient au profil, interrogé par son one-shot officiel `hermes -p <nom-enquete> -z "…"` lancé depuis un dossier neutre, pas depuis le clone officiel (le one-shot hérite du dossier d'appel du shell, voir Pièges de branchement mémoire).

## Pièges

- Le montage du `.env` du `Bibliotheque/RAG/` doit exister avant le `up -d` : le service démarre avec un dossier vide monté sur `/app/.env` sinon.
- Le bloc profilé s'allume par `--profile <nom-enquete>`, les commandes nues (`docker compose down`) ne touchent pas les services profilés — c'est voulu, ne pas « corriger » le compose pour l'activer par défaut.
- La bibliothèque Zotero de groupe de l'enquête et les clés manquantes sont des points à lever avec le professionnel, jamais à inventer ni à contourner.
- Les clés manquantes se donnent par script, jamais dans le chat : le professionnel peut vouloir un `.sh` plutôt qu'éditer le `.env` à la main. Copier le gabarit [templates/brancher-cles.sh](../templates/brancher-cles.sh) dans `~/.narragora/brancher-cles-<nom-enquete>.sh`, régler `PROFILE` et `KEY_SPECS`, `chmod 700`. Le script lit `/dev/tty` en saisie masquée (`read -rs`) pour les secrets, en clair pour les identifiants, fait l'upsert dans le `.env` du profil (droits 600) et ne vérifie que des présences.
- Tester un tel script hors du `.env` réel : sans TTY il doit échouer proprement sur `/dev/tty` sans toucher au fichier (vérifier par `md5sum` avant/après). Un test interactif complet en pty (processus en arrière-plan + soumission des saisies) écrit dans le vrai `.env` : n'y recourir qu'avec des valeurs de test, puis restaurer les placeholders vides et revérifier chaque clé par grep.

## Pièges d'authentification LightRAG

- Une `LIGHTRAG_API_KEY` définie **sans** `AUTH_ACCOUNTS` bloque la webui (écran « Configuration des comptes requise ») — le serveur ne propose l'invité que sans clé et sans comptes, c'est un choix du WebUI, pas un bug. Ne jamais générer une clé « par défaut » au câblage d'une instance locale.
- Ne jamais diagnostiquer l'authentification sur le seul `auth_mode: disabled` de `/health` : une requête non authentifiée avec clé configurée n'obtient que les signaux de vie, pas la configuration réelle. Pour reproduire ce que voit l'utilisateur, ouvrir la webui dans un vrai navigateur.
- Un `.env` monté en bind ne se relit pas par `docker compose up -d` (le conteneur n'est pas recréé) : après édition d'un réglage du `.env` du `Bibliotheque/RAG/`, passer par `docker compose restart <service>` et vérifier le nouveau comportement au port publié.

## Pièges de branchement mémoire

- Un one-shot `hermes -p <nom-enquete> -z "…"` hérite du dossier d'appel du shell, pas du `terminal.cwd` du profil : lancé depuis le clone officiel, le profil y lit les fichiers et répond hors de son dépôt d'enquête. Toujours lancer le one-shot de vérification depuis un dossier neutre (`cd /tmp`) et formuler la question sur un contenu qui n'existe que dans le dépôt de l'enquête — une réponse juste depuis un dossier neutre prouve le bon dossier de travail.
- L'écriture du tour dans la banque est asynchrone (retain en arrière-plan côté serveur) : attendre une minute avant de sonder les stats de la banque, un `documents: 0` immédiat n'est pas un échec de branchement.
- Un profil dont la mémoire n'écrit rien n'a pas forcément un problème serveur : tant qu'un tour d'un profil connu-bon s'inscrit normalement dans sa banque, le manqué est côté profil — le chercher dans l'ordre plugin installé → `plugins.enabled` → `hindsight/config.json` (le diagnostic détaillé vit dans la documentation Narragora, section Hermes Agent).
