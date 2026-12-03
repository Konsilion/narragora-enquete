#!/usr/bin/env python3
"""abox_git.py : module partagé des scripts ABox Git de Narragora.

Ce module extrait, une seule fois, les invariants partagés par les deux
scripts qui peuplent l'ABox Git (commits.ttl) : le recensement intégral
d'un dépôt (mode « w », régénération complète) et la clôture d'une vague
d'enquête (mode « a », additif strict).

DOCTRINE — idempotence croisée. Les IRI partagées — l'individu d'un commit
(« commit » + 12 premiers caractères du hash), l'acteur dérivé du slug de
l'email, le dépôt (« depotNarragora ») — sont la clé d'idempotence CROISÉE
des deux régimes : un commit déjà recensé ne reçoit que son rattachement
P9i (crm:P9i_forms_part_of) à la clôture parce que son IRI est identique de
part et d'autre ; toute divergence de règle entre les émetteurs duplique
l'individu en silence. Ces IRI vivent dans ce module, une seule fois,
désormais.

IMPORT DEPUIS LES SCRIPTS APPELANTS. Ce module vit dans
profil-narragora/tools/, à côté de consigner-cloture-vague.py ; l'autre
appelant, recenser-commits.py, vit dans enquete/tools/. Le geste d'import,
depuis le script appelant : insérer le répertoire du module dans sys.path
depuis __file__ du script appelant, puis importer le module —

consigner-cloture-vague.py (le module est voisin) :

    import os, sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import abox_git

recenser-commits.py (le module est deux niveaux plus haut, puis
profil-narragora/tools/) :

    import os, sys
    sys.path.insert(0, os.path.abspath(os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", "..",
        "profil-narragora", "tools")))
    import abox_git

Les chemins du poste ne vivent que dans les arguments d'appel des scripts,
jamais dans ce module.
"""
import os
import re
import subprocess

PREFIXES = """@prefix git:  <https://konsilion.github.io/Narragora/git#> .
@prefix nar:  <https://konsilion.github.io/narragora-ontologie/abox#> .
@prefix crm:  <http://www.cidoc-crm.org/cidoc-crm/> .
@prefix crmdig: <http://www.cidoc-crm.org/extensions/crmdig/> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix owl:  <http://www.w3.org/2002/07/owl#> .
@prefix xsd:  <http://www.w3.org/2001/XMLSchema#> .

# ---------------------------------------------------------------------------
# Proprietes maison de l'ABox (sous-proprietes des P officielles du CRM,
# aucune contrainte sur les termes officiels, cf. regle anti-hijacking)
# ---------------------------------------------------------------------------
git:auteur a owl:ObjectProperty ;
    rdfs:subPropertyOf crm:P14_carried_out_by ;
    rdfs:domain git:Commit ;
    rdfs:comment "L'auteur du commit, acteur de la saisie"@fr .

git:le a owl:ObjectProperty ;
    rdfs:subPropertyOf crm:P4_has_time-span ;
    rdfs:domain git:Commit ;
    rdfs:comment "La date de prise du commit"@fr .

git:dansDepot a owl:ObjectProperty ;
    rdfs:subPropertyOf crm:P12_occurred_in_the_presence_of ;
    rdfs:comment "Le depot Git dans lequel le commit a ete pris"@fr .

git:hash a owl:DatatypeProperty ;
    rdfs:comment "L'empreinte SHA-1 du commit, identifiant natif Git"@fr .

"""

# Séparateur de champ du journal Git : le placeholder %x1f de
# « git log --format » produit le caractère de contrôle US (unit separator,
# chr(31)), sur lequel chaque ligne de sortie est redécoupée au parse.
# Format EXACT des deux scripts d'origine, à l'octet près.
FORMAT_LOG = "%H%x1f%an%x1f%ae%x1f%cI%x1f%s"


def ttl_escape(s): return s.replace("\\", "\\\\").replace('"', '\\"')


def slug(s):
    """IRI lisible : lettres/chiffres seulement, minuscule."""
    return re.sub(r"[^a-z0-9]", "", s.lower())


def git(depot, *args):
    r = subprocess.run(["git", "-C", depot, *args],
                       capture_output=True, text=True, check=True)
    return r.stdout.strip()


def lire_commits(depot, *rev_args):
    """Lit le journal Git du dépôt et retourne la liste des commits.

    Lance « git -C depot log --reverse » suivi de rev_args (plages de
    révision, branches) avec le format FORMAT_LOG, capture stdout, découpe
    chaque ligne sur le séparateur chr(31) en 5 champs et retourne une liste
    de dictionnaires aux clés h, an, ae, date, sujet — comportement à
    l'identique de la boucle de parsing des deux scripts d'origine.
    """
    r = subprocess.run(
        ["git", "-C", depot, "log", "--reverse", *rev_args,
         "--format=" + FORMAT_LOG],
        capture_output=True, text=True, check=True)
    commits = []
    for l in r.stdout.splitlines():
        if not l.strip():
            continue
        h, an, ae, date, sujet = l.split(chr(31), 4)
        commits.append(dict(h=h, an=an, ae=ae, date=date, sujet=sujet))
    return commits


def iri_commit(h):
    """IRI locale de l'individu d'un commit : « commit » + 12 premiers
    caractères du hash. Clé d'idempotence partagée par les deux régimes."""
    return "commit" + h[:12]


IRI_DEPOT = "depotNarragora"


def iri_acteur(email):
    """IRI locale de l'acteur : « acteur » + slug de l'email, réduit à 40.

    Slug UNIFIÉ : mise en minuscules puis suppression de tout caractère hors
    lettres minuscules et chiffres (regex à l'identique de la fonction slug
    documentée de consigner-cloture-vague.py). Les deux scripts d'origine
    divergeaient ici — recenser-commits.py préservait la casse,
    consigner-cloture-vague.py mettait en minuscules — ce module unifie sur la
    règle documentée « IRI lisible : lettres/chiffres seulement, minuscule » :
    l'idempotence croisée l'exige, un même email doit produire le même IRI
    dans les deux régimes.
    """
    return "acteur" + slug(email)[:40]


def resoudre_depot(depart=None):
    """Retourne le chemin absolu du dépôt Narragora englobant.

    Remonte parent par parent depuis le répertoire de ce fichier (__file__),
    ou depuis « depart » s'il est fourni (chemin de fichier ou de répertoire,
    absolu ou relatif), jusqu'au premier répertoire portant À LA FOIS un
    sous-répertoire « .git » et un sous-répertoire « ABox ». Lève une
    exception explicite si aucun ancêtre ne les porte.

    Cette résolution remplace l'ancienne constante DEPOT_DEFAUT, construite
    par un chemin relatif « ../../../../../.. » figé depuis __file__, qui
    casse à tout changement de profondeur du script appelant.
    """
    if depart is None:
        rep = os.path.dirname(os.path.abspath(__file__))
    else:
        rep = os.path.abspath(depart)
        if not os.path.isdir(rep):
            rep = os.path.dirname(rep)
    origine = rep
    while True:
        if (os.path.isdir(os.path.join(rep, ".git"))
                and os.path.isdir(os.path.join(rep, "ABox"))):
            return rep
        parent = os.path.dirname(rep)
        if parent == rep:
            raise RuntimeError(
                "resoudre_depot : aucun ancêtre de " + repr(origine)
                + " ne porte à la fois un sous-répertoire .git et un "
                "sous-répertoire ABox — le chemin donné n'est pas dans un "
                "dépôt Narragora.")
        rep = parent


def blocs_commits(commits, acteurs, iri_depot):
    """Émet les blocs Turtle des commits : individu git:Commit puis Time-Span.

    L'appelant fournit :
      - commits : un dict de commit isolé ou une liste de dicts de commit
        (clés h, an, ae, date, sujet, telles que lire_commits les produit) ;
      - acteurs : pour une liste de commits, un dict email -> IRI locale
        d'acteur (celle d'iri_acteur) ; pour un dict de commit isolé, l'IRI
        locale d'acteur du commit suffit, passée telle quelle ;
      - iri_depot : l'IRI locale du dépôt (IRI_DEPOT).

    Retourne la liste des lignes Turtle : pour chaque commit, le bloc
    d'individu git:Commit puis le bloc « ts- » de l'E52_Time-Span, à
    l'identique de l'émission de recenser-commits.py — git:dansDepot y est
    terminé par un POINT FINAL, jamais un point-virgule : un point-virgule
    en fin de bloc suivi d'un nouveau sujet est du Turtle invalide (défaut
    historique de consigner-cloture-vague.py, corrigé ici par construction).
    Chaque bloc est suivi d'une ligne vide, comme dans l'émission d'origine.
    """
    if isinstance(commits, dict):
        commits = [commits]
    if isinstance(acteurs, str):
        acteurs = {c["ae"]: acteurs for c in commits}
    lignes = []
    for c in commits:
        iri = iri_commit(c["h"])
        acteur_iri = acteurs[c["ae"]]
        lignes.append(f"nar:{iri} a git:Commit ;")
        lignes.append(f'    rdfs:label "{ttl_escape(c["sujet"][:80])}"@fr ;')
        lignes.append(f'    git:hash "{c["h"]}"^^xsd:string ;')
        lignes.append(f'    crm:P3_has_note "{ttl_escape(c["sujet"])}"@fr ;')
        lignes.append(f"    git:auteur nar:{acteur_iri} ;")
        lignes.append(f"    git:le nar:ts-{iri} ;")
        lignes.append(f"    git:dansDepot nar:{iri_depot} .")
        lignes.append(f"nar:ts-{iri} a crm:E52_Time-Span ;")
        lignes.append(f'    crm:P82a_begin_of_the_begin "{c["date"]}"^^xsd:dateTime ;')
        lignes.append(f'    crm:P82b_end_of_the_end "{c["date"]}"^^xsd:dateTime .')
        lignes.append("")
    return lignes
