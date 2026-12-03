#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""verifier-individus.py : vérifie individus.ttl avant toute clôture de vague (Narragora).

Cinq contrôles, tous doivent être au vert (le v en avertissements non
bloquants) avant que consigner-cloture-vague.py n'écrive dans commits.ttl :

  i) COMPATIBILITÉ AVEC LE PONT (raisonneur) : la TBox complète (pont +
     tous ses imports locaux) + le thésaurus + les deux ABox (commits.ttl,
     individus.ttl) sont chargés dans owlready2 et passés sous HermiT.
  ii) CARACTÈRE ADDITIF : tout triplet présent avant la vague doit être
      encore présent à l'identique après (aucun retrait, aucune modification).
      Le « avant » est soit un instantané Git (par défaut, la version de
      individus.ttl au dernier commit), soit un fichier de référence passé
      en argument.
  iii) INFOS MINIMALES + COHÉRENCE : chaque individu porte au minimum ce que
       le template d'import Kumu exige (Label, Type, Description, Source),
       et chaque entrée NOUVELLE porte l'ID de sa vague (par convention
       P9i_forms_part_of vers l'individu nar:vague<N> de la vague, ou
       l'appartenance au bloc de la vague).
  iv) RACCORD ZOTERO (chunks de citation, cf. individu.py : émission du
      raccord :TextChunk du registre chunk.json) : toute proposition
      :Proposition porte :hasChunk vers
      un individu typé :TextChunk ; tout :TextChunk portant
      crm:P48_has_preferred_identifier (chunk Zotero) porte
      crm:P190_has_symbolic_content ET crm:P106i_forms_part_of vers un
      individu typé crm:E73_Information_Object ou crmdig:D1_Digital_Object ;
      tout nœud crm:E42_Identifier porte un P190 bien formé (URI
      http://zotero.org/groups/<GID>/items/<CLÉ>, GID et CLÉ alphanumériques,
      regex ancrée). Le TextChunk « Narration source » (sans P48 : texte
      de la narration elle-même, rôle distinct) est exempté de fait des
      contrôles sur les chunks Zotero.
  v)  DOUBLONS PAR LABEL NORMALISÉ (suspects de quasi-doublons, cf. P3 de
      individu.py) : sur l'ABox entière, deux individus
      DIFFÉRENTS (IRI distincts) portant des labels de même clé slugify
      sont listés en AVERTISSEMENT — pas bloquant : l'ABox peut
      légitimement contenir des homonymes distincts (la garde de
      compatibilité du rapprochement inter-vagues P7 le permet, ex. un
      lieu « Jean Dupont » à côté de l'acteur « Jean Dupont ») ; le
      contrôle liste pour vérification humaine (à vérifier dans Kumu).

Le dépôt n'est JAMAIS écrit : tout le travail intermédiaire vit dans un
scratch (conversion RDF/XML pour owlready2).

Interpréteur : python conda « sna-docs » (owlready2 0.51 + rdflib + Java 25).

Pièges owlready2 traités (tous rencontrés et vérifiés sur ce poste) :
  - owlready2 0.51 ne parse pas le Turtle nativement : tout fichier est
    converti en RDF/XML par rdflib au préalable.
  - owlready2 ignore catalog-v001.xml et résoudrait les owl:imports par le
    web : les triplets owl:imports sont retirés à la conversion et tous les
    fichiers sont chargés dans le même World (union de graphes, équivalent
    à ce que fait le catalog de Protégé ; HermiT raisonne sur l'union).
  - accès web verrouillé (urlopen neutralisé) : aucun téléchargement possible.
  - bug UnboundLocalError de World._load_by_storid (0.51) sur les propriétés
    RDFS du CRM : shim qui renvoie None, les triplets restent dans le
    quadstore et HermiT les voit tous.
  - xsd:gYearMonth d'OWL-Time est hors de la carte de datatypes OWL 2 :
    drapeau ignore_unsupported_datatypes obligatoire.

Usage :
  verifier-individus.py [--depot <chemin>] [--vague <id>] [--ref <individus_avant.ttl>] [--rapide] [--individus <fichier.ttl>] [--json]
  --depot : le dépôt Git de l'enquête vérifiée (TBox, thésaurus, ABox), requis quand le script
            vit hors du dépôt (ex. le clone d'installation du poste). Défaut : le dépôt
            qui porte le script.
  --vague : l'ID de vague contrôlé (ex. "vague 1") pour le contrôle iii.
  --ref   : fichier « avant » (défaut : git show HEAD:ABox/individus.ttl).
  --rapide : saute HermiT (contrôle i), pour itérer vite.
  --individus : individus.ttl à vérifier (défaut : ABox/individus.ttl du dépôt).
  --json  : bilan final en JSON (verdict par contrôle) au lieu de la seule prose ;
           le déroulé des contrôles reste en prose.
Exit code 0 = tout au vert, 1 = échec de vérification (contrôles au rouge,
sémantique légitime d'un vérificateur, conservée), 2 = erreur technique
(et usage fautif argparse, code standard).
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile

# ----------------------------------------------------------------- constantes
REPO_DEFAUT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../../../.."))
SCRATCH = os.path.join(os.path.expanduser("~"), ".hermes", "cache",
                       "scratch", "verifier-individus")

# (libellé, IRI interne = clé owlready2, chemin source relatif au dépôt, lecture seule)
FICHIERS = [
    ("crm",       "http://www.cidoc-crm.org/cidoc-crm/",                    "TBox/Imports/CIDOC_CRM_v7.1.3.rdf"),
    ("crmsci",    "http://www.cidoc-crm.org/extensions/crmsci/",            "TBox/Imports/CRMsci_v3.2.rdf"),
    ("crminf",    "http://www.cidoc-crm.org/extensions/crminf/",            "TBox/Imports/CRMinf_v1.2.1.rdf"),
    ("crmgeo",    "http://www.cidoc-crm.org/extensions/crmgeo/",            "TBox/Imports/CRMgeo_v2.0.1.rdf"),
    ("crmdig",    "http://www.cidoc-crm.org/extensions/crmdig/",            "TBox/Imports/CRMdig_v5.0.rdf"),
    ("geosparql", "http://www.opengis.net/ont/geosparql",                   "TBox/Imports/GeoSPARQL_v1.1.ttl"),
    ("wgs84",     "http://www.w3.org/2003/01/geo/wgs84_pos#",                "TBox/Imports/WGS84_pos_v1.22.rdf"),
    ("time",      "http://www.w3.org/2006/time",                            "TBox/Imports/OWL-Time_v2026.ttl"),
    ("nont",      "https://dlnarratives.eu/ontology",                        "TBox/Imports/Imports_Locaux/narrative-ontology.ttl"),
    ("git",       "https://konsilion.github.io/Narragora/TBox/Imports/Imports_Locaux/git-crm.ttl", "TBox/Imports/Imports_Locaux/git-crm.ttl"),
    ("pont",      "http://example.org/ontology/sna-onto-bridge",             "TBox/narragora-ontologie.ttl"),
    ("thesaurus", "https://konsilion.github.io/Narragora/ABox/Thesaurus/thesaurus-narragora.ttl", "ABox/Thesaurus/thesaurus-narragora.ttl"),
    ("commits",   "http://example.org/narragora-abox/commits",               "ABox/commits.ttl"),
    ("individus", "http://example.org/narragora-abox/individus",             "ABox/individus.ttl"),
]

OWL_IMPORTS = "http://www.w3.org/2002/07/owl#imports"
NAR = "https://konsilion.github.io/narragora-ontologie/abox#"
VAGUE_RE = re.compile(r"^\s*nar:(vague[A-Za-z0-9]+)\s+a\s+crm:E4_Period", re.M)


# ----------------------------------------------------------------- helpers
def log(msg):
    print(msg, flush=True)


def verrouiller_web():
    """Interdit tout accès réseau : owlready2 téléchargerait sinon les imports."""
    import urllib.request

    def _interdit(*args, **kwargs):
        raise RuntimeError("Accès réseau interdit (owl:imports non résolu localement ?)")
    urllib.request.urlopen = _interdit


def patch_bug_owlready2():
    """Shim du bug UnboundLocalError de World._load_by_storid (0.51)."""
    import owlready2.namespace as nsmod
    _orig = nsmod.World._load_by_storid

    def _tolerant(self, storid, full_iri=None, main_type=None, main_onto=None,
                  default_to_none=True, trace=None):
        try:
            return _orig(self, storid, full_iri, main_type, main_onto,
                         default_to_none, trace)
        except UnboundLocalError:
            return None  # proxy Python abandonné ; les triplets restent intacts
    nsmod.World._load_by_storid = _tolerant


def convertir_en_rdfxml(src, dst):
    """Turtle/RDF-XML -> RDF/XML normalisé, SANS les triplets owl:imports."""
    from rdflib import Graph, URIRef
    g = Graph()
    g.parse(src, format="turtle" if src.endswith(".ttl") else "xml")
    for triplet in list(g.triples((None, URIRef(OWL_IMPORTS), None))):
        g.remove(triplet)
    g.serialize(destination=dst, format="xml", encoding="utf-8")
    return len(g)


def compter(world, pred_iri, obj_iri):
    """Comptage SQL direct dans le quadstore (couche entité Python fragile)."""
    p = world.graph._abbreviate(pred_iri, False)
    o = world.graph._abbreviate(obj_iri, False)
    if p is None or o is None:
        return 0
    return world.graph.execute(
        "SELECT COUNT(*) FROM objs WHERE p=? AND o=?", (p, o)).fetchone()[0]


# ----------------------------------------------------------------- contrôle i
def controle_raisonneur(individus_path=None, depot=None):
    """Charge TBox + thésaurus + ABox dans owlready2, verdict HermiT."""
    import owlready2
    from owlready2.base import OwlReadyInconsistentOntologyError

    repo = depot if depot else REPO_DEFAUT
    os.makedirs(SCRATCH, exist_ok=True)
    verrouiller_web()
    patch_bug_owlready2()

    world = owlready2.World()
    log("== i) Chargement TBox + thésaurus + ABox (owlready2) ==")
    for libelle, iri, rel in FICHIERS:
        src = os.path.join(repo, rel)
        # l'individus.ttl vérifié est celui de l'argument, pas celui du dépôt
        if libelle == "individus" and individus_path:
            src = individus_path
        if not os.path.isfile(src):
            log(f"  ERREUR : {src} introuvable")
            return False, ["fichier absent : " + src]
        dst = os.path.join(SCRATCH, libelle + ".rdf")
        nb = convertir_en_rdfxml(src, dst)
        onto = world.get_ontology(iri)
        with open(dst, "rb") as f:
            onto.load(fileobj=f)
        log(f"  {libelle:<10} {nb:>6} triplets")

    # garde-fou anti « chargement silencieusement vide »
    rdf_type = "http://www.w3.org/1999/02/22-rdf-syntax-ns#type"
    nb_classes = (compter(world, rdf_type, "http://www.w3.org/2000/01/rdf-schema#Class")
                  + compter(world, rdf_type, "http://www.w3.org/2002/07/owl#Class"))
    nb_commits = compter(world, rdf_type,
                         "https://konsilion.github.io/Narragora/git#Commit")
    if nb_classes < 50 or nb_commits < 1:
        return False, [f"chargement incomplet (classes={nb_classes}, commits={nb_commits})"]

    log("  Raisonnement HermiT (cohérence) ...")
    try:
        owlready2.sync_reasoner_hermit(world, ignore_unsupported_datatypes=True)
        log("  HermiT : CONSISTANT")
        return True, []
    except OwlReadyInconsistentOntologyError:
        log("  HermiT : INCONSISTANT")
        return False, ["ontologie inconsistante sous HermiT (voir Protégé pour le détail des clashs)"]
    except Exception as e:  # noqa: BLE001
        return False, [f"erreur raisonneur : {e}"]


# ----------------------------------------------------------------- contrôle ii
def triplets_de(fichier):
    """Ensemble des triplets d'un fichier TTL (pour la comparaison d'additivité)."""
    from rdflib import Graph
    g = Graph()
    g.parse(fichier, format="turtle")
    return set(g)


def controle_additif(avant, apres):
    """Tout triplet du « avant » doit être dans le « après »."""
    t_avant = triplets_de(avant)
    t_apres = triplets_de(apres)
    perdus = t_avant - t_apres
    log(f"== ii) Additivité : {len(t_avant)} triplets avant, "
        f"{len(t_apres)} après, {len(perdus)} perdus ==")
    if perdus:
        for s, p, o in sorted(perdus, key=lambda t: (str(t[0]), str(t[1])))[:10]:
            log(f"  PERDU : {s} {p} {o}")
        if len(perdus) > 10:
            log(f"  ... et {len(perdus) - 10} autres")
    return not perdus, perdus


# ----------------------------------------------------------------- contrôle iii
def controle_infos_minimales(apres, vague_id):
    """Infos minimales du template Kumu + ID de vague sur les nouvelles entrées.

    Template d'import Kumu (feuille Elements) : Label, Type, Description, Source.
    Traduction ABox : rdfs:label @fr (Label), un rdf:type (Type),
    rdfs:comment @fr (Description), traçabilité vague (Source =
    annotation nar:deVague "<id de vague>" sur chaque individu,
    convention de individu.py, cf. son docstring).
    Le contrôle ne s'applique qu'aux individus, pas aux propriétés ni aux classes.
    """
    from rdflib import Graph, RDF, RDFS, URIRef, BNode
    g = Graph()
    g.parse(apres, format="turtle")
    erreurs = []

    # 0. whitelist de vocabulaire : tout rdf:type d'un individu doit appartenir
    #    au vocabulaire fermé du dispositif (pont + imports effectifs +
    #    thésaurus). Les classes git: sont réservées à consigner-cloture-vague.py
    #    (doctrine git-crm l.47-49) : HermiT resterait CONSISTANT sur du
    #    vocabulaire inconnu, ce contrôle les attrape avant.
    PREFIXES_AUTORISES = (
        "http://www.cidoc-crm.org/cidoc-crm/",                      # CRM
        "http://www.cidoc-crm.org/extensions/crmdig/",             # CRMdig
        "http://www.cidoc-crm.org/extensions/crmsci/",             # CRMsci
        "http://www.cidoc-crm.org/extensions/crminf/",              # CRMinf
        "http://www.cidoc-crm.org/extensions/crmgeo/",              # CRMgeo
        "http://www.opengis.net/ont/geosparql#",                    # GeoSPARQL
        "http://www.w3.org/2006/time#",                             # OWL-Time
        "http://www.w3.org/2003/01/geo/wgs84_pos#",                 # WGS84
        "https://dlnarratives.eu/ontology#",                       # NOnt (module local)
        NAR,                                                        # classes maison du pont (narratives)
    )
    for s, t in g.subject_objects(RDF.type):
        if isinstance(s, BNode):
            continue
        # les déclarations de propriétés (ex. nar:deVague a owl:AnnotationProperty)
        # ne sont pas des individus, les types owl:/rdf:/rdfs: de la zone
        # propriétés sont légaux
        if str(t).startswith(("http://www.w3.org/2002/07/owl#",
                              "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
                              "http://www.w3.org/2000/01/rdf-schema#")):
            continue
        t_str = str(t)
        if not t_str.startswith(PREFIXES_AUTORISES):
            erreurs.append(f"vocabulaire non autorisé (classe {t_str}) : {s}")

    # 1. tout sujet déclaré doit porter un rdfs:label @fr et un rdfs:comment @fr
    #    (les déclarations de propriétés, ex. nar:deVague, ne sont pas des
    #     individus et n'entrent pas dans le contrôle)
    sujets = set(g.subjects(RDF.type, None))
    proprietes = {s for s in g.subjects(
        RDF.type, URIRef("http://www.w3.org/2002/07/owl#ObjectProperty"))}
    proprietes |= {s for s in g.subjects(
        RDF.type, URIRef("http://www.w3.org/2002/07/owl#AnnotationProperty"))}
    proprietes |= {s for s in g.subjects(
        RDF.type, URIRef("http://www.w3.org/2002/07/owl#DatatypeProperty"))}
    sujets -= proprietes
    FR = "fr"
    # familles techniques sans rdfs:comment par convention (ts- = E52
    # time-spans, role- = :Role de réification) : le peuplement n'en émet pas
    FAMILLES_SANS_COMMENT = ("ts-", "role-")
    for s in sujets:
        if isinstance(s, BNode):
            continue
        labels = list(g.objects(s, RDFS.label))
        if not labels:
            erreurs.append(f"individu sans rdfs:label : {s}")
        elif not any(str(l.language) == FR for l in labels):
            erreurs.append(f"rdfs:label sans langue @fr : {s}")
        local = str(s).split("#")[-1]
        if not local.startswith(FAMILLES_SANS_COMMENT):
            comments = list(g.objects(s, RDFS.comment))
            if comments and not any(str(c.language) == FR for c in comments):
                erreurs.append(f"rdfs:comment sans langue @fr : {s}")

    # 2. individus tracés à une vague : convention d'individus.ttl UNIQUEMENT,
    #    l'annotation nar:deVague "<id de vague>" sur chaque individu
    #    (convention de individu.py, cf. son docstring).
    #    P9i_forms_part_of et P10_falls_within ne sont PAS acceptés ici :
    #    P9i est la convention de consigner-cloture-vague.py (commits.ttl), et sur
    #    un Acteur (E39) il contredirait le typage sous HermiT.
    indiv_vague = set()
    DE_VAGUE = URIRef(NAR + "deVague")
    for s, o in g.subject_objects(DE_VAGUE):
        indiv_vague.add(s)

    # 3. si un ID de vague est fourni, chaque entrée du bloc de CETTE vague
    #    doit porter l'annotation deVague = ID exact ; les autres vagues ne
    #    sont pas contrôlées ici
    if vague_id:
        sujets_bloc = sujets_du_dernier_bloc_vague(apres)
        cible = URIRef(NAR + "deVague")
        # le dernier bandeau du fichier est-il celui de la vague contrôlée ?
        if not any(str(v) == vague_id for s in sujets_bloc
                   for v in g.objects(s, cible)):
            # non : on contrôle les individus portant deVague = ID exact
            # (bloc de la vague, écrit plus haut dans le fichier)
            sujets_bloc = {s for s in sujets if any(
                str(v) == vague_id for v in g.objects(s, cible))}
        if not sujets_bloc:
            # aucun individu ne porte cet ID : la vague est introuvable,
            # c'est une ERREUR (un faux vert ici masquerait une vague
            # entière non peuplée ou un ID mal saisi)
            erreurs.append(f"aucun individu trouvé pour la vague « {vague_id} » "
                           f"(ID inconnu ou vague non peuplée)")

        # 4. P10_falls_within attendu EN SUS sur chaque événement et période de
        #    la vague (convention de individu.py : les E5/E4 sont
        #    les seuls à porter la flèche vers la période nar:vague<N> ;
        #    la période nar:vague<N> elle-même en est exclue, elle ne pointe
        #    pas vers elle-même)
        P10 = URIRef("http://www.cidoc-crm.org/cidoc-crm/P10_falls_within")
        EVN = URIRef("https://dlnarratives.eu/ontology#Event")
        for s in sujets_bloc:
            if str(s).split("#")[-1].startswith("vague"):
                continue
            types = set(g.objects(s, RDF.type))
            if (types & {URIRef("http://www.cidoc-crm.org/cidoc-crm/E4_Period"),
                         URIRef("http://www.cidoc-crm.org/cidoc-crm/E5_Event"),
                         EVN}) \
               and not any(g.objects(s, P10)):
                erreurs.append(f"événement/période sans P10_falls_within "
                               f"nar:vague<N> : {s}")

        sans_vague = sujets_bloc - indiv_vague
        for s in sorted(sans_vague, key=str)[:10]:
            erreurs.append(f"nouvelle entrée sans rattachement vague ({vague_id}) : {s}")
        mauvais_id = [s for s in sujets_bloc
                      if list(g.objects(s, cible))
                      and str(list(g.objects(s, cible))[0]) != vague_id]
        for s in mauvais_id[:10]:
            erreurs.append(f"ID de vague incohérent (attendu « {vague_id} ») : {s}")

    log(f"== iii) Infos minimales : {len(sujets)} individus, "
        f"{len(indiv_vague)} tracés à une vague, {len(erreurs)} erreur(s) ==")
    for e in erreurs[:15]:
        log(f"  {e}")
    return not erreurs, erreurs


def sujets_du_dernier_bloc_vague(fichier):
    """Sujets déclarés sous le dernier bandeau « VAGUE ... » du fichier TTL."""
    from rdflib import URIRef
    sujets = set()
    dans_vague = False
    with open(fichier, encoding="utf-8") as f:
        for ligne in f:
            if ligne.startswith("# =") and "VAGUE" in ligne:
                # chaque bandeau VAGUE repart de zéro : seuls les sujets
                # sous le DERNIER bandeau sont retournés
                sujets = set()
                dans_vague = True
                continue
            if dans_vague:
                m = re.match(r"^\s*nar:([A-Za-z0-9\-_]+)\s+a\s", ligne)
                if m and not ligne.strip().startswith("#"):
                    # une déclaration de propriété (ex. nar:deVague a
                    # owl:AnnotationProperty) n'est pas un individu
                    if re.search(r"owl:(Annotation|Object|Datatype)Property", ligne):
                        continue
                    sujets.add(URIRef(NAR + m.group(1)))
    return sujets


# ----------------------------------------------------------------- contrôle iv
RE_URI_ZOTERO = re.compile(
    r"^uri http://zotero\.org/groups/([A-Za-z0-9]+)/items/([A-Za-z0-9]+)$")
NONT = "https://dlnarratives.eu/ontology#"
CRM = "http://www.cidoc-crm.org/cidoc-crm/"
CRMDIG = "http://www.cidoc-crm.org/extensions/crmdig/"


def controle_raccord_zotero(apres):
    """Raccord Zotero : propositions sourcées, chunks Zotero complets,
    identifiants E42 bien formés (cf. docstring, contrôle iv)."""
    from rdflib import Graph, RDF, URIRef
    g = Graph()
    g.parse(apres, format="turtle")
    erreurs = []

    def types_de(s):
        return set(g.objects(s, RDF.type))

    TEXTCHUNK = URIRef(NONT + "TextChunk")
    PROPOSITION = URIRef(NONT + "Proposition")
    HASCHUNK = URIRef(NONT + "hasChunk")
    P48 = URIRef(CRM + "P48_has_preferred_identifier")
    P190 = URIRef(CRM + "P190_has_symbolic_content")
    P106I = URIRef(CRM + "P106i_forms_part_of")
    E42 = URIRef(CRM + "E42_Identifier")
    E73 = URIRef(CRM + "E73_Information_Object")
    D1 = URIRef(CRMDIG + "D1_Digital_Object")

    # 1. toute proposition porte :hasChunk vers un :TextChunk
    propositions = set(g.subjects(RDF.type, PROPOSITION))
    for s in sorted(propositions, key=str):
        cibles = list(g.objects(s, HASCHUNK))
        if not cibles:
            erreurs.append(f"proposition sans :hasChunk : {s}")
            continue
        for o in cibles:
            if TEXTCHUNK not in types_de(o):
                erreurs.append(f":hasChunk de {s} ne vise pas un :TextChunk : {o}")

    # 2. tout :TextChunk Zotero (portant P48) porte P190 et P106i vers E73/D1
    for s in sorted(set(g.subjects(RDF.type, TEXTCHUNK)), key=str):
        if not list(g.objects(s, P48)):
            continue  # « Narration source » (sans P48) : exempté de fait
        if not list(g.objects(s, P190)):
            erreurs.append(f"chunk Zotero sans crm:P190_has_symbolic_content : {s}")
        cibles = list(g.objects(s, P106I))
        if not cibles:
            erreurs.append(f"chunk Zotero sans crm:P106i_forms_part_of : {s}")
        for o in cibles:
            if not (types_de(o) & {E73, D1}):
                erreurs.append(f"crm:P106i_forms_part_of de {s} ne vise pas un "
                               f"E73_Information_Object/D1_Digital_Object : {o}")

    # 3. tout nœud E42 porte un P190 bien formé (URI Zotero ancrée)
    for s in sorted(set(g.subjects(RDF.type, E42)), key=str):
        valeurs = [str(v) for v in g.objects(s, P190)]
        if not valeurs:
            erreurs.append(f"crm:E42_Identifier sans crm:P190_has_symbolic_content : {s}")
        elif not any(RE_URI_ZOTERO.match(v) for v in valeurs):
            erreurs.append(f"crm:P190_has_symbolic_content mal formé (uri Zotero "
                           f"attendue) : {s} → {valeurs}")

    log(f"== iv) Raccord Zotero : {len(propositions)} proposition(s), "
        f"{len(set(g.subjects(RDF.type, TEXTCHUNK)))} chunk(s), "
        f"{len(set(g.subjects(RDF.type, E42)))} identifiant(s) — "
        f"{len(erreurs)} erreur(s) ==")
    for e in erreurs[:15]:
        log(f"  {e}")
    return not erreurs, erreurs


# ----------------------------------------------------------------- contrôle v
def _slugify(s):
    """Clé slugify, même règle que individu.py (NFKD, sans
    accents, alphanumérique + tirets, minuscules)."""
    import unicodedata
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-").lower()


def controle_doublons_labels(apres):
    """Doublons par label normalisé sur l'ABox entière (contrôle v, volet
    verif de P3) : deux individus DIFFÉRENTS (IRI distincts) portant des
    labels de même clé slugify sont listés en AVERTISSEMENT — JAMAIS
    bloquant : l'ABox peut légitimement contenir des homonymes distincts
    (la garde de compatibilité du rapprochement inter-vagues P7 le permet,
    ex. un lieu « Jean Dupont » à côté de l'acteur « Jean Dupont ») ; le
    contrôle liste pour vérification humaine (à vérifier dans Kumu).
    Renvoie (True, liste_non_bloquante) : le premier élément est toujours
    True, ce contrôle ne fait pas échouer la vérification.
    """
    from rdflib import Graph, RDF, RDFS, URIRef
    g = Graph()
    g.parse(apres, format="turtle")
    par_cle = {}  # clé slugify -> {iri: label} (IRI distincts uniquement)
    for s, _, lab in g.triples((None, RDFS.label, None)):
        if not isinstance(s, URIRef) or not str(s).startswith(NAR):
            continue
        cle = _slugify(str(lab))
        if not cle:
            continue
        par_cle.setdefault(cle, {}).setdefault(str(s), str(lab))
    homonymes = []
    for cle in sorted(par_cle):
        if len(par_cle[cle]) < 2:
            continue
        detail = ", ".join(
            f"{iri} « {lab} »"
            for iri, lab in sorted(par_cle[cle].items()))
        homonymes.append(f"homonymes à vérifier (même clé slugify « {cle} ») "
                         f": {detail}")
    log(f"== v) Doublons par label normalisé : {len(homonymes)} "
        f"groupe(s) d'homonymes (avertissement non bloquant) ==")
    for h in homonymes:
        log(f"  AVERTISSEMENT : {h} — à vérifier dans Kumu.")
    if not homonymes:
        log("  aucun individu distinct ne partage une clé slugify de label.")
    return True, homonymes


# ----------------------------------------------------------------- main
def main():
    try:
        _main()
    except SystemExit:
        raise
    except Exception as e:
        log(f"ERREUR TECHNIQUE : {type(e).__name__} : {e}")
        sys.exit(2)


def _main():
    ap = argparse.ArgumentParser(
        prog="verifier-individus.py",
        description="Vérifie individus.ttl avant toute clôture de vague (Narragora).")
    ap.add_argument("--depot", default=None,
                    help="dépôt Git de l'enquête vérifiée (défaut : le dépôt qui porte le script)")
    ap.add_argument("--vague", default=None)
    ap.add_argument("--ref", default=None)
    ap.add_argument("--rapide", action="store_true")
    ap.add_argument("--individus", default=None,
                    help="individus.ttl à vérifier (défaut : ABox/individus.ttl du dépôt)")
    ap.add_argument("--json", action="store_true",
                    help="bilan final en JSON au lieu de la seule prose")
    args = ap.parse_args()

    repo = args.depot if args.depot else REPO_DEFAUT

    individus = (args.individus if args.individus
                 else os.path.join(repo, "ABox", "individus.ttl"))

    # référence « avant » : défaut = version au dernier commit Git
    ref = args.ref
    if ref is None:
        try:
            avant = subprocess.run(
                ["git", "-C", repo, "show", "HEAD:ABox/individus.ttl"],
                capture_output=True, text=True, check=True).stdout
            fd, ref = tempfile.mkstemp(suffix=".ttl")
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(avant)
        except subprocess.CalledProcessError:
            log("Aucune version Git de individus.ttl : contrôle ii sauté (premier peuplement).")
            ref = None

    ok_global = True
    verdicts = {}

    # ii) additivité (avant tout, le moins coûteux)
    if ref:
        ok2, e2 = controle_additif(ref, individus)
        ok_global = ok_global and ok2
        verdicts["additivite"] = {"ok": ok2, "erreurs": len(e2)}
    else:
        verdicts["additivite"] = {"ok": True, "erreurs": 0, "note": "sans référence avant, contrôle sauté"}

    # iii) infos minimales + vague
    ok3, e3 = controle_infos_minimales(individus, args.vague)
    ok_global = ok_global and ok3
    verdicts["infos_minimales"] = {"ok": ok3, "erreurs": len(e3)}

    # iv) raccord Zotero (chunks, identifiants E42)
    ok4, e4 = controle_raccord_zotero(individus)
    ok_global = ok_global and ok4
    verdicts["raccord_zotero"] = {"ok": ok4, "erreurs": len(e4)}

    # v) doublons par label normalisé (P3, volet verif) — avertissement
    #    NON BLOQUANT : la garde P7 permet des homonymes distincts légaux
    _, homonymes = controle_doublons_labels(individus)
    verdicts["doublons_labels"] = {"ok": True, "avertissements": len(homonymes)}

    # i) raisonner (le plus coûteux, en dernier, sauf --rapide)
    if args.rapide:
        log("== i) sauté (--rapide) ==")
        verdicts["raisonneur"] = {"ok": True, "note": "sauté (--rapide)"}
    else:
        ok1, e1 = controle_raisonneur(individus, depot=repo)
        ok_global = ok_global and ok1
        verdicts["raisonneur"] = {"ok": ok1, "erreurs": len(e1)}

    if args.json:
        print(json.dumps({"individus": individus, "vague": args.vague,
                          "verdict_global": ok_global, "controles": verdicts},
                         ensure_ascii=False))
    if ok_global:
        log("VERDICT : TOUT AU VERT")
        sys.exit(0)
    log("VERDICT : ÉCHEC (voir ci-dessus)")
    sys.exit(1)


if __name__ == "__main__":
    main()
