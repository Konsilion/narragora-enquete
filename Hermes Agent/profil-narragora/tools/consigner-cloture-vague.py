#!/usr/bin/env python3
"""consigner-cloture-vague.py : consigne la clôture d'une vague d'enquête dans commits.ttl (Narragora).

UNIQUEMENT ce script écrit dans commits.ttl en mode additif ; le recensement
intégral du dépôt (mode « w ») vit dans recenser-commits.py. Il est utilisé à
la clôture d'une vague, quand verifier-individus.py est au vert. Il enregistre
ce que la vague apporte à la branche principale du dépôt Git de l'enquête :

  - un individu git:Branch (la vague, E4_Period) ;
  - un individu git:Commit par commit propre à la vague (git log
    merge-base..vague, les commits ramenés sur la branche principale au merge,
    ou présents dans la branche si elle n'est pas encore fusionnée) ;
  - un individu git:Merge si la vague est déjà fusionnée (le commit de merge
    sur la branche principale, relié à la vague par P134_continued).

Ne sont PAS enregistrés : le travail interne à la vague (réunions,
allers-retours, négociations propres au travail de groupe), ni les échanges
d'une réunion, sauf si les enquêteurs en font une vague en tant que telle —
et alors seule sa production finale (le compte rendu, la narration de la
réunion) vit dans individus.ttl, pas dans ce fichier.

Doctrine du module git-crm (TBox/Imports/Imports_Locaux/git-crm.ttl) :
  - les vagues sont additives, le merge est union de graphes ;
  - chaque commit : message -> crm:P3_has_note, auteur -> git:auteur
    (subPropertyOf P14_carried_out_by), date -> git:le (subPropertyOf
    P4_has_time-span, P82a/P82b en xsd:dateTime), dépôt -> git:dansDepot
    (subPropertyOf P12_occurred_in_the_presence_of) vers un crmdig:D1,
    vague -> crm:P9i_forms_part_of (P10_falls_within a pour domaine E92,
    inutilisable pour un commit, qui est un E7) ; un commit déjà consigné
    par recenser-commits.py ne reçoit QUE ce rattachement.

MODE ADDITIF STRICT : le fichier n'est jamais réécrit ni nettoyé, les nouveaux
blocs s'ajoutent à la suite. L'idempotence vient des IRIs stables (dérivés du
hash Git et du nom de branche) : un re-run ne duplique rien, les individus déjà
présents sont sautés. Si le fichier n'existe pas encore, l'en-tête de préfixes
est écrit d'abord.

Import du module voisin : les invariants partagés avec recenser-commits.py
(format du journal Git, IRI de commit/acteur/dépôt, préfixes) vivent dans
le module voisin abox_git.py, importé depuis le répertoire du script.

Usage :
  python consigner-cloture-vague.py --depot <depot> --branche-principale <branche> --vague <branche_vague> [--sortie commits.ttl] [--json]
  ex. python consigner-cloture-vague.py --depot /chemin/depot-enquete --branche-principale master --vague vague-1 --sortie ABox/commits.ttl
Exit codes : 0 succès ; 1 anomalie de données (branche inexistante, re-parse
rdflib échoué) ; 2 usage fautif (argparse).
"""
import argparse
import datetime
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import abox_git


def iri_existantes(fichier):
    """IRIs nar: déjà déclarées dans le fichier (mode additif : on saute)."""
    iri = set()
    try:
        with open(fichier, encoding="utf-8") as f:
            contenu = f.read()
        for m in re.finditer(r"^\s*nar:([A-Za-z0-9\-_]+)\s+a\s", contenu, re.M):
            iri.add(m.group(1))
    except FileNotFoundError:
        pass
    return iri


def rattachements_existants(fichier):
    """IRIs de commits déjà rattachés à une vague par P9i_forms_part_of.

    Le rattachement est écrit même pour un individu déjà déclaré (cas d'un
    commit consigné par recenser-commits.py, qui ne consigne jamais P9i) :
    on ne saute que s'il porte déjà le rattachement.
    """
    try:
        with open(fichier, encoding="utf-8") as f:
            contenu = f.read()
    except FileNotFoundError:
        return set()
    return set(re.findall(r"nar:(commit[A-Za-z0-9]+)\s+crm:P9i_forms_part_of\s+",
                          contenu))


def commits_de_la_vague(depot, principale, vague):
    """Commits propres à la vague : ce qu'elle apporte à la branche principale.

    Vague fusionnée : les commits entre le premier et le second parent du commit
    de merge (merge^1..merge^2), le merge-base ayant glissé au sommet de la vague.
    Vague non fusionnée : les commits depuis le merge-base avec la branche
    principale.
    """
    merge = commit_merge(depot, principale, vague)
    if merge:
        return abox_git.lire_commits(depot, f"{merge['h']}^1..{merge['h']}^2")
    try:
        base = abox_git.git(depot, "merge-base", principale, vague)
    except subprocess.CalledProcessError:
        base = ""
    if not base:
        # branches sans ancêtre commun : toute la branche est la vague
        return abox_git.lire_commits(depot, vague)
    return abox_git.lire_commits(depot, f"{base}..{vague}")


def commit_merge(depot, principale, vague):
    """Le commit de merge sur la branche principale, si la vague est fusionnée."""
    tip = abox_git.git(depot, "rev-parse", vague)
    out = abox_git.git(depot, "log", "--merges", "--first-parent", principale,
                       "--format=%H%x1f%an%x1f%ae%x1f%cI%x1f%s%x1f%P")
    for l in out.splitlines():
        h, an, ae, date, sujet, parents = l.split("\x1f", 5)
        if tip in parents.split():
            return dict(h=h, an=an, ae=ae, date=date, sujet=sujet)
    return None


def main():
    parseur = argparse.ArgumentParser(
        prog="consigner-cloture-vague.py",
        description="Consigne la clôture d'une vague d'enquête dans l'ABox "
                    "commits.ttl (mode additif strict).")
    parseur.add_argument(
        "--depot", required=True,
        help="Chemin du dépôt Git de l'enquête (requis).")
    parseur.add_argument(
        "--branche-principale", required=True, dest="branche_principale",
        help="Branche principale du dépôt (ex. master) (requis).")
    parseur.add_argument(
        "--vague", required=True,
        help="Branche Git de la vague à clôturer (ex. vague-1) (requis).")
    parseur.add_argument(
        "--sortie", default=None,
        help="Chemin du fichier TTL à compléter (défaut : DEPOT/ABox/commits.ttl).")
    parseur.add_argument(
        "--json", action="store_true",
        help="Sortir le bilan en JSON au lieu de la prose.")
    arguments = parseur.parse_args()

    depot = arguments.depot
    principale = arguments.branche_principale
    vague_nom = arguments.vague
    sortie = (arguments.sortie if arguments.sortie is not None
              else os.path.join(depot, "ABox", "commits.ttl"))

    # anomalies de données : dépôt ou branche inexistants -> exit 1 avec
    # message propre, jamais de traceback
    if not os.path.isdir(os.path.join(depot, ".git")):
        sys.exit(f"consigner-cloture-vague.py : anomalie de données — "
                 f"{depot} n'est pas un dépôt Git (pas de sous-répertoire .git).")
    for branche in (principale, vague_nom):
        r = subprocess.run(["git", "-C", depot, "rev-parse", "--verify",
                            "--quiet", branche],
                           capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit(f"consigner-cloture-vague.py : anomalie de données — "
                     f"la branche « {branche} » n'existe pas dans {depot}.")

    commits = commits_de_la_vague(depot, principale, vague_nom)
    merge = commit_merge(depot, principale, vague_nom)
    if not commits and not merge:
        message = (f"Aucun commit de {vague_nom} hors de {principale}, "
                   f"rien à consigner.")
        if arguments.json:
            print(json.dumps({"sortie": sortie, "vague": vague_nom,
                              "rattachements": 0, "acteurs_nouveaux": 0,
                              "merge": False, "note": message},
                             ensure_ascii=False))
        else:
            print(message)
        return

    nouveau_fichier = not os.path.exists(sortie)
    existantes = iri_existantes(sortie)

    acteurs = {}
    for c in commits + ([merge] if merge else []):
        if c["ae"] not in acteurs:
            acteurs[c["ae"]] = (abox_git.iri_acteur(c["ae"]), c["an"])

    DEPOT_IRI = abox_git.IRI_DEPOT   # même IRI que recenser-commits.py, jamais de doublon
    vague_iri = "vague" + abox_git.slug(vague_nom)

    ajoutes_commits = ajoutes_acteurs = 0
    bloc = []
    bloc.append("# ===========================================================================")
    bloc.append(f"# VAGUE {vague_nom} — clôture consignée le {datetime.date.today().isoformat()}")
    bloc.append(f"# (consigner-cloture-vague.py, {len(commits)} commit(s) propres à la vague,")
    bloc.append("# vers la branche principale" + (", merge effectué)" if merge
                 else ", pas encore fusionnée)"))
    bloc.append("# ===========================================================================")
    bloc.append("")

    # dépôt de l'enquête (crmdig:D1, aucune classe git, cf. module git-crm) :
    # IRI fixe partagée avec recenser-commits.py, sautée si déjà déclarée
    if DEPOT_IRI not in existantes:
        bloc.append("# ---------------------------------------------------------------------------")
        bloc.append("# Dépôt Git de l'enquête (crmdig:D1, aucune classe git)")
        bloc.append("# ---------------------------------------------------------------------------")
        bloc.append(f"nar:{DEPOT_IRI} a crmdig:D1_Digital_Object ;")
        bloc.append(f'    rdfs:label "Dépôt Git {abox_git.ttl_escape(depot)}"@fr ;')
        bloc.append(f'    rdfs:comment "Le dépôt Git de l\'enquête, {abox_git.ttl_escape(depot)}, clôturé par consigner-cloture-vague.py le {datetime.date.today().isoformat()}."@fr .')
        bloc.append("")

    # la vague elle-même (git:Branch, E4_Period)
    if vague_iri not in existantes:
        bloc.append("# ---------------------------------------------------------------------------")
        bloc.append("# La vague d'enquête (git:Branch)")
        bloc.append("# ---------------------------------------------------------------------------")
        bloc.append(f"nar:{vague_iri} a git:Branch ;")
        bloc.append(f'    rdfs:label "Vague {abox_git.ttl_escape(vague_nom)}"@fr ;')
        bloc.append(f'    rdfs:comment "La vague d\'enquête {abox_git.ttl_escape(vague_nom)}, branche Git ramenée sur {abox_git.ttl_escape(principale)} à sa clôture."@fr .')
        bloc.append("")

    # acteurs nouveaux
    nouveaux_acteurs = {ae: v for ae, v in acteurs.items() if v[0] not in existantes}
    if nouveaux_acteurs:
        bloc.append("# ---------------------------------------------------------------------------")
        bloc.append("# Acteurs de la vague (E39)")
        bloc.append("# ---------------------------------------------------------------------------")
        for ae, (iri, an) in sorted(nouveaux_acteurs.items()):
            bloc.append(f"nar:{iri} a crm:E39_Actor ;")
            bloc.append(f'    rdfs:label "{abox_git.ttl_escape(an)}"@fr .')
        bloc.append("")
        ajoutes_acteurs = len(nouveaux_acteurs)

    # commits propres à la vague
    rataches = rattachements_existants(sortie)
    rataches_a_ecrire = [c for c in commits if abox_git.iri_commit(c["h"]) not in rataches]

    # idempotence : si rien à écrire (tout déjà consigné et rattaché), on sort
    # sans toucher au fichier (même le bandeau commentaire, sinon il se
    # duplique à chaque re-run)
    if (DEPOT_IRI in existantes and vague_iri in existantes
            and not rataches_a_ecrire
            and (not merge or "merge" + merge["h"][:12] in existantes)
            and all(abox_git.iri_acteur(ae) in existantes
                    for ae in acteurs)):
        if arguments.json:
            print(json.dumps({"sortie": sortie, "vague": vague_nom,
                              "deja_consignee": True, "rattachements": 0,
                              "acteurs_nouveaux": 0,
                              "merge": bool(merge)},
                             ensure_ascii=False))
        else:
            print(f"{sortie} : vague {vague_nom} déjà consignée, rien à ajouter.")
        return

    bloc.append("# ---------------------------------------------------------------------------")
    bloc.append(f"# Commits de la vague ({len(commits)})")
    bloc.append("# ---------------------------------------------------------------------------")
    for c in commits:
        iri = abox_git.iri_commit(c["h"])
        if iri in rataches:
            # déjà consigné ET déjà rattaché (par un run précédent de ce script)
            continue
        acteur_iri, _ = acteurs[c["ae"]]
        if iri not in existantes:
            bloc.append(f"nar:{iri} a git:Commit ;")
            bloc.append(f'    rdfs:label "{abox_git.ttl_escape(c["sujet"][:80])}"@fr ;')
            bloc.append(f'    git:hash "{c["h"]}"^^xsd:string ;')
            bloc.append(f'    crm:P3_has_note "{abox_git.ttl_escape(c["sujet"])}"@fr ;')
            bloc.append(f"    git:auteur nar:{acteur_iri} ;")
            bloc.append(f"    git:le nar:ts-{iri} ;")
            # point final, à l'identique de l'émission de recenser-commits.py :
            # un point-virgule en fin de bloc suivi d'un nouveau sujet est du
            # Turtle invalide (défaut historique corrigé ici)
            bloc.append(f"    git:dansDepot nar:{DEPOT_IRI} .")
            bloc.append(f"nar:ts-{iri} a crm:E52_Time-Span ;")
            bloc.append(f'    crm:P82a_begin_of_the_begin "{c["date"]}"^^xsd:dateTime ;')
            bloc.append(f'    crm:P82b_end_of_the_end "{c["date"]}"^^xsd:dateTime .')
            bloc.append("")
        # sinon : commit déjà consigné par recenser-commits.py, on ajoute UNIQUEMENT
        # le rattachement à la vague (P9i, la raison d'être de la clôture)
        bloc.append(f"nar:{iri} crm:P9i_forms_part_of nar:{vague_iri} .")
        bloc.append("")
        ajoutes_commits += 1

    # le merge, s'il existe (git:Merge, P134_continued vers la vague fusionnée)
    if merge:
        iri = "merge" + merge["h"][:12]
        if iri not in existantes:
            acteur_iri, _ = acteurs[merge["ae"]]
            bloc.append("# ---------------------------------------------------------------------------")
            bloc.append("# Merge de la vague vers la branche principale (git:Merge)")
            bloc.append("# ---------------------------------------------------------------------------")
            bloc.append(f"nar:{iri} a git:Merge ;")
            bloc.append(f'    rdfs:label "Merge {abox_git.ttl_escape(vague_nom)} vers {abox_git.ttl_escape(principale)}"@fr ;')
            bloc.append(f'    crm:P3_has_note "{abox_git.ttl_escape(merge["sujet"])}"@fr ;')
            # P14/P4 officiels sur le merge (git:auteur/git:le ont pour
            # domaine déclaré git:Commit, le module n'exige que P14 ici)
            bloc.append(f"    crm:P14_carried_out_by nar:{acteur_iri} ;")
            bloc.append(f"    crm:P4_has_time-span nar:ts-{iri} ;")
            bloc.append(f"    git:dansDepot nar:{DEPOT_IRI} ;")
            # P134_continued pointe le sommet de la vague (merge^2, un E7 par
            # l'axiome du module git-crm), pas la branche ; absent si la vague
            # n'a pas de commit propre (plage merge^1..merge^2 vide)
            if commits:
                bloc.append(f"    crm:P134_continued nar:commit{commits[-1]['h'][:12]} .")
            else:
                bloc.append(f'    rdfs:comment "Vague sans commit propre, P134_continued omis (plage merge^1..merge^2 vide)."@fr .')
            bloc.append(f"nar:ts-{iri} a crm:E52_Time-Span ;")
            bloc.append(f'    crm:P82a_begin_of_the_begin "{merge["date"]}"^^xsd:dateTime ;')
            bloc.append(f'    crm:P82b_end_of_the_end "{merge["date"]}"^^xsd:dateTime .')
            bloc.append("")

    # MODE ADDITIF : append à la suite, jamais de réécriture du contenu existant
    with open(sortie, "a", encoding="utf-8") as f:
        if nouveau_fichier:
            f.write(abox_git.PREFIXES)
        f.write("\n".join(bloc) + "\n")

    # re-parse du fichier COMPLET après append : le succès n'est déclaré que
    # si le Turtle produit est valide (doctrine du mode additif) ; un échec
    # est une anomalie de données (exit 1), pas un traceback
    import rdflib
    try:
        g = rdflib.Graph()
        g.parse(sortie, format="turtle")
    except Exception as e:  # noqa: BLE001
        sys.exit(f"consigner-cloture-vague.py : anomalie de données — "
                 f"re-parse rdflib du fichier complet échoué ({e}).")

    if arguments.json:
        print(json.dumps({"sortie": sortie, "vague": vague_nom,
                          "rattachements": ajoutes_commits,
                          "acteurs_nouveaux": ajoutes_acteurs,
                          "merge": bool(merge),
                          "triplets_re_parses": len(g)}, ensure_ascii=False))
    else:
        print(f"{sortie} : vague {vague_nom} consignée, "
              f"{ajoutes_commits} rattachement(s)/commit(s), {ajoutes_acteurs} acteur(s) nouveaux"
              + (", merge enregistré." if merge else ", vague non fusionnée (pas de merge).")
              + f" ({len(g)} triplets re-parsés)")


if __name__ == "__main__":
    main()
