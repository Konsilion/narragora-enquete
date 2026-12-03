#!/usr/bin/env python3
"""chunk.py : chunks de citation d'une vague (Narragora) — localisation,
extraction, registration, fusion, evaluation.

Un chunk est un passage du corpus final qui appuie une assertion : un item
Zotero « document » (« Chunk N ») de la collection « chunks » de la vague,
lié par dc:relation à son inscription du corpus final, portant la citation
exacte dans son champ extra (« Citation Narragora : … ») et une note enfant
(blockquote + « Localisation : … »). Une assertion peut être portée par
plusieurs chunks, un chunk peut appuyer plusieurs assertions
(plusieurs-à-plusieurs) : le lien vit dans Zotero — les chips de citation de
la note d'assertion citent les chunks par leur clé.

Zotero fait foi en cas d'écart : chunk.json (cache reconstruit par
`extraction`) et assertion.json ne sont que des caches. Les états sont des
tags Zotero natifs sur l'item (« inutilisé », « non-sourcée », « inutilisée »),
jamais des notes JSON. Aucune fonction de suppression dans ce script :
uniquement des tags — la suppression d'un item Zotero appartient à l'humain.

ORDRE DE FABRICATION (ordre humain) :
  assertion extraction → chunk localisation → chunk extraction → chunk
  registration → assertion registration → individu extraction → individu
  registration → individu kumu export

PIPELINE OBLIGATOIRE (ordre machine, à chaque vague) :
  chunk evaluation → assertion evaluation → individu evaluation → individu
  kumu evaluation
Le tag « non-sourcée » n'est posé qu'après un passage réel de chunk
localisation (évitée ainsi la suppression prématurée d'individus entre
l'enregistrement de l'assertion et son sourcement).

SOUS-COMMANDES
  localisation   trouver tous les passages du corpus final qui appuient chaque
                 assertion de assertion.json : balayage déterministe des .md
                 du corpus (fenêtre glissante scorée par les termes de
                 l'assertion), candidats écrits dans chunk.json (statut
                 « localise ») et assertion marquée « localisation effectuée ».
  extraction     constituer chunk.json : la collection « chunks » de Zotero
                 relue (cache reconstruit par extraction) y fusionne les
                 candidats de localisation encore absents ; déduplication exacte
                 par (inscription, citation), seuil de 1500 caractères.
  registration   enregistrer dans Zotero les chunks « pret » : pré-validation
                 du lot entier avant toute écriture (un seul chunk fautif
                 rejette le lot, aucune création partielle), item « Chunk N »
                 (numérotation à la suite), déduplication exacte par
                 (inscription, citation) contre la collection — passe
                 idempotente —, relation symétrique, note enfant,
                 vérification après création ; la clé revient dans chunk.json.
  fusion         fusionner deux chunks (cf. RÈGLES DE FUSION).
  evaluation     poser le tag Zotero « inutilisé » sur tout chunk qu'aucune
                 assertion n'utilise plus (chips des notes de la collection
                 « assertions »), le retirer lorsqu'il est à nouveau utilisé.

RÈGLES DE FUSION (strictes) :
  - un chunk ne dépasse pas SEUIL_LONGUEUR = 1500 caractères ;
  - les chunks à fusionner doivent avoir une source commune (même item du
    corpus final) ET un recouvrement de caractères dans ce fichier source
    (les positions début/fin des deux citations dans le .md se recouvrent) ;
  - la fusion conserve l'intégralité des deux chunks : le chunk fusionné est
    le passage source du début le plus antérieur à la fin la plus tardive ;
    refus si le résultat dépasse 1500 caractères ;
  - dans Zotero : le chunk conservé reçoit la citation fusionnée (extra et
    note enfant), les notes d'assertion qui citaient le chunk absorbé sont
    re-pointées sur le chunk conservé (chips et registre CSL), le chunk absorbé
    reçoit le tag « inutilisé » — il n'est jamais supprimé.

Usage :
  python3 chunk.py <sous-commande> --group <id> --collection <clé-chunks> \
      --corpus <clé-corpus-final> --assertions <clé-assertions> [--json]
Groupe : --group ou $ZOTERO_GROUP_ID ; clé API : --api-key ou $ZOTERO_API_KEY.
Codes de sortie : 0 réussite, 1 échec, 2 erreur d'usage.
"""
import argparse
import copy
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from html import escape

API_BASE = "https://api.zotero.org"
NONT = "https://dlnarratives.eu/ontology#"
NAR = "https://konsilion.github.io/narragora-ontologie/abox#"
TYPE_NARRAGORA_DOCUMENT = "Type Narragora : Document (thsna:Document)"
PREF_CITATION = "Citation Narragora : "
RE_TITRE_CHUNK = re.compile(r"^Chunk\s+(\d+)$")
RE_CLE_ITEM = re.compile(r"/items/([A-Za-z0-9]+)")
RE_DATA_CITATION = re.compile(r'data-citation="([^"]*)"')
RE_LOCALISATION = re.compile(r"Localisation\s*:\s*(.*?)</p>", re.S)
SEUIL_LONGUEUR = 1500
TAG_INUTILISE = "inutilisé"
DEFAUT_TIMEOUT = 60
TENTATIVES_MAX = 4
FENETRE_PASSAGE = 1200
PAS_FENETRE = 300
MAX_PASSAGES = 5
MOTS_VIDES = frozenset(
    "les des une est sur dans par pour que qui avec cette ces aux sont été était "
    "comme mais dont cet selon entre ainsi leurs leur elle elles nous vous ils "
    "plus moins alors toujours jamais aussi encore depuis pendant avant après "
    "chez contre vers sans sous dès lors près environ notamment afin ici là donc "
    "ni car si peut être avoir fait font faites même très été cela c'est".split())


class ErreurZotero(Exception):
    """Erreur d'appel API, message sans jamais la clé."""


# --------------------------------------------------------------------------- #
# Client Zotero (conventions partagées de la machinerie Zotero du pipeline)
# --------------------------------------------------------------------------- #
def lire_group_id(valeur):
    """Identifiant du groupe : argument ou $ZOTERO_GROUP_ID ; None si absent."""
    groupe = (valeur or os.environ.get("ZOTERO_GROUP_ID", "")).strip()
    return groupe or None


def lire_cle_api(valeur):
    """Clé API : argument ou $ZOTERO_API_KEY ; None si absente."""
    cle = (valeur or os.environ.get("ZOTERO_API_KEY", "")).strip()
    return cle or None


def appel_api(methode, chemin, cle_api, corps=None, version=None):
    """Un appel API Zotero (corps texte), retries sur 429 selon Retry-After."""
    url = API_BASE + chemin
    entetes = {"Zotero-API-Key": cle_api, "Content-Type": "application/json"}
    if version is not None:
        entetes["If-Unmodified-Since-Version"] = str(version)
    donnees = None
    if corps is not None:
        donnees = json.dumps(corps, ensure_ascii=False).encode("utf-8")
    for tentative in range(1, TENTATIVES_MAX + 1):
        requete = urllib.request.Request(url, data=donnees, headers=entetes, method=methode)
        try:
            with urllib.request.urlopen(requete, timeout=DEFAUT_TIMEOUT) as reponse:
                return reponse.status, reponse.read().decode("utf-8")
        except urllib.error.HTTPError as err:
            texte = err.read().decode("utf-8", errors="replace")
            if err.code == 429 and tentative < TENTATIVES_MAX:
                delai = err.headers.get("Retry-After")
                time.sleep(float(delai) if delai else 2 * tentative)
                continue
            raise ErreurZotero(
                "HTTP %d sur %s %s : %s" % (err.code, methode, chemin, texte[:300])) from err
        except urllib.error.URLError as err:
            if tentative < TENTATIVES_MAX:
                time.sleep(2 * tentative)
                continue
            raise ErreurZotero("Réseau indisponible sur %s %s : %s" % (methode, chemin, err)) from err
    raise ErreurZotero("Trop de tentatives sur %s %s" % (methode, chemin))


def json_api(methode, chemin, cle_api, corps=None, version=None):
    """Appel API décodé ; (statut, objet ou None)."""
    statut, texte = appel_api(methode, chemin, cle_api, corps=corps, version=version)
    return statut, json.loads(texte) if texte.strip() else None


def lire_item(group_id, cle, cle_api):
    """GET d'un item ; None si 404."""
    try:
        _, item = json_api("GET", "/groups/%s/items/%s" % (group_id, cle), cle_api)
        return item
    except ErreurZotero as err:
        if "HTTP 404" in str(err):
            return None
        raise


def balayer_collection(group_id, cle_collection, cle_api):
    """Tous les items d'une collection (pagination incluse)."""
    items, debut = [], 0
    while True:
        chemin = "/groups/%s/collections/%s/items?limit=100&start=%d" % (
            group_id, cle_collection, debut)
        _, page = json_api("GET", chemin, cle_api)
        items.extend(page)
        if len(page) < 100:
            return items
        debut += 100


def lire_enfants(group_id, cle, cle_api):
    """Notes et pièces jointes enfants d'un item."""
    _, enfants = json_api("GET", "/groups/%s/items/%s/children" % (group_id, cle), cle_api)
    return enfants or []


def telecharger_piece(group_id, cle_piece, cle_api):
    """Contenu texte d'une pièce jointe (GET /items/<clé>/file)."""
    _, texte = appel_api("GET", "/groups/%s/items/%s/file" % (group_id, cle_piece), cle_api)
    return texte


def lire_csljson(group_id, cles, cle_api):
    """CSL JSON des items (lots de 10) : {clé: itemData}."""
    resultat = {}
    cles = [c for c in cles if c]
    for debut in range(0, len(cles), 10):
        lot = cles[debut:debut + 10]
        _, reponse = json_api(
            "GET", "/groups/%s/items?format=csljson&itemKey=%s" % (group_id, ",".join(lot)),
            cle_api)
        for item in reponse.get("items", []):
            m = RE_CLE_ITEM.search(item.get("id", ""))
            if m:
                resultat[m.group(1)] = item
    return resultat


def ecrire_item(group_id, cle_api, item, donnees):
    """PUT versionné de l'item complet ; renvoie l'item relu."""
    _, reponse = appel_api("PUT", "/groups/%s/items/%s" % (group_id, item["key"]), cle_api,
                           corps=donnees, version=item["version"])
    return reponse


# --------------------------------------------------------------------------- #
# Utilitaires purs
# --------------------------------------------------------------------------- #
def normaliser(texte):
    """Normalisation d'espaces, la seule tolérance de la comparaison."""
    return " ".join((texte or "").split())


def uri_item(group_id, cle):
    return "http://zotero.org/groups/%s/items/%s" % (group_id, cle)


def cle_depuis_uri(uri):
    """Clé Zotero d'une URI d'item ; None si mal formée."""
    m = RE_CLE_ITEM.search(uri or "")
    return m.group(1) if m else None


def relations_vers_liste(valeur):
    """dc:relation arrive en chaîne simple ou en liste selon le cardinal."""
    if not valeur:
        return []
    return list(valeur) if isinstance(valeur, list) else [valeur]


def citation_depuis_extra(item):
    """Ligne « Citation Narragora : … » du champ extra, sinon None."""
    for ligne in item["data"].get("extra", "").split("\n"):
        if ligne.startswith(PREF_CITATION):
            return ligne[len(PREF_CITATION):]
    return None


def localisation_depuis_notes(enfants):
    """« Localisation : … » de la note enfant (HTML), décodée ; None si absente."""
    for enfant in enfants or []:
        note = enfant["data"].get("note") or ""
        m = RE_LOCALISATION.search(note)
        if m:
            return re.sub(r"<[^>]+>", "", m.group(1)).strip()
    return None


def tags_de(item):
    """Noms des tags natifs de l'item."""
    return [t.get("tag") for t in item["data"].get("tags", []) if t.get("tag")]


def donnees_avec_tag(donnees, tag, present):
    """Copie des données de l'item avec le tag posé (present) ou retiré."""
    copie = copy.deepcopy(donnees)
    tags = [t for t in copie.get("tags", []) if t.get("tag") != tag]
    if present:
        tags.append({"tag": tag, "type": 0})
    copie["tags"] = tags
    return copie


def numero_suivant(chunks):
    """Max des numéros existants + 1, jamais depuis zéro."""
    max_num = 0
    for item in chunks:
        m = RE_TITRE_CHUNK.match(item["data"].get("title", "") or "")
        if m:
            max_num = max(max_num, int(m.group(1)))
    return max_num + 1


def lire_json(chemin, defaut=None):
    """Lit un cache JSON ; défaut si le fichier est absent."""
    if not os.path.isfile(chemin):
        return copy.deepcopy(defaut)
    with open(chemin, encoding="utf-8") as fic:
        return json.load(fic)


def ecrire_json(chemin, contenu):
    """Écrit un cache JSON (indenté, UTF-8)."""
    with open(chemin, "w", encoding="utf-8") as fic:
        json.dump(contenu, fic, ensure_ascii=False, indent=2)
        fic.write("\n")


def longueur_valide(texte, seuil=SEUIL_LONGUEUR):
    """Le texte respecte-t-il le seuil de longueur (caractères, après strip) ?"""
    return len((texte or "").strip()) <= seuil


def termes_significatifs(texte):
    """Mots de 3 caractères et plus, minuscules, hors mots vides."""
    mots = re.findall(r"[0-9A-Za-zÀ-ÖØ-öø-ÿ]{3,}", (texte or "").lower())
    return {m for m in mots if m not in MOTS_VIDES}


def trouver_passages(texte_source, termes, fenetre=FENETRE_PASSAGE, pas=PAS_FENETRE,
                     max_passages=MAX_PASSAGES):
    """Passages du texte source contenant le plus de termes (fenêtre glissante).

    Chaque passage est un extrait verbatim du texte source, borné aux lignes
    les plus proches et jamais au-delà de SEUIL_LONGUEUR ; les passages
    retenus ne se recouvrent pas. Renvoie une liste triée par score
    décroissant : {citation, debut, fin, score} (score = termes présents).
    """
    texte = texte_source or ""
    if not termes or not texte.strip():
        return []
    if len(texte) <= fenetre:
        fenetres = [(0, len(texte))]
    else:
        fenetres = [(d, d + fenetre) for d in range(0, len(texte) - fenetre + 1, pas)]
    scores = []
    for debut, fin in fenetres:
        extrait = texte[debut:fin].lower()
        presents = sum(1 for t in termes if t in extrait)
        if presents:
            scores.append((presents, debut, fin))
    scores.sort(key=lambda x: (-x[0], x[1]))
    retenus = []
    for score, debut, fin in scores:
        if any(debut < f and d < fin for _, d, f in retenus):
            continue
        d, f = etendre_aux_lignes(texte, debut, fin)
        if f - d > SEUIL_LONGUEUR:
            d, f = debut, fin
        retenus.append((score, d, f))
        if len(retenus) == max_passages:
            break
    return [{"citation": texte[d:f], "debut": d, "fin": f, "score": s}
            for s, d, f in retenus]


def etendre_aux_lignes(texte, debut, fin, marge=200):
    """Borne le passage aux lignes les plus proches (marge de 200 caractères)."""
    d = texte.rfind("\n", max(0, debut - marge), debut)
    debut = d + 1 if d != -1 else debut
    f = texte.find("\n", fin, min(len(texte), fin + marge))
    return debut, (f if f != -1 else fin)


def motif_citation(citation):
    """Motif d'expression régulière d'une citation, espaces tolérés."""
    parties = re.split(r"\s+", (citation or "").strip())
    return r"\s+".join(re.escape(p) for p in parties if p)


def position_dans_source(texte_source, citation):
    """(début, fin) de la citation dans le texte source, espaces près ; None si absente."""
    m = re.search(motif_citation(citation), texte_source or "")
    return (m.start(), m.end()) if m else None


def recouvrement(a, b):
    """Deux intervalles (début, fin) se recouvrent-ils ?"""
    return a[0] < b[1] and b[0] < a[1]


def fusionner_chunks(chunk_a, chunk_b, texte_source, seuil=SEUIL_LONGUEUR):
    """Fusion de deux chunks : (chunk fusionné, None) ou (None, raison du refus).

    Règles strictes : source commune (même inscription_key), recouvrement de
    caractères dans le fichier source, intégralité des deux chunks conservée
    (passage source du début le plus antérieur à la fin la plus tardive),
    refus si le résultat dépasse le seuil.
    """
    if normaliser(chunk_a.get("inscription_key")) != normaliser(chunk_b.get("inscription_key")):
        return None, "sources différentes (%s / %s)" % (chunk_a.get("inscription_key"),
                                                        chunk_b.get("inscription_key"))
    pos_a = position_dans_source(texte_source, chunk_a.get("citation"))
    pos_b = position_dans_source(texte_source, chunk_b.get("citation"))
    if pos_a is None or pos_b is None:
        return None, "position introuvable dans le fichier source"
    if not recouvrement(pos_a, pos_b):
        return None, "aucun recouvrement dans le fichier source"
    debut, fin = min(pos_a[0], pos_b[0]), max(pos_a[1], pos_b[1])
    citation = texte_source[debut:fin]
    if not longueur_valide(citation, seuil):
        return None, "fusion refusée : %d caractères, seuil de %d" % (len(citation), seuil)
    fusionne = dict(chunk_a)
    fusionne.update(
        citation=citation, debut=debut, fin=fin,
        assertion_keys=sorted(set(chunk_a.get("assertion_keys") or [])
                              | set(chunk_b.get("assertion_keys") or [])),
        localisation=chunk_a.get("localisation") or chunk_b.get("localisation"),
        fusion_de=[chunk_a.get("chunk_key"), chunk_b.get("chunk_key")],
        candidat=False)
    return fusionne, None


def dedupliquer_chunks(chunks):
    """Déduplication exacte par (inscription, citation normalisée) ; les clés
    d'assertions et les tags font l'union, la première entrée l'emporte."""
    uniques, ordre = {}, []
    for chunk in chunks:
        cle = (normaliser(chunk.get("inscription_key")), normaliser(chunk.get("citation")))
        if cle in uniques:
            garde = uniques[cle]
            garde["assertion_keys"] = sorted(set(garde.get("assertion_keys") or [])
                                             | set(chunk.get("assertion_keys") or []))
            garde["tags"] = sorted(set(garde.get("tags") or []) | set(chunk.get("tags") or []))
            if not garde.get("chunk_key") and chunk.get("chunk_key"):
                garde["chunk_key"] = chunk["chunk_key"]
                garde["statut"] = chunk.get("statut")
            continue
        uniques[cle] = chunk
        ordre.append(chunk)
    return ordre


def chunk_duplon(items, inscription_key, citation_norm):
    """Item chunk existant pour le couple (inscription, citation exacte).

    La citation d'un chunk existant se relit dans son champ extra (ligne
    « Citation Narragora : … », posée à la création), dans le même balayage
    que la numérotation — la note enfant n'est jamais relue pour dédupliquer.
    """
    for item in items:
        citation = citation_depuis_extra(item)
        if citation is None or normaliser(citation) != citation_norm:
            continue
        relations = relations_vers_liste(item["data"].get("relations", {}).get("dc:relation"))
        inscription = next((cle_depuis_uri(u) for u in relations if cle_depuis_uri(u)), None)
        if inscription == inscription_key:
            return item
    return None


def chunk_depuis_item(item, enfants=None):
    """Enregistrement de cache depuis un item chunk Zotero et sa note enfant."""
    donnees = item["data"]
    relations = relations_vers_liste(donnees.get("relations", {}).get("dc:relation"))
    inscription_key = next((cle_depuis_uri(u) for u in relations if cle_depuis_uri(u)), None)
    return {
        "chunk_key": item["key"],
        "chunk_titre": donnees.get("title"),
        "chunk_uri": None,
        "inscription_key": inscription_key,
        "inscription_titre": None,
        "inscription_type": None,
        "citation": citation_depuis_extra(item),
        "localisation": localisation_depuis_notes(enfants),
        "debut": None,
        "fin": None,
        "assertion_keys": [],
        "tags": tags_de(item),
        "statut": "deja_present",
        "candidat": False,
    }


def candidat_de_passage(assertion_id, inscription_key, passage):
    """Candidat de chunk (statut « localise ») depuis un passage localisé."""
    return {
        "chunk_key": None, "chunk_titre": None, "chunk_uri": None,
        "inscription_key": inscription_key, "inscription_titre": None, "inscription_type": None,
        "citation": passage["citation"].strip(), "localisation": "",
        "debut": passage["debut"], "fin": passage["fin"], "score": passage["score"],
        "assertion_keys": [assertion_id] if assertion_id else [],
        "tags": [], "statut": "localise", "candidat": True,
    }


def cles_citees_par_notes(notes):
    """Clés des chunks cités par les chips d'une liste de notes (HTML)."""
    cles = set()
    for note in notes:
        for payload in RE_DATA_CITATION.findall(note["data"].get("note") or ""):
            cle = cle_depuis_payload(urllib.parse.unquote(payload))
            if cle:
                cles.add(cle)
    return cles


def cle_depuis_payload(payload):
    """Clé Zotero du payload JSON (encodeURIComponent) d'une chip."""
    try:
        donnees = json.loads(payload)
        uris = donnees["citationItems"][0]["uris"]
        return cle_depuis_uri(uris[0]) if uris else None
    except (ValueError, KeyError, IndexError, TypeError):
        return None


def encoder_payload(objet):
    """encodeURIComponent(JSON) : forme exacte de l'éditeur Zotero."""
    return urllib.parse.quote(json.dumps(objet, ensure_ascii=False, separators=(",", ":")),
                              safe="-._~!*'()")


def rendu_chip(titre, annee=None, locator=None):
    """Texte affiché d'un chip : (auteur ou « titre », année[, p. X])."""
    texte = "« %s »" % titre if titre else "citation"
    if annee:
        texte += ", %s" % annee
    if locator:
        texte += ", p. %s" % locator
    return "(%s)" % texte


def chip_html(group_id, cle_chunk, locator=None, rendu=""):
    """Chip de citation native pointant un chunk (clé Zotero)."""
    citation = {"uris": [uri_item(group_id, cle_chunk)]}
    if locator:
        citation.update(locator=str(locator), label="page")
    payload = {"citationItems": [citation], "properties": {}}
    return ('<span class="citation" data-citation="%s"><span class="citation-item">%s</span></span>'
            % (encoder_payload(payload), escape(rendu or "")))


def registre_csl(entrees):
    """Valeur de data-citation-items : liste [{uris, itemData}] encodée."""
    return encoder_payload(entrees)


def repointer_chips(html, ancienne_uri, nouvelle_uri, item_data):
    """Re-pointe les chips visant ancienne_uri vers nouvelle_uri (HTML de note).

    Chaque payload de chip dont l'URI est l'ancienne reçoit la nouvelle ; le
    registre data-citation-items perd l'entrée de l'ancienne et gagne celle de
    la nouvelle (itemData = CSL JSON du chunk conservé) si elle est absente.
    Renvoie (html, nombre de chips re-pointées).
    """
    compteur = 0

    def remplacer(m):
        nonlocal compteur
        payload = json.loads(urllib.parse.unquote(m.group(1)))
        change = False
        for citation in payload.get("citationItems", []):
            uris = citation.get("uris") or []
            if ancienne_uri in uris:
                citation["uris"] = [nouvelle_uri if u == ancienne_uri else u for u in uris]
                change = True
        if not change:
            return m.group(0)
        compteur += 1
        return 'data-citation="%s"' % encoder_payload(payload)

    html = RE_DATA_CITATION.sub(remplacer, html or "")
    m = re.search(r'data-citation-items="([^"]*)"', html)
    if m:
        entrees = json.loads(urllib.parse.unquote(m.group(1)))
        entrees = [e for e in entrees if ancienne_uri not in (e.get("uris") or [])]
        if item_data is not None and not any(nouvelle_uri in (e.get("uris") or [])
                                             for e in entrees):
            entrees.append({"uris": [nouvelle_uri], "itemData": item_data})
        html = (html[:m.start()] + 'data-citation-items="%s"' % registre_csl(entrees)
                + html[m.end():])
    return html, compteur


# --------------------------------------------------------------------------- #
# Lectures composites
# --------------------------------------------------------------------------- #
def details_inscription(group_id, cle, cle_api):
    """Titre, type Narragora et URI d'une inscription ; None si introuvable."""
    item = lire_item(group_id, cle, cle_api)
    if item is None:
        return None
    m = re.search(r"Type Narragora\s*:\s*.*?\(thsna:([A-Za-z0-9_]+)\)",
                  item["data"].get("extra", "") or "")
    return {"inscription_titre": item["data"].get("title"),
            "inscription_type": m.group(1) if m else None,
            "inscription_uri": uri_item(group_id, cle),
            "inscription_date": item["data"].get("date") or None}


def notes_dune_collection(group_id, cle_collection, cle_api):
    """Notes d'une collection : les siennes et les notes enfants de ses items."""
    notes, vues = [], set()
    items = balayer_collection(group_id, cle_collection, cle_api)
    for item in items:
        if item["data"].get("itemType") == "note" and item["key"] not in vues:
            vues.add(item["key"])
            notes.append(item)
    for item in items:
        if item["data"].get("itemType") == "note":
            continue
        for enfant in lire_enfants(group_id, item["key"], cle_api):
            if enfant["data"].get("itemType") == "note" and enfant["key"] not in vues:
                vues.add(enfant["key"])
                notes.append(enfant)
    return notes


def lire_corpus(group_id, cle_corpus, cle_api):
    """Items du corpus final : {clé: {titre, md}} — le .md joint est téléchargé."""
    corpus = {}
    for item in balayer_collection(group_id, cle_corpus, cle_api):
        donnees = item["data"]
        if donnees.get("itemType") in ("note", "attachment"):
            continue
        cle = item["key"]
        corpus[cle] = {"titre": donnees.get("title"), "md": None}
        for enfant in lire_enfants(group_id, cle, cle_api):
            e = enfant["data"]
            if e.get("itemType") != "attachment":
                continue
            if not (e.get("filename") or e.get("title") or "").lower().endswith(".md"):
                continue
            corpus[cle]["md"] = telecharger_piece(group_id, enfant["key"], cle_api)
            break
    return corpus


# --------------------------------------------------------------------------- #
# Écritures Zotero
# --------------------------------------------------------------------------- #
def creer_chunk(group_id, cle_collection, cle_api, numero, inscription, citation):
    """POST du document « Chunk N » ; renvoie la clé créée."""
    gabarit = {
        "itemType": "document",
        "title": "Chunk %d" % numero,
        "creators": copy.deepcopy(inscription["data"].get("creators", [])),
        "extra": TYPE_NARRAGORA_DOCUMENT + "\n" + PREF_CITATION + citation,
        "collections": [cle_collection],
        "relations": {"dc:relation": uri_item(group_id, inscription["key"])},
        "tags": [],
    }
    for champ in ("date", "publisher"):
        valeur = inscription["data"].get(champ)
        if valeur:
            gabarit[champ] = valeur
    _, reponse = json_api("POST", "/groups/%s/items" % group_id, cle_api, [gabarit])
    if reponse.get("failed") or not reponse.get("successful"):
        raise ErreurZotero("POST chunk refusé : %s" % json.dumps(reponse, ensure_ascii=False)[:300])
    return reponse["successful"]["0"]["key"]


def lier_inscription(group_id, cle_api, inscription, uri_chunk):
    """Relation symétrique côté inscription : GET, ajout, PUT versionné."""
    cle = inscription["key"]
    actuel = lire_item(group_id, cle, cle_api)
    if actuel is None:
        return False, "inscription %s disparue pendant le traitement" % cle
    relations = copy.deepcopy(actuel["data"].get("relations", {}))
    existantes = relations_vers_liste(relations.get("dc:relation"))
    if uri_chunk not in existantes:
        existantes.append(uri_chunk)
    relations["dc:relation"] = existantes[0] if len(existantes) == 1 else existantes
    donnees = copy.deepcopy(actuel["data"])
    donnees["relations"] = relations
    try:
        ecrire_item(group_id, cle_api, actuel, donnees)
    except ErreurZotero as err:
        return False, str(err)
    return True, None


def html_note(citation, localisation):
    """HTML de la note enfant : blockquote + localisation."""
    return ("<blockquote><p>%s</p></blockquote><p>Localisation : %s</p>"
            % (escape(citation), escape(localisation)))


def creer_note(group_id, cle_api, cle_chunk, citation, localisation):
    """POST de la note enfant du chunk ; renvoie la clé de la note."""
    gabarit = {"itemType": "note", "note": html_note(citation, localisation),
               "parentItem": cle_chunk, "tags": [], "collections": []}
    _, reponse = json_api("POST", "/groups/%s/items" % group_id, cle_api, [gabarit])
    if reponse.get("failed") or not reponse.get("successful"):
        raise ErreurZotero("POST note refusé : %s" % json.dumps(reponse, ensure_ascii=False)[:300])
    return reponse["successful"]["0"]["key"]


def mettre_a_jour_chunk(group_id, cle_api, item, citation, localisation):
    """PUT du chunk (extra) et de sa note enfant (blockquote + localisation)."""
    donnees = copy.deepcopy(item["data"])
    lignes = [l for l in donnees.get("extra", "").split("\n") if not l.startswith(PREF_CITATION)]
    lignes.append(PREF_CITATION + citation)
    donnees["extra"] = "\n".join(lignes)
    ecrire_item(group_id, cle_api, item, donnees)
    maj = None
    for enfant in lire_enfants(group_id, item["key"], cle_api):
        if enfant["data"].get("itemType") != "note":
            continue
        donnees_note = copy.deepcopy(enfant["data"])
        donnees_note["note"] = html_note(citation, localisation)
        ecrire_item(group_id, cle_api, enfant, donnees_note)
        maj = enfant["key"]
    return maj


def poser_tag(group_id, cle_api, item, tag, present):
    """Pose (present=True) ou retire le tag natif ; renvoie (item relu, changé)."""
    if present == (tag in tags_de(item)):
        return item, False
    reponse = ecrire_item(group_id, cle_api, item, donnees_avec_tag(item["data"], tag, present))
    return (lire_item(group_id, item["key"], cle_api) or item), True


def verifier(group_id, cle_api, cle_collection, cle_chunk, uri_inscription,
             numero, citation, localisation):
    """Contrôles post-création ; renvoie la liste des écarts.

    Relecture GET du chunk (titre « Chunk N », itemType document, collection,
    dc:relation, ligne Citation Narragora du champ extra) et de sa note enfant
    (blockquote + localisation).
    """
    ecarts = []
    chunk = lire_item(group_id, cle_chunk, cle_api)
    if chunk is None:
        return ["chunk %s introuvable après création" % cle_chunk]
    donnees = chunk["data"]
    attendus = {
        "titre": (donnees.get("title"), "Chunk %d" % numero),
        "type": (donnees.get("itemType"), "document"),
        "collection": (cle_collection in donnees.get("collections", []), True),
    }
    for nom, (obtenu, attendu) in attendus.items():
        if obtenu != attendu:
            ecarts.append("%s du chunk inattendu : %r" % (nom, obtenu))
    if uri_inscription not in relations_vers_liste(donnees.get("relations", {}).get("dc:relation")):
        ecarts.append("dc:relation du chunk ne vise pas l'inscription")
    if PREF_CITATION + citation not in (donnees.get("extra") or ""):
        ecarts.append("ligne Citation Narragora absente du champ extra")
    if not any(e["data"].get("itemType") == "note"
               and html_note(citation, localisation) in (e["data"].get("note") or "")
               for e in lire_enfants(group_id, cle_chunk, cle_api)):
        ecarts.append("note enfant (blockquote + localisation) introuvable")
    return ecarts


# --------------------------------------------------------------------------- #
# Sous-commandes
# --------------------------------------------------------------------------- #
def enregistrement_complet(chunk, group_id, cle_api):
    """Complète un enregistrement de cache avec les détails de son inscription."""
    if not chunk.get("inscription_key"):
        return chunk
    details = details_inscription(group_id, chunk["inscription_key"], cle_api)
    if details:
        chunk.update(details)
    chunk["chunk_uri"] = uri_item(group_id, chunk["chunk_key"]) if chunk.get("chunk_key") else None
    return chunk


def charger_assertions(chemin):
    """Cache assertion.json : liste plate (l'objet {assertions: [...]} est accepté)."""
    contenu = lire_json(chemin, defaut=[])
    if isinstance(contenu, dict) and "assertions" in contenu:
        contenu = contenu["assertions"]
    return contenu if isinstance(contenu, list) else []


def localiser(args, group_id, cle_api):
    """Localisation : passages du corpus final appuyant chaque assertion."""
    assertions = charger_assertions(args.assertion_json)
    chunks = lire_json(args.chunk_json, defaut=[])
    if not assertions:
        raise SystemExit("ERREUR : aucune assertion dans %s." % args.assertion_json)
    corpus = lire_corpus(group_id, args.corpus, cle_api)
    bilan = {"assertions": 0, "candidats": 0, "sans_passage": 0}
    connus = {(normaliser(c.get("inscription_key")), normaliser(c.get("citation")))
              for c in chunks}
    for assertion in assertions:
        bilan["assertions"] += 1
        termes = termes_significatifs(assertion.get("texte"))
        candidats = []
        for cle, inscription in sorted(corpus.items()):
            if not inscription["md"]:
                continue
            for passage in trouver_passages(inscription["md"], termes):
                cle_candidat = (normaliser(cle), normaliser(passage["citation"]))
                if cle_candidat in connus:
                    continue
                candidat = candidat_de_passage(assertion.get("assertion_id") or assertion.get("assertion_key"),
                                               cle, passage)
                candidat["inscription_titre"] = inscription["titre"]
                candidats.append(candidat)
        candidats.sort(key=lambda c: (-c["score"], c["inscription_key"]))
        candidats = candidats[:MAX_PASSAGES]
        bilan["candidats"] += len(candidats)
        bilan["sans_passage"] += 0 if candidats else 1
        if not args.dry_run:
            chunks.extend(candidats)
            assertion["localisation"] = {"effectuee": True, "candidats": len(candidats)}
    if not args.dry_run:
        ecrire_json(args.chunk_json, dedupliquer_chunks(chunks))
        ecrire_json(args.assertion_json, assertions)
    return bilan, chunks


def extraire(args, group_id, cle_api):
    """Extraction : chunk.json reconstruit depuis Zotero et les candidats locaux."""
    items = balayer_collection(group_id, args.collection, cle_api)
    chunks_zotero = []
    for item in items:
        if item["data"].get("itemType") == "note":
            continue
        chunks_zotero.append(enregistrement_complet(
            chunk_depuis_item(item, lire_enfants(group_id, item["key"], cle_api)), group_id, cle_api))
    existants = lire_json(args.chunk_json, defaut=[])
    conserves = [c for c in existants if not c.get("chunk_key")]
    resultat = dedupliquer_chunks(chunks_zotero + conserves)
    if not args.dry_run:
        ecrire_json(args.chunk_json, resultat)
    bilan = {"deja_present": sum(1 for c in resultat if c.get("chunk_key")),
            "localise": sum(1 for c in resultat if c.get("statut") == "localise"),
            "pret": sum(1 for c in resultat if c.get("statut") == "pret"),
            "total": len(resultat)}
    return bilan, resultat


def enregistrer(args, group_id, cle_api):
    """Registration : création dans Zotero des chunks « pret » et « localise » validés.

    Pré-validation du lot entier (champs requis, seuil de longueur) AVANT tout
    appel d'écriture : un seul chunk fautif rejette le lot (aucune création
    partielle). La déduplication (inscription_key, citation normalisée)
    contre la collection Zotero rend la passe idempotente (les chunks créés
    dans la même passe comptent pour la déduplication). Chaque chunk créé
    est relu (vérification post-création) : tout écart est compté en erreurs.
    """
    chunks = lire_json(args.chunk_json, defaut=[])
    bilan = {"crees": 0, "deja_present": 0, "erreurs": 0}

    # -- 1. Pré-validation du lot : un chunk fautif rejette le lot entier,
    #       aucune création partielle (ni balayage Zotero).
    lot = [c for c in chunks
           if not c.get("chunk_key") and c.get("statut") in ("pret", "localise")
           and not c.get("candidat")]
    fautifs = []
    for chunk in lot:
        manques = [c for c in ("inscription_key", "citation", "localisation")
                   if not normaliser(chunk.get(c, ""))]
        message = ""
        if manques:
            message = "champ(s) manquant(s) : %s" % ", ".join(manques)
        elif not longueur_valide(chunk["citation"]):
            message = "chunk de %d caractères, seuil de %d" % (len(chunk["citation"]), SEUIL_LONGUEUR)
        if message:
            fautifs.append((chunk, message))
    if fautifs:
        if not args.dry_run:
            for chunk, message in fautifs:
                chunk.update(statut="erreur", message=message)
            ecrire_json(args.chunk_json, chunks)
        bilan["erreurs"] = len(fautifs)
        bilan["messages"] = [m for _, m in fautifs]
        bilan["erreur"] = "lot rejeté : %d chunk(s) fautif(s), rien n'a été créé" % len(fautifs)
        return bilan, chunks

    items = balayer_collection(group_id, args.collection, cle_api)
    for chunk in chunks:
        if chunk.get("chunk_key"):
            bilan["deja_present"] += 1
            continue
        if chunk.get("statut") not in ("pret", "localise") or chunk.get("candidat"):
            continue
        if args.dry_run:
            bilan["a_creer"] = bilan.get("a_creer", 0) + 1
            continue
        inscription = lire_item(group_id, chunk["inscription_key"], cle_api)
        if inscription is None or args.corpus not in inscription["data"].get("collections", []):
            chunk.update(statut="erreur", message="inscription %s introuvable ou hors corpus final"
                         % chunk["inscription_key"])
            bilan["erreurs"] += 1
            continue
        # -- 2. Déduplication exacte (inscription, citation normalisée) contre
        #       la collection Zotero : re-run idempotent, aucun nouveau chunk.
        uri_inscription = uri_item(group_id, chunk["inscription_key"])
        existant = chunk_duplon(items, chunk["inscription_key"], normaliser(chunk["citation"]))
        if existant is not None:
            chunk.update(chunk_key=existant["key"], chunk_titre=existant["data"].get("title"),
                         statut="deja_present")
            bilan["deja_present"] += 1
            continue
        numero = numero_suivant(items)
        cle_chunk = creer_chunk(group_id, args.collection, cle_api, numero, inscription,
                                chunk["citation"])
        chunk.update(chunk_key=cle_chunk, chunk_titre="Chunk %d" % numero)
        ok, message = lier_inscription(group_id, cle_api, inscription, uri_item(group_id, cle_chunk))
        if not ok:
            chunk["avertissement"] = "relation symétrique non posée : %s" % message
        creer_note(group_id, cle_api, cle_chunk, chunk["citation"], chunk["localisation"])
        # -- 3. Vérification après création : tout écart est une erreur.
        ecarts = verifier(group_id, cle_api, args.collection, cle_chunk,
                          uri_inscription, numero, chunk["citation"], chunk["localisation"])
        if ecarts:
            chunk.update(statut="erreur",
                         message="chunk %s créé mais écart(s) : %s" % (cle_chunk, " ; ".join(ecarts)))
            bilan["erreurs"] += 1
            continue
        chunk["statut"] = "cree"
        enregistrement_complet(chunk, group_id, cle_api)
        bilan["crees"] += 1
        # Les chunks créés dans la même passe comptent pour la déduplication.
        items.append({"key": cle_chunk, "data": {"title": "Chunk %d" % numero,
                                                 "extra": TYPE_NARRAGORA_DOCUMENT + "\n"
                                                           + PREF_CITATION + chunk["citation"],
                                                 "relations": {"dc:relation": uri_inscription}}})
    if not args.dry_run:
        ecrire_json(args.chunk_json, chunks)
    return bilan, chunks


def fusion(args, group_id, cle_api):
    """Fusion de deux chunks du cache (identifiés par clé Zotero)."""
    chunks = lire_json(args.chunk_json, defaut=[])
    par_cle = {c.get("chunk_key"): c for c in chunks if c.get("chunk_key")}
    chunk_a, chunk_b = par_cle.get(args.a), par_cle.get(args.b)
    if not chunk_a or not chunk_b:
        raise SystemExit("ERREUR : chunks %s / %s introuvables dans %s." % (args.a, args.b, args.chunk_json))
    inscription = lire_item(group_id, chunk_a["inscription_key"], cle_api)
    if inscription is None:
        raise SystemExit("ERREUR : inscription %s introuvable." % chunk_a["inscription_key"])
    texte_source = None
    for enfant in lire_enfants(group_id, inscription["key"], cle_api):
        if (enfant["data"].get("filename") or enfant["data"].get("title") or "").lower().endswith(".md"):
            texte_source = telecharger_piece(group_id, enfant["key"], cle_api)
            break
    if texte_source is None:
        raise SystemExit("ERREUR : .md de l'inscription %s introuvable." % inscription["key"])
    fusionne, raison = fusionner_chunks(chunk_a, chunk_b, texte_source)
    if fusionne is None:
        return {"fusion": "refusee", "raison": raison}, chunks
    if args.dry_run:
        return {"fusion": "acceptee", "caracteres": len(fusionne["citation"])}, chunks
    # -- application dans Zotero : chunk conservé mis à jour, chips re-pointées,
    #    chunk absorbé tagué « inutilisé ».
    item_a = lire_item(group_id, chunk_a["chunk_key"], cle_api)
    item_b = lire_item(group_id, chunk_b["chunk_key"], cle_api)
    mettre_a_jour_chunk(group_id, cle_api, item_a, fusionne["citation"], fusionne["localisation"])
    csl = lire_csljson(group_id, [chunk_a["chunk_key"]], cle_api).get(chunk_a["chunk_key"])
    ancienne, nouvelle = uri_item(group_id, chunk_b["chunk_key"]), uri_item(group_id, chunk_a["chunk_key"])
    repointees = 0
    for note in balayer_collection(group_id, args.assertions, cle_api):
        if note["data"].get("itemType") != "note":
            continue
        html, n = repointer_chips(note["data"].get("note") or "", ancienne, nouvelle, csl)
        if n:
            donnees = copy.deepcopy(note["data"])
            donnees["note"] = html
            ecrire_item(group_id, cle_api, note, donnees)
            repointees += n
    poser_tag(group_id, cle_api, item_b, TAG_INUTILISE, True)
    for c in chunks:
        if c is chunk_b:
            c.update(statut="fusionne", fusionne_dans=chunk_a["chunk_key"], tags=[TAG_INUTILISE])
        if c is chunk_a:
            c.update(fusionne)
    ecrire_json(args.chunk_json, chunks)
    return {"fusion": "acceptee", "caracteres": len(fusionne["citation"]),
            "chips_repointees": repointees}, chunks


def evaluer(args, group_id, cle_api):
    """Evaluation : tag « inutilisé » sur les chunks qu'aucune assertion n'utilise plus."""
    if not args.assertions:
        raise SystemExit("ERREUR : --assertions (collection « assertions ») requis.")
    notes = [i for i in balayer_collection(group_id, args.assertions, cle_api)
             if i["data"].get("itemType") == "note"]
    utilisees = cles_citees_par_notes(notes)
    bilan = {"inutilises": [], "retires": [], "inchanges": 0}
    chunks = lire_json(args.chunk_json, defaut=[])
    par_cle = {c.get("chunk_key"): c for c in chunks}
    for item in balayer_collection(group_id, args.collection, cle_api):
        if item["data"].get("itemType") == "note":
            continue
        utilise = item["key"] in utilisees
        a_changer = utilise == (TAG_INUTILISE in tags_de(item))
        if a_changer:
            bilan["retires" if utilise else "inutilises"].append(item["key"])
        else:
            bilan["inchanges"] += 1
        cache = par_cle.get(item["key"])
        if cache:
            tags = list(cache.get("tags") or [])
            if a_changer:
                tags = ([t for t in tags if t != TAG_INUTILISE] if utilise
                        else sorted(set(tags) | {TAG_INUTILISE}))
            if not args.dry_run:
                _, change = poser_tag(group_id, cle_api, item, TAG_INUTILISE, not utilise)
                if change:
                    relit = lire_item(group_id, item["key"], cle_api)
                    tags = tags_de(relit) if relit else tags
            cache["tags"] = sorted(set(tags))
        elif not args.dry_run:
            poser_tag(group_id, cle_api, item, TAG_INUTILISE, not utilise)
    if not args.dry_run:
        ecrire_json(args.chunk_json, chunks)
    return bilan


def main(argv=None):
    """Point d'entrée : sous-commandes localisation, extraction, registration, fusion, evaluation."""
    parseur = argparse.ArgumentParser(prog="chunk.py", description=__doc__.split("\n")[0])
    communs = argparse.ArgumentParser(add_help=False)
    communs.add_argument("--group", default=None, help="identifiant du groupe Zotero (défaut : $ZOTERO_GROUP_ID)")
    communs.add_argument("--api-key", default=None, help="clé API Zotero (défaut : $ZOTERO_API_KEY)")
    communs.add_argument("--collection", default=None, help="clé de la collection « chunks » de la vague")
    communs.add_argument("--corpus", default=None, help="clé de la collection du corpus final")
    communs.add_argument("--assertions", default=None, help="clé de la collection « assertions » de la vague")
    communs.add_argument("--chunk-json", default="chunk.json", help="cache des chunks (défaut : ./chunk.json)")
    communs.add_argument("--assertion-json", default="assertion.json", help="cache des assertions (défaut : ./assertion.json)")
    communs.add_argument("--dry-run", action="store_true", help="ne rien écrire (ni Zotero ni cache)")
    communs.add_argument("--json", action="store_true", help="sortie JSON pour l'agent")
    sous = parseur.add_subparsers(dest="commande", required=True)
    for nom, aide in (("localisation", "trouver les passages du corpus final appuyant chaque assertion"),
                      ("extraction", "constituer chunk.json depuis Zotero et les candidats"),
                      ("registration", "enregistrer les chunks dans la collection « chunks »"),
                      ("fusion", "fusionner deux chunks (--a et --b : clés Zotero)"),
                      ("evaluation", "poser le tag « inutilisé » sur les chunks sans assertion")):
        p = sous.add_parser(nom, help=aide, parents=[communs])
        if nom == "fusion":
            p.add_argument("--a", required=True, help="clé Zotero du chunk conservé")
            p.add_argument("--b", required=True, help="clé Zotero du chunk absorbé")
    args = parseur.parse_args(argv)

    group_id, cle_api = lire_group_id(args.group), lire_cle_api(args.api_key)
    if not group_id or not cle_api:
        print("Groupe (--group ou $ZOTERO_GROUP_ID) et clé API (--api-key ou $ZOTERO_API_KEY) requis.",
              file=sys.stderr)
        return 2
    requis = {"localisation": ["corpus"], "extraction": ["collection"], "registration": ["collection", "corpus"],
              "fusion": ["collection", "assertions"], "evaluation": ["collection", "assertions"]}
    manquants = [f"--{nom}" for nom in requis[args.commande] if not getattr(args, nom)]
    if manquants:
        print("Argument(s) requis pour %s : %s." % (args.commande, ", ".join(manquants)), file=sys.stderr)
        return 2
    try:
        if args.commande == "localisation":
            bilan, _ = localiser(args, group_id, cle_api)
        elif args.commande == "extraction":
            bilan, _ = extraire(args, group_id, cle_api)
        elif args.commande == "registration":
            bilan, chunks = enregistrer(args, group_id, cle_api)
            deja = list(bilan.get("messages") or [])
            for c in chunks:
                if c.get("message") and c["message"] not in deja:
                    bilan.setdefault("messages", []).append(c["message"])
        elif args.commande == "fusion":
            bilan, _ = fusion(args, group_id, cle_api)
        else:
            bilan = evaluer(args, group_id, cle_api)
    except ErreurZotero as err:
        print("Erreur API : %s" % err, file=sys.stderr)
        return 1
    code = 0 if bilan.get("erreurs", 0) == 0 and bilan.get("fusion") != "refusee" else 1
    if args.json:
        print(json.dumps(bilan, ensure_ascii=False, indent=2))
    else:
        for cle, valeur in bilan.items():
            print("%s : %s" % (cle, ", ".join(map(str, valeur)) if isinstance(valeur, list) else valeur))
    return code


if __name__ == "__main__":
    sys.exit(main())
