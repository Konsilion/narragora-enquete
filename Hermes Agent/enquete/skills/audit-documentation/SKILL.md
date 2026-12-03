---
name: audit-documentation
description: "Use when auditer la cohérence de la documentation de Narragora."
---

# Auditer la documentation

Skill du domaine audit, propre à la zone libre du dépôt officiel, portée pour l'audit de cohérence de la documentation. Elle porte l'audit complet de cohérence de la documentation, conduit par sous-agents en lecture seule dont chaque constat se re-vérifie puis se corrige depuis la session principale. Elle ne porte pas le chantier d'écriture ordinaire (skill narragora-docs) ni les passes grep systématiques, dont le gestuel vit dans la référence balayage de la skill narragora-docs (`Hermes Agent/profil-narragora/skills/narragora-docs/references/balayage-coherence.md`), elle porte le tour d'audit complet et son protocole de preuve.

## Ce que fait l'agent

1. Il découpe la documentation en zones disjointes et audite chaque zone par un sous-agent en lecture seule. Un sous-agent rend une liste de constats cités (fichier, ligne, phrase exacte), il ne patche rien, ne commite rien, ne build rien.
2. Il re-vérifie chaque constat lui-même avant de le tenir pour vrai, grep sur la phrase citée puis lecture du fichier et de ses voisins. Un constat non re-vérifié n'existe pas, et un silence de sous-agent se sonde par échantillon avant d'être cru.
3. Il classe les constats, erreur confirmée, arbitrage, avis. Les erreurs confirmées se corrigent depuis la session principale selon la procédure de chantier de la skill narragora-docs, les arbitrages attendent le tranchage du professionnel.
4. Il rend compte au niveau production, les constats trouvés, corrigés, en attente, le build et ce qui reste. Une passe d'audit sans build strict complet reste ouverte.

## La procédure d'audit

1. Délimiter le périmètre et le découper en zones disjointes, une zone par sous-agent, aucun fichier dans deux zones. Le découpage type, pages des services et de l'installation, pages des profils et de leurs skills, pages conceptuelles et tutoriel, page carrefour de la logique système, distributions et gabarits sous `Hermes Agent/`.
2. Écrire le mandat de chaque sous-agent avant de le lancer, la lecture seule stricte, les critères de l'audit ci-dessous, la doctrine de référence à contrôler contre (le glossaire du vocabulaire consacré, la logique système, les pages pivots), l'obligation de citer fichier, ligne et phrase exacte, l'interdiction de patcher, commiter ou builder. Les fichiers `SOUL.md` des distributions se lisent mais ne se retouchent pas en passe d'audit, la voix du profil relève du professionnel.
3. Lancer les sous-agents en parallèle et les laisser finir. Un sous-agent ne retourne que des constats, jamais un correctif.
4. Re-vérifier chaque constat depuis la session principale, grep la phrase citée, lire le fichier et son contexte. Le constat survit ou tombe, rien ne se corrige sur la foi du sous-agent seul.
5. Corriger les erreurs confirmées selon la procédure de chantier de la skill narragora-docs, grep de l'ancienne phrase sur tout le dépôt avant commit, gabarits et blocs fence compris. Une correction sur un fichier de distribution alimente sa page par inclusion, la retouche double de l'ancien gestuel n'existe plus. Seuil de délégation : jusqu'à quinze constats confirmés par zone, la session principale patche elle-même ; au-delà pour une zone, elle délègue sa correction à un sous-agent de correction, un par zone, mandaté avec les constats re-vérifiés de sa zone et la discipline de chantier de la skill narragora-docs (le fichier lié `references/pieges-edition.md` est donné au mandat, lu avant d'écrire). La re-vérification des corrections, le grep de clôture et le build ne se délèguent jamais.
6. Clôturer par le build strict complet après purge de `site/`, puis sonder le HTML servi des pages d'embarquement touchées, le build strict ne voit pas les casses de rendu (piège 19 de narragora-docs). Si des fichiers de distribution (`Hermes Agent/`) ont été corrigés, rafraîchir les profils installés (`yes | hermes profile update <profil>`) et passer le contrôle de dérive — un profil installé qui garde l'ancienne doctrine est un résiduel de l'audit.
7. Rendre compte, le compte des constats par classe, les corrections appliquées, les arbitrages ouverts, le build, et ce qui reste.
8. Si un chantier parallèle committe sur l'arbre pendant ou après la passe, rejouer les sondes des corrections et le grep de clôture sur l'arbre committé — une réécriture réintroduit des défauts dans des fichiers que la correction n'avait pas touchés, et l'audit ne se referme qu'une fois l'intégration vérifiée.

## Les critères de l'audit

Chaque critère se vérifie sur les fichiers réels du dépôt, jamais au souvenir d'une page.

1. **Liens.** Chaque cible relative existe sur disque, ancres comprises. Un lien dans un fichier embarqué se résout depuis sa page d'embarquement, pas depuis le fichier source (piège 16 de narragora-docs).
2. **Cohérence.** Un mécanisme, une doctrine, les clés, les chemins, les ports, les gestes. Deux pages qui disent deux choses d'un même mécanisme sont un écart, même si chacune se lit bien seule.
3. **Doublons.** Une information vit à un seul endroit, chaque redite se réduit à un lien vers la page qui la porte. Un doublon qui diverge, deux formulations d'un même geste, est double écart, il redouble et il contredit.
4. **Hygiène.** Coquilles et casses, placeholders divergents d'une même commande, comptes en prose confrontés au réel, phrases hors style du site, vocabulaire consacré du glossaire, aucun synonyme parallèle pour un concept déjà nommé.
5. **Logique.** Chaque page a une raison d'être et un périmètre réel, l'ordre de lecture de la navigation tient, les charnières entre pages bouclent sans trou ni doublon, un titre nomme le périmètre réel de sa page.
6. **Propositions contraires ou datées.** Une phrase qui contredit la doctrine en vigueur, un ancien chemin, un ancien nom, une version révolue, une promesse que la source réelle ne tient pas, un fichier cité absent, une étape promise et manquante. Le grep d'ancienne doctrine sur tout le dépôt les révèle, gabarits et blocs fence compris.
7. **Poids en contexte.** La masse de prose qui entre en contexte au chargement. Un corps de skill dont la masse dépasse le gestuel courant se scande : le corps garde la procédure et renvoie, le détail (pièges, cas d'espèce) vit dans un fichier lié `references/` lu au besoin — un doublon du corps et de sa référence est un écart de ce critère. Le constat se vérifie au fichier réel, jamais au souvenir du nombre de mots.

## Les pièges

- Le transcript d'un sous-agent masque les chaînes à forme de secret (noms de variables d'API, jetons) : un constat de « placeholder cassé » cité depuis un transcript peut être un artefact de ce masquage. La re-vérification se fait sur les octets réels du fichier, par sondes booléennes (« la ligne contient-elle la variable ? »), jamais sur le texte du transcript.

- Un sous-agent qui patche, commite ou build casse le protocole, ses changements se rejettent et sa zone se re-audite.
- Un constat sans citation exacte, fichier, ligne, phrase, ne se re-vérifie pas, il tombe d'office.
- L'arbre de travail peut porter des chantiers étrangers, jamais de `git add -A` (piège 2 de narragora-docs).
- Le build est incrémental, purger `site/` avant le build de clôture (piège 10 de narragora-docs).
- Une correction limitée à la page d'origine laisse la phrase fausse dans les pages sœurs et les gabarits, le grep de l'ancienne phrase couvre tout le dépôt (pièges 6 à 8 de narragora-docs).
- Une correction de vocabulaire consacré se grep par **terme**, pas par phrase : les occurrences sœurs vivent dans d'autres fichiers sous des tournures différentes, la phrase exacte corrigée ne les attrape pas.
- Un constat « fichier absent » se re-vérifie par `search_files (target='files')` avant d'être cru : un renommage de fichier ou de dossier pendant la passe rend le chemin cité périmé sans que le fichier ait disparu.
- Le compte rendu d'audit se fonde sur les constats re-vérifiés et le build, jamais sur l'impression de lecture des sous-agents.

## Le rôle du professionnel

Trancher les arbitrages, un écart d'opinion qui n'est pas une erreur factuelle, et décider des moments de commit et de push. L'agent audite, re-vérifie, corrige les erreurs confirmées et rend compte. La voix du profil (`SOUL.md`) et les arbitrages éditoriaux lui restent.
