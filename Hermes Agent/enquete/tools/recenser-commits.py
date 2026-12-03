#!/usr/bin/env python3
"""recenser-commits.py : synchronise l'ABox commits.ttl avec git log (Narragora).

Wrapper fin du module abox_git.py (profil-narragora/tools/) : le bloc de préfixes, la
lecture du journal Git, les IRI partagés (commit, acteur, dépôt) et l'émission
des blocs Turtle vivent dans le module commun ; ce script n'assume que la
garde anti-écrasement, le câblage des arguments et le bilan final.

Doctrine du module git-crm v2 (https://konsilion.github.io/Narragora/TBox/Imports/Imports_Locaux/git-crm.ttl) :
  - un individu git:Commit par commit du dépôt
  - message  -> crm:P3_has_note
  - auteur   -> git:auteur (rdfs:subPropertyOf crm:P14_carried_out_by), vers un individu E39_Actor
  - date     -> git:le (rdfs:subPropertyOf crm:P4_has_time-span), vers un individu E52_Time-Span
    portant crm:P82a_begin_of_the_begin / P82b_end_of_the_end (xsd:dateTime, la seule
    date du OWL 2 datatype map acceptée par HermiT/Pellet)
  - dépôt    -> git:dansDepot vers un individu crmdig:D1_Digital_Object (le repo
    Narragora, aucune classe git, cf. note de conception du module)

Idempotent : le fichier est régénéré intégralement à chaque exécution, l'IRI de
chaque individu est stable (dérivé du hash Git), un re-run ne duplique rien.
Sans argument : dépôt officiel de Narragora par défaut (résolu par
abox_git.resoudre_depot), sortie dans `ABox/commits.ttl` à la racine du dépôt.
"""
import os
import sys
import json
import datetime

sys.path.insert(0, os.path.abspath(os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "..",
    "profil-narragora", "tools")))
import abox_git


def main():
    import argparse
    parseur = argparse.ArgumentParser(
        prog="recenser-commits.py",
        description="Recense les commits du dépôt Git dans l'ABox commits.ttl "
                    "(régénération intégrale, mode « w »).")
    parseur.add_argument(
        "--depot", default=None,
        help="Chemin du dépôt Git à recenser (défaut : dépôt officiel Narragora, "
             "résolu par abox_git.resoudre_depot).")
    parseur.add_argument(
        "--sortie", default=None,
        help="Chemin du fichier TTL à écrire (défaut : DEPOT/ABox/commits.ttl).")
    parseur.add_argument(
        "--json", action="store_true",
        help="Sortir le bilan en JSON au lieu de la prose.")
    arguments = parseur.parse_args()

    try:
        depot = (arguments.depot if arguments.depot is not None
                 else abox_git.resoudre_depot())
    except RuntimeError as err:
        sys.exit(f"recenser-commits.py : dépôt Narragora introuvable — {err}")
    if not os.path.isdir(os.path.join(depot, ".git")):
        # usage fautif : dépôt inexistant ou pas un dépôt Git → code 2
        parseur.error(f"{depot} n'est pas un dépôt Git (pas de sous-répertoire .git)")
    sortie = (arguments.sortie if arguments.sortie is not None
              else os.path.join(depot, "ABox", "commits.ttl"))

    # garde anti-écrasement : ce script régénère le fichier en mode « w »,
    # il ne doit jamais effacer des clôtures de vague consignées par
    # consigner-cloture-vague.py (blocs « VAGUE », git:Branch, git:Merge, P9i)
    if os.path.exists(sortie):
        with open(sortie, encoding="utf-8") as f:
            deja = f.read()
        if ("VAGUE" in deja or "git:Branch" in deja
                or "git:Merge" in deja or "P9i_forms_part_of" in deja):
            sys.exit(f"REFUS : {sortie} contient déjà des clôtures de vague "
                     "(blocs VAGUE, git:Branch/git:Merge ou rattachements P9i) "
                     "consignées par consigner-cloture-vague.py. Ce script les "
                     "écraserait. Si c'est vraiment voulu, régénérer "
                     "commits.ttl ailleurs puis réutiliser consigner-cloture-vague.py.")

    commits = abox_git.lire_commits(depot)

    acteurs = {}   # email -> IRI locale de l'acteur (module abox_git)
    noms = {}      # email -> nom d'affichage du premier commit
    for c in commits:
        if c["ae"] not in acteurs:
            acteurs[c["ae"]] = abox_git.iri_acteur(c["ae"])
            noms[c["ae"]] = c["an"]

    out = [abox_git.PREFIXES]
    out.append("# ---------------------------------------------------------------------------")
    out.append("# Depot Narragora (crmdig:D1, aucune classe git, cf. module git-crm)")
    out.append("# ---------------------------------------------------------------------------")
    out.append(f"nar:{abox_git.IRI_DEPOT} a crmdig:D1_Digital_Object ;")
    out.append('    rdfs:label "Depot Git de la documentation Narragora"@fr ;')
    out.append(f'    rdfs:comment "Le depot Git {depot}, generé par recenser-commits.py le {datetime.date.today().isoformat()}."@fr .')
    out.append("")
    # acteurs
    out.append("# ---------------------------------------------------------------------------")
    out.append("# Acteurs (E39)")
    out.append("# ---------------------------------------------------------------------------")
    for ae, iri in sorted(acteurs.items()):
        out.append(f"nar:{iri} a crm:E39_Actor ;")
        out.append(f'    rdfs:label "{abox_git.ttl_escape(noms[ae])}"@fr .')
    out.append("")
    # commits
    out.append("# ---------------------------------------------------------------------------")
    out.append(f"# Commits ({len(commits)}), synchronisés depuis git log")
    out.append("# ---------------------------------------------------------------------------")
    out.extend(abox_git.blocs_commits(commits, acteurs, abox_git.IRI_DEPOT))

    with open(sortie, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    if arguments.json:
        print(json.dumps({"sortie": sortie, "commits": len(commits),
                          "acteurs": len(acteurs)}, ensure_ascii=False))
    else:
        print(f"{sortie} : {len(commits)} commits, {len(acteurs)} acteur(s)")


if __name__ == "__main__":
    main()
