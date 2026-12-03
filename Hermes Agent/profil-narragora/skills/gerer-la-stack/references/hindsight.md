# Le serveur Hindsight et ses banques mémoire

Hindsight porte les mémoires long terme de tous les profils du poste : son serveur, sa base, une banque mémoire par profil. L'usage de la mémoire par les profils appartient à la skill commune `utiliser-hindsight` de la distribution.

## Le déploiement du serveur et de sa base

Le serveur et sa base se déploient en premier dans l'ordre de la stack, à partir du modèle officiel (compose external-pg de vectorize-io/hindsight) :

```bash
docker compose -f ~/.narragora/docker-compose.yml up -d hindsight-db hindsight
```

Les variables privées de Hindsight vivent dans le `.env` de la stack (le mot de passe de sa base, la clé du LLM qui sert le service), chaque clé est demandée au professionnel au moment où le déploiement l'appelle, elle vit dans le `.env`, jamais dans le chat.

Les ports suivent le poste : si un autre Hindsight tourne déjà sur 8888, retenir dans `HINDSIGHT_PORT` le premier port libre suivant (8889, puis 8890, et ainsi de suite) et pointer Hermes sur le port retenu, sinon laisser 8888 ; même règle pour le port de son interface web dans `HINDSIGHT_CP_PORT` (9999 par défaut, premier port libre suivant sinon).

Probe de santé, elle doit répondre (8889 à la place de 8888 si le port a été décalé au déploiement) :

```bash
curl -s http://localhost:8888/health
```

## Les banques mémoire

Une banque mémoire par profil, créée au moment où le profil se met en place, jamais après coup. La sienne, `hermes-<nom-du-profil>`, à l'installation du profil, celle d'une enquête, `hermes-<nom-enquete>`, à la création de l'enquête. La création se fait par l'API du service : l'appel `PUT /v1/default/banks/<banque>` crée la banque si elle manque, la met à jour sinon, la probe `curl -s http://localhost:8888/v1/default/banks` la liste. Pointer Hermes sur le serveur du poste, la mémoire fonctionne sans autre réglage.

Le branchement d'un profil se fait en trois gestes distincts, tous obligatoires — un seul manque et le profil répond juste mais n'écrit rien :

1. le plugin installé dans le profil : `hermes -p <nom-du-profil> plugins install hindsight --yes-deps --enable` ;
2. le plugin activé dans son config : `hermes -p <nom-du-profil> config set plugins.enabled '[hindsight]'` ;
3. le fichier `hindsight/config.json` du profil, `~/.hermes/profiles/<nom-du-profil>/hindsight/config.json`, lu par le plugin Hindsight avant tout autre réglage. Trois valeurs suffisent, le mode `local_external`, l'adresse `api_url` du serveur du poste (8889 à la place de 8888 si le port a été décalé au déploiement) et la banque `bankId` sous `banks` :

```json
{
  "mode": "local_external",
  "api_url": "http://localhost:8889",
  "banks": { "hermes": { "bankId": "hermes-<nom-du-profil>", "budget": "mid", "enabled": true } }
}
```

L'installation d'un profil ne reprend ni les plugins ni les réglages d'un autre profil, chacun porte les siens. Le bloc modèle du profil reste dans son `config.yaml`, ce fichier ne porte que la mémoire.

La vérification se fait par un tour réel du profil, puis par les stats de sa banque, `curl -s http://localhost:8889/v1/default/banks/<banque>/stats`, un échange retenu y apparaît en document. La vérification se fait sur la banque du profil, jamais sur celle d'un autre.

## La gestion courante

1. Sonder la probe de santé avant toute intervention sur le service. Un curl à `000` juste après une mise en route n'est pas un échec, le service répond 30 à 60 secondes après sa mise en route, re-sonder avant de conclure.
2. Vérifier la cohérence de la doctrine en listant les banques, une banque mémoire par profil du poste.
3. Créer une banque mémoire uniquement par l'upsert `PUT /v1/default/banks/<banque>` — un `POST` sur `/v1/default/banks` n'existe pas et répond 405 (Method Not Allowed). En cas de doute sur un verbe, le lire dans l'`openapi.json` du serveur plutôt que de deviner, avant de reprendre. Le `openapi.json` distingue aussi les verbes par famille d'entités : le listage des unités mémoire est un `GET` sur `/v1/default/banks/<banque>/memories/list` (params `limit`/`offset`), le rappel un `POST` sur `…/memories/recall` — un `POST` sur le chemin de listage répond 405 ; croiser le chemin et le verbe exact avant d'appeler.
4. Un profil dont la mémoire n'écrit rien se diagnostique côté serveur : la banque existe (`GET /v1/default/banks`), les requêtes du profil apparaissent dans les logs du serveur, un tour d'un profil connu-bon s'inscrit normalement dans sa banque. Tant que le serveur reçoit et retient, le manqué est côté profil — le diagnostic côté profil vit dans la référence de création de la skill Gérer les profils (`Hermes Agent/profil-narragora/skills/gerer-les-profils/references/creer-enquete.md`).
5. L'écriture du tour dans la banque est asynchrone (retain en arrière-plan côté serveur) : attendre une minute avant de sonder les stats, un `documents: 0` immédiat n'est pas un échec de branchement.

Le gestuel complet vit dans la documentation Narragora, section Hermes Agent, page Gérer la stack ; le descriptif du service dans la section Logiciels, page Hindsight.
