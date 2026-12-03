# Auditer les apprentissages du profil

Référence de la skill gerer-les-profils. Procédure pour instruire la question « le profil a-t-il retenu des choses qui méritent l'upscalage vers Narragora ? » : lire ce que le profil unique a appris en session (corrections de ses skills, souvenirs), trier ce qui est portable vers la source de distribution, et distinguer doctrine, fait local et pratique d'enquête. Elle complète le contrôle de dérive (`controler-derive-profil.py`), qui compare des fichiers : ici on instruit le **contenu** des écarts et de la mémoire.

## Les sources à lire

1. **Le contrôle de dérive** d'abord : `python3 ~/.narragora/narragora/"Hermes Agent/profil-narragora/tools/controler-derive-profil.py" narragora`. La source et le périmètre se lisent dans le `distribution.yaml` du profil installé, jamais devinés du nom. Le verdict exit 0 (fidèle) ne clôt pas l'audit : un profil peut avoir retenu l'essentiel dans sa banque mémoire sans toucher ses skills, la suite s'instruit toujours.
2. **Le ledger du curator**, `~/.hermes/profiles/narragora/skills/.curator_ledger.jsonl` : un JSON par geste de modification de skill, il dit quelles skills ont été patchées et quand — les timestamps rapprochés signalent un reversement ou un rafraîchissement de passe plutôt qu'une dérive organique.
3. **La banque mémoire** du profil, `hermes-narragora` sur le serveur Hindsight du poste : une seule banque pour toutes les enquêtes. Les mémoires propres à une enquête portent le tag du nom de l'enquête, le triage s'appuie sur ce tag. L'API REST liste les unités brutes que les outils du profil (rappel sémantique, injection automatique) ne rendent pas en session. Lire le `openapi.json` du serveur pour les verbes avant d'appeler : le listage des unités mémoire est un `GET …/memories/list` (params `limit`/`offset`), le rappel un `POST …/memories/recall`. La banque se lit **en lecture seule** — jamais de retain, de curate ni de suppression dedans.
4. **Le diff complet** des fichiers divergents (`diff -u source copie`), et la liste des fichiers propres à la copie (les `references/` créés en session n'apparaissent pas dans les fichiers divergents — le contrôle ne compare que les fichiers de la source, leur doctrine se cherche par la liste des fichiers de chaque côté).

## Le triage du contenu

Chaque écart ou souvenir se classe en une de trois natures, le compte rendu au professionnel suit ce découpage :

| Nature | Signature | Traitement |
|---|---|---|
| **Doctrine portable** | Piège appris, geste de réparation, précision de périmètre — vrai sur tout poste | À reverser vers la source sous `Hermes Agent/profil-narragora/`, puis build strict et mise à jour du profil |
| **Pratique d'enquête** | Décision propre à une enquête vivante (choix de tags, organisation d'un corpus) | Se signale au professionnel pour arbitrage : doctrine générale, ou add-on local dans « Hermes Agent/profil-narragora/ » du dépôt de l'enquête (même nom de fichier que la skill) |
| **Fait local** | Chemin du poste, nom propre, réglage d'une machine, secret | Ne se reverse jamais ; se neutralise dans toute addition reversée |

Un souvenir peut être **faux dans une direction** : la banque peut dire qu'une règle est « inscrite dans la skill » alors que la source porte toujours la doctrine ancienne. Vérifier chaque règle citée par grep contre la source réelle — les fichiers font foi, la mémoire décrit un état qui peut être périmé. Le cas grave signalé au professionnel : la source enseigne une doctrine contredite par l'expérience réelle d'une enquête (une erreur commise puis corrigée en session) — c'est une correction à porter à la source en priorité, pas seulement une addition.

## Les pièges de l'audit

- Ne pas confondre dérive de session et correction déjà reversée : le clone du dépôt officiel peut porter des fichiers modifiés non commités (première passe d'un reversement) — `git status` du clone avant de conclure à une divergence, et lire le diff des fichiers non commités pour savoir ce qui est déjà en route.
- L'échantillonnage de la banque mémoire se prend sur la sortie la plus brute (paramètre de limite au plafond) : les 200 premières unités couvrent généralement l'essentiel d'une session de chantier, mais vérifier le total servi avant de conclure à l'exhaustif. Le triage écarte d'abord les unités des autres enquêtes par leur tag.
- Un souvenir dupliqué est UNE règle : la banque retient plusieurs fois la même décision (injection automatique, retraits successifs) ; le compte rendu fusionne, il n'énumère pas les reprises.
- Un `--json` non supporté par le script de contrôle ne se contourne pas : la sortie prose fait foi, l'audit la lit telle quelle.
