---
name: narragora-hindsight
description: "Use when déployer ou gérer le service Hindsight du poste."
---

# Gestion Hindsight

Skill du domaine mémoire, propre au miroir de maintenance du dépôt officiel. Elle porte le déploiement et la gestion du service Hindsight du poste, son serveur et sa base, et la création des banques mémoire des profils. L'usage de la mémoire par les profils est porté par la skill commune `utiliser-hindsight` de la distribution.

## Ce que fait l'agent

1. Il déploie le serveur Hindsight et sa base dans la stack racine du poste, en premier dans l'ordre de déploiement, à partir du modèle officiel (compose external-pg de vectorize-io/hindsight). Hindsight porte les mémoires de tous les profils du poste, une banque mémoire par profil.
2. Il vérifie le service par sa probe de santé, sur le port retenu au déploiement.
3. Il crée la banque mémoire d'un profil au moment où le profil se met en place, la banque naît avec le profil, jamais après coup. La sienne, `hermes-<nom-du-profil>`, à l'installation du profil, celle d'une enquête suivante, `hermes-<nom-enquete>`, à la création de l'enquête, créée et branchée en même temps que l'instance LightRAG.

## La procédure de déploiement

1. Compléter les variables privées de Hindsight dans le `.env` de la stack (le mot de passe de sa base, la clé du LLM qui sert le service), chaque clé est demandée au professionnel au moment où le déploiement l'appelle, elle vit dans le `.env`, jamais dans le chat.
2. Les ports suivent le poste : si un autre Hindsight tourne déjà sur 8888, retenir dans `HINDSIGHT_PORT` le premier port libre suivant (8889, puis 8890, et ainsi de suite) et pointer Hermes sur le port retenu, sinon laisser 8888 ; même règle pour le port de son interface web dans `HINDSIGHT_CP_PORT` (9999 par défaut, premier port libre suivant sinon).
3. Déployer la base puis le serveur :

```bash
docker compose -f ~/.narragora/docker-compose.yml up -d hindsight-db hindsight
```

4. Vérifier la probe de santé du serveur, elle doit répondre (8889 à la place de 8888 si le port a été décalé au déploiement) :

```bash
curl -s http://localhost:8888/health
```

5. Créer la banque mémoire du profil par l'API du service, l'appel `PUT /v1/default/banks/<banque>` crée la banque si elle manque, la met à jour sinon, la probe `curl -s http://localhost:8888/v1/default/banks` la liste. Pointer Hermes sur le serveur du poste, la mémoire fonctionne sans autre réglage.
6. Brancher un profil sur le serveur et sa banque par le fichier `hindsight/config.json` du profil, `~/.hermes/profiles/<nom-du-profil>/hindsight/config.json`, lu par le plugin Hindsight avant tout autre réglage. Le plugin doit être installé dans le profil et activé dans son config, sinon le fichier n'est jamais lu : l'installation d'un profil ne reprend ni les plugins ni les réglages d'un autre profil, chacun porte les siens. L'installer par `hermes -p <nom-du-profil> plugins install hindsight --yes-deps --enable`, l'activer par `hermes -p <nom-du-profil> config set plugins.enabled '[hindsight]'`. Trois valeurs suffisent dans le fichier, le mode `local_external`, l'adresse `api_url` du serveur du poste (8889 à la place de 8888 si le port a été décalé au déploiement) et la banque `bankId` sous `banks`. Le bloc modèle du profil reste dans son `config.yaml`, ce fichier ne porte que la mémoire :

```json
{
  "mode": "local_external",
  "api_url": "http://localhost:8889",
  "banks": { "hermes": { "bankId": "hermes-<nom-du-profil>", "budget": "mid", "enabled": true } }
}
```

7. Vérifier le branchement par un tour réel du profil, puis par les stats de sa banque, `curl -s http://localhost:8889/v1/default/banks/<banque>/stats`, un échange retenu y apparaît en document. La vérification se fait sur la banque du profil, jamais sur celle d'un autre.

## La gestion courante

1. Sonder la probe de santé avant toute intervention sur le service. Un curl à `000` juste après une mise en route n'est pas un échec, le service répond 30 à 60 secondes après sa mise en route, re-sonder avant de conclure.
2. Vérifier la cohérence de la doctrine en listant les banques, une banque mémoire par profil du poste.
3. Créer une banque mémoire uniquement par l'upsert `PUT /v1/default/banks/<banque>` — `POST /v1/default/banks` n'existe pas Method Not Allowed, En cas de doute sur un verbe, le lire dans l'`openapi.json` du serveur plutôt que de deviner, avant de reprendre. Le `openapi.json` distingue aussi les verbes par famille d'entités : le listage des unités mémoire est un `GET` sur `/v1/default/banks/<banque>/memories/list` (params `limit`/`offset`), le rappel un `POST` sur `…/memories/recall` — un `POST` sur le chemin de listage répond 405 ; croiser le chemin et le verbe exact avant d'appeler.
4. Un profil dont la mémoire n'écrit rien (tour réel sans document dans sa banque, aucune requête dans les logs du serveur) se diagnostique dans l'ordre : plugin installé dans le profil (`hermes -p <nom-du-profil> plugins list`, il doit y apparaître — les plugins globaux du profil par défaut ne se partagent pas, chaque profil porte son dossier `plugins/`), puis `plugins.enabled` dans son config, puis `hindsight/config.json`. Le plugin s'installe par `hermes -p <nom-du-profil> plugins install hindsight --yes-deps --enable` (grep `-i hindsight` le confirme dans la sortie), l'écriture du tour se vérifie dans les stats de la banque après un délai court (le retain est asynchrone, attendre une minute avant de conclure à l'échec).
5. Le gestuel complet vit dans la documentation Narragora, section Services locaux, pages Hindsight et La stack Narragora.

## Le rôle du professionnel

Fournir la clé du LLM qui sert Hindsight. L'agent demande la clé au moment où le déploiement l'appelle, le professionnel la fournit et valide chaque étape dont l'agent rend compte.
