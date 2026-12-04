#!/usr/bin/env python3
"""chunk.py : chunks de citation d'une vague (Narragora) — localisation,
extraction, registration, fusion, evaluation.

Un chunk est un passage du corpus final qui appuie une assertion : un item
Zotero « document » (« Chunk N ») de la collection « Chunks » de la vague,
lié par dc:relation à son inscription du corpus final, portant la citation
exacte dans son champ extra (« Citation Narragora : … ») et une note enfant
(blockquote + « Localisation : … »). Une assertion peut être portée par
plusieurs chunks, un chunk peut appuyer plusieurs assertions
(plusieurs-à-plusieurs) : le lien vit dans Zotero — les chips de citation de
la note d'assertion citent les chunks par leur clé.

Le JSON d'assertions localisées (« assertions_vague1.json ») est la semence :
chaque entrée porte inscription_key (le slug = nom de fichier de l'unique
pièce .md de l'inscription, sans extension), citation (le verbatim),
localisation (page ou titre de section) et assertion (la phrase). Un chunk
naît d'une citation exacte distincte, jamais d'une assertion : deux assertions
qui citent le même passage partagent un chunk (clé d'idempotence
(inscription_key, citation normalisée aux espaces)). Le slug est traduit en
clé d'item par table_slugs() au moment de l'écriture ; le JSON n'est jamais
converti aux clés Zotero (le slug survit à une réimportation, la clé non).

Zotero fait foi en cas d'écart : chunk.json (cache reconstruit par
`extraction`) n'est qu'un cache. Les états sont des tags Zotero natifs sur
l'item (« inutilisé », « non-sourcée », « inutilisée »), jamais des notes JSON.
Aucune fonction de suppression dans ce script : uniquement des tags — la
suppression d'un item Zotero appartient à l'humain.

ORDRE DE FABRICATION (ordre humain) :
  assertion extraction (JSON localisé) → chunk localisation → chunk extraction
  → chunk registration → assertion registration → individu extraction →
  individu registration → individu kumu export

PIPELINE OBLIGATOIRE (ordre machine, à chaque vague) :
  chunk evaluation → assertion evaluation → individu evaluation → individu
  kumu evaluation
Le tag « non-sourcée » n'est posé qu'après un passage réel de chunk
localisation (évitée ainsi la suppression prématurée d'individus entre
l'enregistrement de l'assertion et son sourcement).

SOUS-COMMANDES
  localisation   quand `--assertions-json` donne le JSON localisé (citation et
                 localisation fournies), les prendre telles quelles et vérifier
                 que la citation est bien un passage exact du .md de son
                 inscription (blancs normalisés ; une citation discontinue est
                 découpée sur le marqueur « [...] » / « […] » et chaque
                 segment doit s'y retrouver) : statut « localise » avec debut et
                 fin en caractères, ou statut « erreur » nommée (citation
                 introuvable, slug fautif). Le champ `localisation` n'est jamais
                 écrasé : les candidats éventuels vivent dans
                 `localisation_candidats`. Sans `--assertions-json`, l'ancien
                 chemin (assertion.json : `texte` sans citation, fenêtre
                 glissante scorée) reste disponible.
  extraction     constituer chunk.json : la collection « Chunks » de Zotero
                 relue (cache reconstruit) y fusionne les citations localisées
                 du lot, un enregistrement par citation exacte distincte,
                 mutualisé par (inscription_key, citation normalisée aux
                 espaces) et portant `assertion_keys` (identifiants
                 « assertion-NNNN » du fichier, dans l'ordre du fichier).
                 Statut « pret » ; seuil de 1500 caractères.
  registration   enregistrer dans Zotero les chunks « pret » : pré-validation
                 du lot entier avant toute écriture (un seul chunk fautif
                 rejette le lot, aucune création partielle ; un slug absent du
                 corpus rejette le lot en le nommant), item « Chunk N »
                 (numérotation à la suite), déduplication exacte par
                 (inscription, citation) contre la collection — passe
                 idempotente —, relation `dc:relation` vers l'inscription dans
                 le POST du chunk, relation symétrique côté inscription
                 complétée EN UN SEUL PUT GROUPÉ PAR INSCRIPTION au plus (Zotero
                 pose déjà la réciproque au POST ; le PUT n'ajoute que ce qui
                 manque), note enfant, vérification après création ; la clé revient dans
                 chunk.json. `--limite N` borne le lot (témoins) en répartissant
                 les chunks sur les inscriptions.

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
  python3 chunk.py localisation --assertions-json assertions_vague1.json \
      --chunk-json chunk.json --corpus <clé-corpus-final> [--dry-run] [--json]
  python3 chunk.py extraction --collection <clé-chunks> --corpus <clé-corpus> \
      --chunk-json chunk.json [--dry-run] [--json]
  python3 chunk.py registration --collection <clé-chunks> --corpus <clé-corpus> \
      --chunk-json chunk.json [--limite N] [--dry-run] [--json]
Groupe : --group ou $ZOTERO_GROUP_ID ; clé API : --api-key ou $ZOTERO_API_KEY.
Le JSON passé à --assertions-json est une source en lecture seule : le script
n'y écrit jamais (le cache de travail est chunk.json).
Codes de sortie : 0 réussite, 1 échec de contrôle (lot rejeté, slug orphelin,
citation introuvable), 2 erreur d'usage.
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
RE_ELISION = re.compile(r"\[\s*(?:\.\.\.|…)\s*\]")
RE_TYPE_NARRAGORA = re.compile(r"Type Narragora\s*:\s*.*?\(thsna:([A-Za-z0-9_]+)\)")
SEUIL_LONGUEUR = 1500
TAG_INUTILISE = "inutilisé"
DEFAUT_TIMEOUT = 60
TENTATIVES_MAX = 4
FENETRE_PASSAGE = 1200
PAS_FENETRE = 300
MAX_PASSAGES = 5
TAILLE_LOT = 50
CHAMPS_CACHE = ("chunk_key", "chunk_titre", "chunk_uri", "inscription_key",
                "inscription_key_zotero", "inscription_titre", "inscription_type",
                "citation", "localisation", "debut", "fin", "assertion_keys",
                "tags", "statut", "candidat")
MOTS_VIDES = frozenset(
    "les des une est sur dans par pour que qui avec cette ces aux sont été était "
    "comme mais dont cet selon entre ainsi leurs leur elle elles nous vous ils "
    "plus moins alors toujours jamais aussi encore depuis pendant avant après "
    "chez contre vers sans sous dès lors près environ notamment afin ici là donc "
    "ni car si peut être avoir fait font faites même très été cela c'est".split())


class ErreurZotero(Exception):
    """Erreur d'appel API, message sans jamais la clé."""


class ErreurControle(Exception):
    """Échec d'un contrôle de la chaîne (lot rejeté, slug orphelin, citation
    introuvable au niveau du lot) : code de sortie 1, message nommant la faute,
    et aucune écriture partielle."""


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


def segments_citation(citation):
    """Segments exacts d'une citation, marqueur discontinu retiré.

    Une citation discontinue s'écrit avec « [...] » (ou « […] ») : c'est la
    règle du schéma d'assertions localisées, pas un défaut. Chaque segment
    non vide doit être une sous-chaîne contigue du .md de son inscription,
    blancs normalisés — c'est exactement le contrôle d'audit-assertions.py.
    """
    return [s for s in (normaliser(x) for x in RE_ELISION.split(citation or "")) if s]


def texte_indexe(texte):
    """(texte normalisé aux espaces, carte position normalisée → position d'origine).

    Les blancs sont ramenés à une espace unique, mappée sur le premier
    caractère blanc de la suite : les positions rendues restent celles du
    fichier .md d'origine, en caractères.
    """
    sortie, index = [], []
    i, n = 0, len(texte or "")
    while i < n:
        if texte[i].isspace():
            j = i
            while j < n and texte[j].isspace():
                j += 1
            if sortie:
                sortie.append(" ")
                index.append(i)
            i = j
        else:
            sortie.append(texte[i])
            index.append(i)
            i += 1
    return "".join(sortie), index


def position_citation(texte_source, citation):
    """(debut, fin) en caractères du .md, ou None si un segment est introuvable.

    La citation est prise telle quelle (jamais réécrite) : seuls les blancs
    sont normalisés. Une citation discontinue ([...]) couvre du début de son
    premier segment à la fin de son dernier : debut et fin bornent ainsi le
    passage cité dans le fichier.
    """
    segments = segments_citation(citation)
    if not segments or not (texte_source or "").strip():
        return None
    normalise, index = texte_indexe(texte_source)
    debuts, fins = [], []
    curseur = 0
    for segment in segments:
        position = normalise.find(segment, curseur)
        if position < 0:
            position = normalise.find(segment)
            if position < 0:
                return None
        debuts.append(index[position])
        fins.append(index[position + len(segment) - 1] + 1)
        curseur = position + len(segment)
    return min(debuts), max(fins)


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


def chunk_depuis_item(item, enfants=None, slug_par_cle=None):
    """Enregistrement de cache depuis un item chunk Zotero et sa note enfant.

    L'inscription est lue par sa clé dans dc:relation, puis traduite en slug
    par la table du corpus (slug_par_cle) ; à défaut, la clé tient lieu de slug.
    """
    donnees = item["data"]
    relations = relations_vers_liste(donnees.get("relations", {}).get("dc:relation"))
    cle_inscription = next((cle_depuis_uri(u) for u in relations if cle_depuis_uri(u)), None)
    slug = (slug_par_cle or {}).get(cle_inscription) or cle_inscription
    return {
        "chunk_key": item["key"],
        "chunk_titre": donnees.get("title"),
        "chunk_uri": None,
        "inscription_key": slug,
        "inscription_key_zotero": cle_inscription,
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
        "inscription_key": inscription_key, "inscription_key_zotero": None,
        "inscription_titre": None, "inscription_type": None,
        "citation": passage["citation"].strip(), "localisation": "",
        "debut": passage["debut"], "fin": passage["fin"], "score": passage["score"],
        "assertion_keys": [assertion_id] if assertion_id else [],
        "tags": [], "statut": "localise", "candidat": True,
    }


def normaliser_enregistrement(chunk):
    """Enregistrement de cache au schéma du chunk : champs dans l'ordre, extras
    (message, avertissement, score, fusion_de…) conservés à la suite."""
    sortie = {champ: chunk.get(champ) for champ in CHAMPS_CACHE}
    sortie["assertion_keys"] = sorted(set(chunk.get("assertion_keys") or []))
    sortie["tags"] = sorted(set(chunk.get("tags") or []))
    for cle, valeur in chunk.items():
        if cle not in sortie:
            sortie[cle] = valeur
    return sortie


def bilan_vide():
    """Journal de comptes commun aux trois passes."""
    return {"localises": 0, "prets": 0, "crees": 0, "deja_present": 0,
            "erreurs": 0, "relations_posees": 0, "relations_ajoutees": 0}


def echantillon_reparti(lot, limite):
    """Au plus `limite` chunks du lot, répartis par inscription (tour à tour).

    Répartir permet d'éprouver la relation groupée (une par inscription) et
    non 5 chunks d'une même inscription ; l'ordre des chunks est conservé.
    """
    par_slug, ordre = {}, []
    for chunk in lot:
        slug = chunk.get("inscription_key")
        if slug not in par_slug:
            par_slug[slug] = []
            ordre.append(slug)
        par_slug[slug].append(chunk)
    choisis, rang = [], 0
    while len(choisis) < limite:
        ajoute = False
        for slug in ordre:
            if rang < len(par_slug[slug]):
                choisis.append(par_slug[slug][rang])
                ajoute = True
                if len(choisis) == limite:
                    break
        if not ajoute:
            break
        rang += 1
    return choisis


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
    return {"inscription_titre": item["data"].get("title"),
            "inscription_type": type_depuis_item(item),
            "inscription_uri": uri_item(group_id, cle),
            "inscription_date": item["data"].get("date") or None}


def type_depuis_item(item):
    """Code thsna du « Type Narragora » de l'item ; None s'il n'y est pas."""
    m = RE_TYPE_NARRAGORA.search(item["data"].get("extra") or "")
    return m.group(1) if m else None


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


def table_inscriptions(group_id, cle_corpus, cle_api):
    """{slug: {cle, piece, nom, item}} des inscriptions du corpus final.

    Balayage des items parents de la collection du corpus : le slug est le nom
    de fichier de l'unique pièce jointe .md, sans extension. Contrôles nommés :
    une seule pièce .md par inscription (0 ou 2 = échec), slugs distincts.
    """
    table = {}
    for item in balayer_collection(group_id, cle_corpus, cle_api):
        if item["data"].get("itemType") in ("note", "attachment"):
            continue
        pieces = []
        for enfant in lire_enfants(group_id, item["key"], cle_api):
            donnees = enfant["data"]
            if donnees.get("itemType") != "attachment":
                continue
            nom = donnees.get("filename") or donnees.get("title") or ""
            if nom.lower().endswith(".md"):
                pieces.append((enfant["key"], nom))
        if len(pieces) != 1:
            raise ErreurControle(
                "inscription %s (%r) : %d pièce(s) .md, une seule attendue"
                % (item["key"], item["data"].get("title"), len(pieces)))
        cle_piece, nom = pieces[0]
        slug = os.path.splitext(os.path.basename(nom))[0].strip()
        if not slug:
            raise ErreurControle("inscription %s : slug vide (pièce %r)"
                                 % (item["key"], nom))
        if slug in table:
            raise ErreurControle("slug %r porté par deux inscriptions (%s et %s)"
                                 % (slug, table[slug]["cle"], item["key"]))
        table[slug] = {"cle": item["key"], "piece": cle_piece, "nom": nom,
                       "item": item, "titre": item["data"].get("title"),
                       "type": type_depuis_item(item)}
    if not table:
        raise ErreurControle("aucune inscription .md dans le corpus %s" % cle_corpus)
    return table


def table_slugs(group_id, cle_corpus, cle_api):
    """{slug → clé d'item} des inscriptions du corpus final (bijection vérifiée).

    Le slug est le nom de fichier de l'unique pièce jointe .md de l'inscription,
    sans extension. Une passe par exécution, jamais crue depuis un cache.
    """
    return {slug: infos["cle"] for slug, infos in
            table_inscriptions(group_id, cle_corpus, cle_api).items()}


def verifier_slugs(table, slugs):
    """Échec nommé si un slug du lot est vide ou absent du corpus final."""
    if any(not (slug or "").strip() for slug in slugs):
        raise ErreurControle("inscription_key vide dans le lot d'assertions")
    orphelins = sorted({slug for slug in slugs if slug not in table})
    if orphelins:
        raise ErreurControle("slug(s) absent(s) du corpus final : %s"
                             % ", ".join(orphelins))


def pieces_corpus(group_id, cle_corpus, cle_api):
    """Comme table_inscriptions, avec le .md téléchargé, le titre et le type.

    Une seule passe de téléchargement par exécution : les 26 pièces du corpus
    sont lues une fois et comparées en mémoire.
    """
    table = table_inscriptions(group_id, cle_corpus, cle_api)
    for infos in table.values():
        infos["md"] = telecharger_piece(group_id, infos["piece"], cle_api)
    return table


# --------------------------------------------------------------------------- #
# Écritures Zotero
# --------------------------------------------------------------------------- #
def gabarit_chunk(group_id, cle_collection, numero, inscription, citation):
    """Gabarit POST de l'item « Chunk N » : métadonnées recopiées de l'inscription,
    extra (type + citation), collection des chunks, dc:relation vers l'inscription."""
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
    return gabarit


def poster_items(group_id, cle_api, gabarits, quoi="item"):
    """POST d'un lot d'items (TAILLE_LOT au plus par requête) ; clés dans l'ordre."""
    cles = []
    for debut in range(0, len(gabarits), TAILLE_LOT):
        lot = gabarits[debut:debut + TAILLE_LOT]
        _, reponse = json_api("POST", "/groups/%s/items" % group_id, cle_api, lot)
        reussis = (reponse or {}).get("successful") or {}
        if (reponse or {}).get("failed"):
            raise ErreurZotero("POST %s refusé : %s"
                               % (quoi, json.dumps(reponse, ensure_ascii=False)[:300]))
        for rang in range(len(lot)):
            entree = reussis.get(str(rang))
            if not entree or not entree.get("key"):
                raise ErreurZotero("POST %s %d refusé : %s"
                                   % (quoi, debut + rang,
                                      json.dumps(reponse, ensure_ascii=False)[:300]))
            cles.append(entree["key"])
    return cles


def lier_inscription_groupee(group_id, cle_api, cle_inscription, uris_chunks):
    """Un seul PUT versionné de l'inscription pour TOUTES ses relations de chunk.

    Renvoie (ajoutées, présentes, message d'échec ou None) : `présentes` compte
    les dc:relation inscription → chunk effectivement en place après la passe.
    Zotero pose la réciproque d'une relation dès le POST du chunk : la relation
    est alors déjà là au GET, et le PUT groupé n'ajoute que ce qui manque —
    jamais plus d'un PUT par inscription, aucune écriture s'il n'y a rien à
    ajouter (passe idempotente).
    """
    actuel = lire_item(group_id, cle_inscription, cle_api)
    if actuel is None:
        return 0, 0, "inscription %s disparue pendant le traitement" % cle_inscription
    relations = copy.deepcopy(actuel["data"].get("relations", {}) or {})
    existantes = relations_vers_liste(relations.get("dc:relation"))
    deja_la = [uri for uri in uris_chunks if uri in existantes]
    ajoutees = [uri for uri in uris_chunks if uri not in existantes]
    if ajoutees:
        toutes = deja_la + ajoutees
        relations["dc:relation"] = toutes[0] if len(toutes) == 1 else toutes
        donnees = copy.deepcopy(actuel["data"])
        donnees["relations"] = relations
        try:
            ecrire_item(group_id, cle_api, actuel, donnees)
        except ErreurZotero as err:
            return 0, len(deja_la), str(err)
    return len(ajoutees), len(deja_la) + len(ajoutees), None


def html_note(citation, localisation):
    """HTML de la note enfant : blockquote + localisation."""
    return ("<blockquote><p>%s</p></blockquote><p>Localisation : %s</p>"
            % (escape(citation), escape(localisation)))


def creer_notes(group_id, cle_api, cle_chunk, notes):
    """POST des notes enfants d'un chunk (lot) ; clés dans l'ordre."""
    gabarits = [{"itemType": "note", "note": note, "parentItem": cle_chunk,
                 "tags": [], "collections": []} for note in notes]
    return poster_items(group_id, cle_api, gabarits, quoi="note")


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


def items_par_cles(group_id, cles, cle_api):
    """{clé: item} pour un lot de clés (requêtes de TAILLE_LOT clés au plus)."""
    resultat = {}
    cles = [cle for cle in cles if cle]
    for debut in range(0, len(cles), TAILLE_LOT):
        lot = cles[debut:debut + TAILLE_LOT]
        _, page = json_api("GET", "/groups/%s/items?itemKey=%s&limit=%d"
                           % (group_id, ",".join(lot), TAILLE_LOT), cle_api)
        for item in page or []:
            resultat[item["key"]] = item
    return resultat


def notes_par_parent(group_id, cle_api):
    """{clé du parent: [HTML des notes enfants]} pour tout le groupe."""
    index, debut = {}, 0
    while True:
        _, page = json_api("GET", "/groups/%s/items?itemType=note&limit=100&start=%d"
                           % (group_id, debut), cle_api)
        page = page or []
        for note in page:
            parent = note["data"].get("parentItem")
            if parent:
                index.setdefault(parent, []).append(note["data"].get("note") or "")
        if len(page) < 100:
            return index
        debut += 100


def verifier_lot(group_id, cle_api, cle_collection, crees, notes=None):
    """Contrôles après création du lot ; renvoie {verifies, ecarts}.

    Relecture API groupée : titre, itemType document, collection, dc:relation
    vers l'inscription, ligne « Citation Narragora » du champ extra, et note
    enfant (blockquote + Localisation) retrouvée dans les notes du groupe.
    """
    items = items_par_cles(group_id, [c["chunk_key"] for c in crees], cle_api)
    if notes is None:
        notes = notes_par_parent(group_id, cle_api)
    ecarts, verifies = [], 0
    for chunk in crees:
        cle = chunk["chunk_key"]
        item = items.get(cle)
        if item is None:
            ecarts.append("%s : chunk introuvable après création" % cle)
            continue
        donnees = item["data"]
        problemes = []
        if donnees.get("title") != chunk.get("chunk_titre"):
            problemes.append("titre %r au lieu de %r" % (donnees.get("title"),
                                                         chunk.get("chunk_titre")))
        if donnees.get("itemType") != "document":
            problemes.append("itemType %r au lieu de « document »" % donnees.get("itemType"))
        if cle_collection not in donnees.get("collections", []):
            problemes.append("absent de la collection %s" % cle_collection)
        uri_inscription = uri_item(group_id, chunk.get("inscription_key_zotero"))
        if uri_inscription not in relations_vers_liste(
                donnees.get("relations", {}).get("dc:relation")):
            problemes.append("dc:relation ne vise pas l'inscription %s"
                             % chunk.get("inscription_key_zotero"))
        if PREF_CITATION + chunk["citation"] not in (donnees.get("extra") or ""):
            problemes.append("ligne Citation Narragora absente du champ extra")
        attendu = html_note(chunk["citation"], chunk["localisation"])
        if attendu not in notes.get(cle, []):
            problemes.append("note enfant (blockquote + Localisation) introuvable")
        if problemes:
            ecarts.append("%s : %s" % (cle, " ; ".join(problemes)))
        else:
            verifies += 1
    return {"verifies": verifies, "ecarts": ecarts}


# --------------------------------------------------------------------------- #
# Sous-commandes
# --------------------------------------------------------------------------- #
def enregistrement_complet(chunk, group_id, cle_api):
    """Complète un enregistrement de cache avec les détails de son inscription."""
    cle = chunk.get("inscription_key_zotero") or chunk.get("inscription_key")
    if not cle:
        return chunk
    details = details_inscription(group_id, cle, cle_api)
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


def charger_assertions_localisees(chemin):
    """Entrées d'un JSON d'assertions localisées (ou du format historique en liste).

    Champs lus : inscription_key (slug), citation (verbatim), localisation
    (page d'origine ou titre de section), assertion (la phrase). Le format
    historique (`texte`, `assertion_id`, `chunk_keys`) reste accepté : une
    entrée sans citation est localisée par le chemin à fenêtre glissante.
    L'identifiant d'assertion est « assertion-NNNN » (quatre chiffres), numéroté
    par ordre du fichier à partir de 1 ; un identifiant déjà porté est conservé.
    Le fichier est une source en lecture seule : il n'est jamais réécrit.
    """
    contenu = lire_json(chemin, defaut=None)
    if contenu is None:
        raise ErreurControle("fichier d'assertions introuvable : %s" % chemin)
    if isinstance(contenu, dict):
        liste = next((contenu[cle] for cle in ("assertions", "entrees", "items")
                      if isinstance(contenu.get(cle), list)), None)
        contenu = liste if liste is not None else [contenu]
    if not isinstance(contenu, list) or not contenu:
        raise ErreurControle("aucune assertion lisible dans %s" % chemin)
    entrees = []
    for rang, brut in enumerate(contenu, 1):
        if not isinstance(brut, dict):
            raise ErreurControle("entrée %d de %s n'est pas un objet" % (rang, chemin))
        localisation = brut.get("localisation")
        entrees.append({
            "assertion_key": (brut.get("assertion_key") or brut.get("assertion_id")
                              or "assertion-%04d" % rang),
            "inscription_key": (brut.get("inscription_key") or "").strip(),
            "citation": brut.get("citation") or "",
            "localisation": localisation if isinstance(localisation, str) else "",
            "assertion": brut.get("assertion") or brut.get("texte") or "",
            "rang": rang,
        })
    return entrees


def localiser(args, group_id, cle_api):
    """Localisation : citation exacte fournie, ou passages candidats (historique)."""
    if args.assertions_json:
        return localiser_localisees(args, group_id, cle_api)
    return localiser_historique(args, group_id, cle_api)


def localiser_localisees(args, group_id, cle_api):
    """Localisation du JSON réel : citation et localisation prises telles quelles.

    Contrôle : chaque citation doit être un passage exact du .md de son
    inscription (blancs normalisés ; une citation discontinue est découpée sur
    « [...] » / « […] » et chaque segment doit s'y retrouver). Statut
    « localise » avec debut et fin en caractères, ou statut « erreur » nommée
    (citation introuvable). Un slug absent du corpus fait échouer le lot AVANT
    toute écriture, en le nommant. Le champ `localisation` n'est jamais écrasé :
    les candidats éventuels vivent dans `localisation_candidats`.
    """
    entrees = charger_assertions_localisees(args.assertions_json)
    corpus = pieces_corpus(group_id, args.corpus, cle_api)
    verifier_slugs(corpus, [entree["inscription_key"] for entree in entrees])
    existants = lire_json(args.chunk_json, defaut=[]) or []
    bilan = bilan_vide()
    bilan["assertions"] = len(entrees)
    nouveaux = []
    for entree in entrees:
        slug, citation = entree["inscription_key"], entree["citation"]
        infos = corpus[slug]
        enregistrement = {
            "chunk_key": None, "chunk_titre": None, "chunk_uri": None,
            "inscription_key": slug, "inscription_key_zotero": infos["cle"],
            "inscription_titre": infos["titre"], "inscription_type": infos["type"],
            "citation": citation, "localisation": entree["localisation"],
            "debut": None, "fin": None,
            "assertion_keys": [entree["assertion_key"]],
            "tags": [], "candidat": False, "localisation_candidats": [],
        }
        if not normaliser(citation):
            enregistrement.update(statut="erreur",
                                  message="citation absente : %s (%s)"
                                          % (slug, entree["assertion_key"]))
            bilan["erreurs"] += 1
            nouveaux.append(enregistrement)
            continue
        position = position_citation(infos["md"], citation)
        if position is None:
            enregistrement.update(statut="erreur",
                                  message="citation introuvable : %s (%s) « %s »"
                                          % (slug, entree["assertion_key"],
                                             normaliser(citation)[:120]))
            bilan["erreurs"] += 1
            nouveaux.append(enregistrement)
            continue
        enregistrement.update(statut="localise", debut=position[0], fin=position[1])
        bilan["localises"] += 1
        nouveaux.append(enregistrement)
    # Les chunks déjà dans Zotero l'emportent ; l'union des assertion_keys se
    # fait dans la déduplication (même passage cité par plusieurs assertions).
    resultat = dedupliquer_chunks([c for c in existants if c.get("chunk_key")] + nouveaux)
    if not args.dry_run:
        ecrire_json(args.chunk_json, [normaliser_enregistrement(c) for c in resultat])
    bilan["prets"] = sum(1 for c in resultat if c.get("statut") == "pret")
    bilan["total"] = len(resultat)
    return bilan, resultat


def localiser_historique(args, group_id, cle_api):
    """Ancien chemin (assertion.json : `texte` sans citation, fenêtre glissante).

    Les candidats sont écrits dans `localisation_candidats` — le champ
    `localisation` de l'assertion n'est jamais écrasé par un objet.
    """
    assertions = charger_assertions(args.assertion_json)
    if not assertions:
        raise ErreurControle("aucune assertion dans %s" % args.assertion_json)
    table = pieces_corpus(group_id, args.corpus, cle_api)
    chunks = lire_json(args.chunk_json, defaut=[]) or []
    bilan = bilan_vide()
    bilan["assertions"] = len(assertions)
    connus = {(normaliser(c.get("inscription_key")), normaliser(c.get("citation")))
              for c in chunks}
    ajouts = []
    for assertion in assertions:
        identifiant = assertion.get("assertion_key") or assertion.get("assertion_id")
        termes = termes_significatifs(assertion.get("assertion") or assertion.get("texte"))
        candidats = []
        for slug, infos in sorted(table.items()):
            if not infos["md"]:
                continue
            for passage in trouver_passages(infos["md"], termes):
                if (normaliser(slug), normaliser(passage["citation"])) in connus:
                    continue
                candidat = candidat_de_passage(identifiant, slug, passage)
                candidat["inscription_key_zotero"] = infos["cle"]
                candidat["inscription_titre"] = infos["titre"]
                candidat["inscription_type"] = infos["type"]
                candidats.append(candidat)
        candidats.sort(key=lambda c: (-c["score"], c["inscription_key"]))
        candidats = candidats[:MAX_PASSAGES]
        bilan["candidats"] = bilan.get("candidats", 0) + len(candidats)
        bilan["sans_passage"] = bilan.get("sans_passage", 0) + (0 if candidats else 1)
        assertion["localisation_candidats"] = [
            {"inscription_key": c["inscription_key"], "citation": c["citation"],
             "debut": c["debut"], "fin": c["fin"], "score": c["score"]}
            for c in candidats]
        ajouts.extend(candidats)
    if not args.dry_run:
        ecrire_json(args.chunk_json,
                    [normaliser_enregistrement(c) for c in dedupliquer_chunks(chunks + ajouts)])
        ecrire_json(args.assertion_json, assertions)
    bilan["total"] = len(ajouts)
    return bilan, chunks + ajouts


def extraire(args, group_id, cle_api):
    """Extraction : chunk.json reconstruit depuis Zotero et les citations localisées.

    Un enregistrement par citation exacte distincte du lot, mutualisé par
    (inscription_key, citation normalisée aux espaces) : `assertion_keys`
    réunit les assertions qui citent ce passage. Les chunks déjà dans Zotero
    l'emportent (statut « deja_present ») et leur inscription est retraduite en
    slug ; les enregistrements en erreur restent en erreur, jamais promus.
    """
    table = table_inscriptions(group_id, args.corpus, cle_api)
    slug_par_cle = {infos["cle"]: slug for slug, infos in table.items()}
    items = balayer_collection(group_id, args.collection, cle_api)
    chunks_zotero = []
    for item in items:
        if item["data"].get("itemType") == "note":
            continue
        chunks_zotero.append(enregistrement_complet(
            chunk_depuis_item(item, lire_enfants(group_id, item["key"], cle_api), slug_par_cle),
            group_id, cle_api))
    existants = lire_json(args.chunk_json, defaut=[]) or []
    localises, erreurs = [], []
    for chunk in existants:
        if chunk.get("chunk_key"):
            continue
        if chunk.get("statut") == "erreur":
            erreurs.append(chunk)
            continue
        infos = table.get(chunk.get("inscription_key") or "")
        if infos is None:
            erreurs.append(dict(chunk, statut="erreur",
                                message="inscription %r absente du corpus final"
                                        % chunk.get("inscription_key")))
            continue
        chunk.update(inscription_key_zotero=infos["cle"], inscription_titre=infos["titre"],
                     inscription_type=infos["type"], statut="pret", candidat=False)
        localises.append(chunk)
    resultat = dedupliquer_chunks(chunks_zotero + localises)
    sortie = ([normaliser_enregistrement(c) for c in resultat]
              + [normaliser_enregistrement(c) for c in erreurs])
    if not args.dry_run:
        ecrire_json(args.chunk_json, sortie)
    bilan = bilan_vide()
    bilan["chunks"] = len(resultat)
    bilan["prets"] = sum(1 for c in resultat if c.get("statut") == "pret")
    bilan["deja_present"] = sum(1 for c in resultat if c.get("chunk_key"))
    bilan["localises"] = sum(1 for c in resultat if c.get("statut") == "localise")
    bilan["erreurs"] = len(erreurs)
    bilan["total"] = len(sortie)
    return bilan, sortie


def enregistrer(args, group_id, cle_api):
    """Registration : création dans Zotero des chunks « pret », un PUT par inscription.

    Pré-validation du lot entier (champs requis, seuil de longueur, slugs du
    corpus) AVANT tout appel d'écriture : un seul chunk fautif rejette le lot,
    aucune création partielle. La déduplication (inscription, citation
    normalisée) contre la collection Zotero rend la passe idempotente. Les
    chunks d'une même inscription sont POSTés en lot, leurs notes enfants en
    lot, puis les relations symétriques de l'inscription partent en UN SEUL PUT
    versionné (26 PUT pour 673 chunks). Vérification après création par
    relecture API groupée ; tout écart est compté en erreur.
    """
    table = table_inscriptions(group_id, args.corpus, cle_api)
    chunks = lire_json(args.chunk_json, defaut=[]) or []
    bilan = bilan_vide()
    lot = [c for c in chunks
           if not c.get("chunk_key") and c.get("statut") in ("pret", "localise")
           and not c.get("candidat")]
    lot.sort(key=lambda c: (c.get("inscription_key") or "", normaliser(c.get("citation"))))
    verifier_slugs(table, [c.get("inscription_key") for c in lot])
    # Chunks déjà enregistrés (clé au cache) : un second passage ne crée rien
    # et le dit.
    bilan["deja_present"] = sum(1 for c in chunks if c.get("chunk_key"))

    # -- 1. Pré-validation du lot : un chunk fautif rejette le lot entier,
    #       aucune écriture (ni cache, ni Zotero).
    fautifs = []
    for chunk in lot:
        manques = [champ for champ in ("inscription_key", "citation", "localisation")
                   if not normaliser(chunk.get(champ, ""))]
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
            ecrire_json(args.chunk_json, [normaliser_enregistrement(c) for c in chunks])
        bilan["erreurs"] = len(fautifs)
        bilan["messages"] = [m for _, m in fautifs]
        bilan["erreur"] = "lot rejeté : %d chunk(s) fautif(s), rien n'a été créé" % len(fautifs)
        return bilan, chunks
    if args.limite:
        lot = echantillon_reparti(lot, args.limite)
    bilan["prets"] = len(lot)

    # -- 2. Déduplication exacte (inscription, citation normalisée) contre la
    #       collection Zotero : re-run idempotent, aucun nouveau chunk.
    items = balayer_collection(group_id, args.collection, cle_api)
    restants = []
    for chunk in lot:
        cle_inscription = table[chunk["inscription_key"]]["cle"]
        chunk["inscription_key_zotero"] = cle_inscription
        existant = chunk_duplon(items, cle_inscription, normaliser(chunk["citation"]))
        if existant is not None:
            chunk.update(chunk_key=existant["key"], chunk_titre=existant["data"].get("title"),
                         statut="deja_present")
            bilan["deja_present"] += 1
            continue
        restants.append(chunk)
    par_slug = {}
    for chunk in restants:
        par_slug.setdefault(chunk["inscription_key"], []).append(chunk)
    bilan["inscriptions_liees"] = len(par_slug)
    bilan["a_creer"] = len(restants)
    if args.dry_run:
        bilan["relations_a_poser"] = len(par_slug)
        bilan["detail_inscriptions"] = {slug: len(par_slug[slug]) for slug in sorted(par_slug)}
        if not restants:
            bilan["message"] = ("second passage : aucun chunk à créer, %d déjà présent(s)"
                                % bilan["deja_present"])
        return bilan, chunks
    if not restants:
        bilan["message"] = ("second passage : aucun chunk créé, %d déjà présent(s)"
                            % bilan["deja_present"])
        return bilan, chunks

    # -- 3. Écriture, inscription par inscription : POST des chunks du lot,
    #       notes enfants du lot, puis un seul PUT groupé des dc:relation.
    suivant = numero_suivant(items)
    crees = []
    for slug in sorted(par_slug):
        groupe = par_slug[slug]
        inscription = table[slug]["item"]
        gabarits, numeros = [], []
        for chunk in groupe:
            gabarits.append(gabarit_chunk(group_id, args.collection, suivant, inscription,
                                          chunk["citation"]))
            numeros.append(suivant)
            suivant += 1
        cles = poster_items(group_id, cle_api, gabarits, quoi="chunk")
        for chunk, cle, numero in zip(groupe, cles, numeros):
            chunk.update(chunk_key=cle, chunk_titre="Chunk %d" % numero, statut="cree")
            crees.append(chunk)
        poster_items(group_id, cle_api,
                     [{"itemType": "note", "note": html_note(c["citation"], c["localisation"]),
                       "parentItem": c["chunk_key"], "tags": [], "collections": []}
                      for c in groupe], quoi="note")
        ajoutees, presentes, message = lier_inscription_groupee(
            group_id, cle_api, table[slug]["cle"],
            [uri_item(group_id, c["chunk_key"]) for c in groupe])
        bilan["relations_posees"] += presentes
        bilan["relations_ajoutees"] += ajoutees
        if message:
            for c in groupe:
                c["avertissement"] = "relation groupée de %s non posée : %s" % (slug, message)

    # -- 4. Vérification après création : relecture API groupée, tout écart en erreur.
    controle = verifier_lot(group_id, cle_api, args.collection, crees)
    par_cle = {c["chunk_key"]: c for c in crees}
    for ecart in controle["ecarts"]:
        cle = ecart.split(" : ")[0]
        if cle in par_cle:
            par_cle[cle].update(statut="erreur", message="chunk créé mais écart : %s" % ecart)
            bilan["erreurs"] += 1
    bilan["verifies"] = controle["verifies"]
    bilan["crees"] = sum(1 for c in crees if c.get("statut") == "cree")
    if controle["ecarts"]:
        bilan["ecarts"] = controle["ecarts"]
    ecrire_json(args.chunk_json, [normaliser_enregistrement(c) for c in chunks])
    return bilan, chunks


def fusion(args, group_id, cle_api):
    """Fusion de deux chunks du cache (identifiés par clé Zotero)."""
    chunks = lire_json(args.chunk_json, defaut=[])
    par_cle = {c.get("chunk_key"): c for c in chunks if c.get("chunk_key")}
    chunk_a, chunk_b = par_cle.get(args.a), par_cle.get(args.b)
    if not chunk_a or not chunk_b:
        raise SystemExit("ERREUR : chunks %s / %s introuvables dans %s." % (args.a, args.b, args.chunk_json))
    cle_inscription = chunk_a.get("inscription_key_zotero")
    if not cle_inscription and args.corpus:
        cle_inscription = table_slugs(group_id, args.corpus, cle_api).get(
            chunk_a.get("inscription_key"))
    cle_inscription = cle_inscription or chunk_a.get("inscription_key")
    inscription = lire_item(group_id, cle_inscription, cle_api)
    if inscription is None:
        raise SystemExit("ERREUR : inscription %s introuvable." % cle_inscription)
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
    communs.add_argument("--collection", default=None, help="clé de la collection « Chunks » de la vague")
    communs.add_argument("--corpus", default=None, help="clé de la collection du corpus final")
    communs.add_argument("--assertions", default=None, help="clé de la collection « Assertions » de la vague")
    communs.add_argument("--chunk-json", default="chunk.json", help="cache des chunks (défaut : ./chunk.json)")
    communs.add_argument("--assertion-json", default="assertion.json", help="cache des assertions (défaut : ./assertion.json)")
    communs.add_argument("--assertions-json", default=None,
                         help="JSON d'assertions localisées (slug, citation, localisation, assertion) — lecture seule")
    communs.add_argument("--limite", type=int, default=None,
                         help="borner le lot de registration à N chunks (témoins), répartis sur les inscriptions")
    communs.add_argument("--dry-run", action="store_true", help="ne rien écrire (ni Zotero ni cache)")
    communs.add_argument("--json", action="store_true", help="sortie JSON pour l'agent")
    sous = parseur.add_subparsers(dest="commande", required=True)
    for nom, aide in (("localisation", "localiser la citation exacte de chaque assertion dans le .md de son inscription"),
                      ("extraction", "constituer chunk.json : un chunk par citation exacte distincte"),
                      ("registration", "enregistrer les chunks dans la collection « Chunks »"),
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
    requis = {"localisation": ["corpus"], "extraction": ["collection", "corpus"],
              "registration": ["collection", "corpus"],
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
    except ErreurControle as err:
        print("Échec de contrôle : %s" % err, file=sys.stderr)
        return 1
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
