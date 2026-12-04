#!/usr/bin/env python3
"""assertion.py : assertions d'une vague (Narragora) — extraction, registration,
fusion, evaluation.

Une assertion est un mini-énoncé de SEUIL_LONGUEUR = 300 caractères au plus,
embarquant des chips de citation Zotero qui citent des chunks (clé Zotero du
chunk, jamais l'inscription : « sans chunk, pas d'assertion sourcée »). Elle vit
dans Zotero comme item « document » (« Assertion N ») de la collection
« Assertions » de la vague : créateurs, date et éditeur recopiés de son
inscription, champ extra de trois lignes exactement — « Type Narragora :
Document (thsna:Document) », « Assertion Narragora : <phrase> », « Inscription :
<slug> » — et note enfant portant les chips de ses chunks (un document n'a pas
de champ HTML). Le texte de l'assertion vit dans l'extra, la localisation et les
chips dans la note enfant, sous une racine <div data-schema-version="9"
data-citation-items="…"> porteuse du registre CSL des chunks cités. Une
assertion peut être portée par plusieurs chunks, un chunk peut appuyer
plusieurs assertions (plusieurs-à-plusieurs).

REGISTRATION : le JSON localisé (inscription_key = slug, citation, localisation,
assertion) est la semence, comme chunk.json l'est du chunk ; la registration le
joint au cache des chunks par assertion_keys (« assertion-NNNN », ordre du
fichier), puis Zotero fait foi. Le registre de la note porte une entrée par
chunk cité (itemData = sa donnée CSL) ; chaque chip vise la clé du chunk
(locator = localisation de l'assertion, label = page) et son texte affiché
reprend le rendu auteur/année de la donnée CSL, jamais une chaîne inventée.
Idempotence par couple stable (slug d'inscription, phrase normalisée aux
espaces), comparé à la collection avant écriture : relancer ne crée rien et le
dit. Un lot de 50 au plus se valide en entier avant écriture — un fautif le
rejette sans écriture partielle — et un échec réseau se relance sans doublon.
`--limite N` borne la passe aux témoins. Le JSON semence n'est jamais réécrit.

L'extraction propose des assertions en vrac : LightRAG (corpus final ingéré)
répond aux questions de la vague, chaque phrase de réponse est une assertion
candidate ; l'humain trie après coup (tri « rejetee » dans le cache ou
suppression d'items Zotero), aucune validation préalable. Zotero fait foi en cas
d'écart : assertion.json n'est qu'un cache de l'ancien chemin.

Tags Zotero natifs sur l'item (jamais des notes JSON), posés par `evaluation` :
  - « non-sourcée » : aucun chunk ne justifie l'assertion, même à créer — le tag
    n'est posé qu'après un passage réel de chunk localisation (chunk.py
    localisation) ayant rendu zéro candidat, jamais sur une assertion pas encore
    examinée ;
  - « inutilisée » : aucune narrative de l'enquête ne la cite — aucune note des
    « Narratives » de la vague ne cite (par ses chips) un des chunks de
    l'assertion.
Aucune fonction de suppression dans ce script : uniquement des tags — la
suppression d'un item Zotero appartient à l'humain. La fusion est la seule
à poser « inutilisée » elle-même, sur l'assertion absorbée.

FUSION : reformuler l'ensemble sous 300 caractères sans perte de sens ni
d'information (la reformulation est fournie par l'agent — le seuil et la
non-vacuité sont contrôlés, le jugement de perte lui revient), sinon fusion
refusée. En cas de fusion, la proposition finale porte l'union des chunks des
deux assertions d'origine ; dans Zotero, la note enfant de l'assertion conservée
est réécrite (chips de l'union), l'absorbée reçoit « inutilisée ».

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

Usage :
  python3 assertion.py extraction --questions questions.txt [--reponses reponses.json]
  python3 assertion.py registration --assertions <clé-collection> \
      --assertions-json assertions_vague1.json --chunk-json chunk_vague1.json \
      [--chunks <clé>] [--corpus <clé>] [--registre <fichier.registre.json>] \
      [--limite N] [--dry-run] [--json]
  python3 assertion.py fusion --a <clé> --b <clé> --texte "<reformulation>" --group <id> --assertions <clé>
  python3 assertion.py evaluation --group <id> --assertions <clé> [--narratives <clé>]
Groupe : --group ou $ZOTERO_GROUP_ID ; clé API : --api-key ou $ZOTERO_API_KEY.
LightRAG : $LIGHTRAG_PORT (défaut 9621), $LIGHTRAG_API_KEY (sinon .env du RAG).
Codes de sortie : 0 réussite, 1 échec de contrôle, 2 erreur d'usage.
Aucune suppression, jamais de DELETE : les états sont des tags, le tri humain
appartient à l'humain.
"""
import argparse
import copy
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from html import escape

CHEMIN_OUTILS = os.path.dirname(os.path.abspath(__file__))
if CHEMIN_OUTILS not in sys.path:
    sys.path.insert(0, CHEMIN_OUTILS)

from chunk import (  # noqa: E402
    ErreurControle, ErreurZotero, RE_DATA_CITATION, TAILLE_LOT,
    TYPE_NARRAGORA_DOCUMENT, balayer_collection, charger_assertions_localisees,
    chip_html, cle_depuis_payload, cle_depuis_uri, cles_citees_par_notes,
    echantillon_reparti, ecrire_item, ecrire_json, encoder_payload, items_par_cles,
    json_api, lire_cle_api, lire_csljson, lire_enfants, lire_group_id, lire_item,
    lire_json, normaliser, notes_dune_collection, notes_par_parent, poser_tag,
    poster_items, registre_csl, rendu_chip, tags_de, uri_item,
)

SEUIL_LONGUEUR = 300
TAG_NON_SOURCEE = "non-sourcée"
TAG_INUTILISEE = "inutilisée"
COLLECTION_DEFAUT = "assertions"
PREF_ASSERTION = "Assertion Narragora : "
PREF_INSCRIPTION = "Inscription : "
RE_TITRE_ASSERTION = re.compile(r"^Assertion\s+(\d+)$")
RE_REGISTRE = re.compile(r'data-citation-items="([^"]*)"')
RE_PHRASE = re.compile(r"(?<=[.!?»”])\s+(?=[A-ZÀ-ÖØ-Þ«“(\d])|\n+")
RE_PUCE = re.compile(r"^\s*(?:[-•*]|\d+[.)])\s+")


# --------------------------------------------------------------------------- #
# Logique pure
# --------------------------------------------------------------------------- #
def longueur_valide(texte, seuil=SEUIL_LONGUEUR):
    """L'assertion respecte-t-elle le seuil de 300 caractères (après normalisation) ?"""
    return len(normaliser(texte)) <= seuil


def decouper_assertions(texte, seuil=SEUIL_LONGUEUR):
    """Découpe une réponse en assertions candidates (phrases), avec leur longueur.

    Renvoie [{texte, trop_longue}] ; rien n'est tronqué : une phrase trop longue
    est signalée (trop_longue), le tri appartient à l'humain.
    """
    candidates = []
    for segment in RE_PHRASE.split(texte or ""):
        segment = RE_PUCE.sub("", segment or "").strip()
        if segment:
            candidates.append({"texte": segment, "trop_longue": not longueur_valide(segment, seuil)})
    return candidates


def assertion_id(texte):
    """Identifiant stable du cache : slug du texte (60 caractères) + empreinte."""
    slug = re.sub(r"[^a-z0-9]+", "-", (texte or "").lower()).strip("-")[:60]
    return "%s-%s" % (slug or "assertion", hashlib.sha1((texte or "").encode("utf-8")).hexdigest()[:8])


def fichiers_des_references(references):
    """Fichiers sources cités par une réponse LightRAG (clé file_path des références)."""
    return sorted({r.get("file_path") for r in (references or {}).values()
                   if isinstance(r, dict) and r.get("file_path")})


def propositions_depuis_reponses(reponses, seuil=SEUIL_LONGUEUR):
    """Assertions candidates depuis des réponses LightRAG [{requete, response, references}]."""
    propositions = []
    for reponse in reponses:
        for candidate in decouper_assertions(reponse.get("response") or "", seuil):
            propositions.append({
                "assertion_id": assertion_id(candidate["texte"]),
                "assertion_key": None,
                "texte": candidate["texte"],
                "trop_longue": candidate["trop_longue"],
                "chunk_keys": [],
                "tags": [],
                "tri": None,
                "statut": "proposee",
                "localisation": {"effectuee": False, "candidats": 0},
                "origine": {"requete": reponse.get("requete"),
                            "fichiers": fichiers_des_references(reponse.get("references"))},
            })
    return propositions


def fusionner_assertions(assertion_a, assertion_b, reformulation, seuil=SEUIL_LONGUEUR):
    """Fusion de deux assertions : (assertion fusionnée, None) ou (None, raison).

    La reformulation doit être non vide et sous le seuil ; la fusion garde la
    clé de la première assertion et porte l'union des chunks des deux.
    """
    if not normaliser(reformulation):
        return None, "reformulation vide"
    if not longueur_valide(reformulation, seuil):
        return None, "fusion refusée : %d caractères, seuil de %d" % (
            len(normaliser(reformulation)), seuil)
    fusionnee = dict(assertion_a)
    fusionnee.update(
        texte=normaliser(reformulation), trop_longue=False,
        chunk_keys=list(dict.fromkeys((assertion_a.get("chunk_keys") or [])
                                      + (assertion_b.get("chunk_keys") or []))),
        fusion_de=[assertion_a.get("assertion_key"), assertion_b.get("assertion_key")])
    return fusionnee, None


def chunks_cites(html):
    """Clés des chunks cités par les chips d'un HTML de note."""
    return {cle for cle in (cle_depuis_payload(urllib.parse.unquote(p))
                            for p in RE_DATA_CITATION.findall(html or "")) if cle}


def note_html(texte, chips, entrees_csl):
    """HTML de la note d'assertion : racine data-citation-items, texte, chips."""
    return ('<div data-schema-version="9" data-citation-items="%s"><p>%s %s</p></div>'
            % (encoder_payload(entrees_csl), escape(texte), " ".join(chips)))


def annee_de(date):
    """Année d'une date Zotéro (premier motif 19xx/20xx), sinon None."""
    m = re.search(r"(?:19|20)\d{2}", date or "")
    return m.group(0) if m else None


def chips_d_assertion(group_id, chunk_keys, registre_chunks, csl):
    """(chips HTML, entrées CSL) des chunks d'une assertion, dédupliqués par clé."""
    chips, entrees, vues = [], [], set()
    for cle in chunk_keys:
        if cle in vues or cle not in registre_chunks:
            continue
        vues.add(cle)
        chunk = registre_chunks[cle]
        chips.append(chip_html(group_id, cle, locator=chunk.get("localisation") or None,
                               rendu=rendu_chip(chunk.get("inscription_titre"),
                                                annee_de(chunk.get("inscription_date")),
                                                chunk.get("localisation"))))
        if cle in csl:
            entrees.append({"uris": [uri_item(group_id, cle)], "itemData": csl[cle]})
    return chips, entrees


# --------------------------------------------------------------------------- #
# Item « Assertion N » : forme, clé d'idempotence, numérotation
# --------------------------------------------------------------------------- #
def ligne_extra(item, prefixe):
    """Valeur de la ligne d'`extra` qui commence par `prefixe` ; None si absente."""
    for ligne in (item["data"].get("extra") or "").split("\n"):
        if ligne.startswith(prefixe):
            return ligne[len(prefixe):]
    return None


def cle_idempotence_assertion(item):
    """(slug d'inscription, phrase normalisée aux espaces) lus dans l'`extra`.

    None si l'item ne porte pas les deux lignes : un item étranger à la série
    n'entre jamais dans la table d'idempotence.
    """
    slug, phrase = ligne_extra(item, PREF_INSCRIPTION), ligne_extra(item, PREF_ASSERTION)
    if slug is None or phrase is None:
        return None
    return (normaliser(slug), normaliser(phrase))


def numero_suivant_assertions(items):
    """Max des numéros « Assertion N » de la collection + 1, jamais depuis zéro."""
    max_num = 0
    for item in items:
        m = RE_TITRE_ASSERTION.match(item["data"].get("title") or "")
        if m:
            max_num = max(max_num, int(m.group(1)))
    return max_num + 1


def associer_chunks(chunks):
    """{assertion_key: [chunk, ...]} : jointure par le champ assertion_keys du chunk."""
    par_assertion = {}
    for chunk in chunks:
        if not chunk.get("chunk_key"):
            continue
        for cle in chunk.get("assertion_keys") or []:
            par_assertion.setdefault(cle, []).append(chunk)
    return par_assertion


def annee_du_csl(item_data):
    """Année de la donnée CSL (issued, sinon published-*), sous forme de texte."""
    for champ in ("issued", "published-print", "published-online"):
        parties = ((item_data.get(champ) or {}).get("date-parts") or [[None]])[0]
        if parties and parties[0]:
            return str(parties[0])
    return None


def rendu_du_csl(item_data):
    """Texte affiché d'un chip : rendu auteur/année de la donnée CSL.

    Aucune chaîne inventée : le nom vient de `author[].family` (ou literal), à
    défaut le titre CSL (le repli du chunk est « Chunk N ») ; l'année de
    `issued`. Le locator vit dans le payload du chip, où Zotero le rend lui-même
    : le texte affiché reste le rendu auteur/année, jamais un « p. <section> ».
    Le formatage est celui de chunk.rendu_chip, partagé avec les chips de chunk.
    """
    auteur = None
    for personne in item_data.get("author") or []:
        nom = personne.get("family") or personne.get("literal") or personne.get("name")
        if nom:
            auteur = nom
            break
    titre = auteur or item_data.get("title") or item_data.get("publisher")
    return rendu_chip(titre, annee_du_csl(item_data))


def note_assertion(chips, entrees_csl, localisation):
    """Note enfant de l'assertion : racine à registre, paragraphe de chips, localisation."""
    return ('<div data-schema-version="9" data-citation-items="%s"><p>%s</p>'
            '<p>Localisation : %s</p></div>'
            % (registre_csl(entrees_csl), " ".join(chips), escape(localisation)))


def extra_assertion(phrase, slug):
    """Les trois lignes exactes du champ extra d'une assertion."""
    return [TYPE_NARRAGORA_DOCUMENT, PREF_ASSERTION + phrase, PREF_INSCRIPTION + slug]


def gabarit_assertion(cle_collection, numero, inscription, phrase, slug):
    """Gabarit POST de l'item « Assertion N » : métadonnées de l'inscription, extra, collection."""
    gabarit = {
        "itemType": "document",
        "title": "Assertion %d" % numero,
        "creators": copy.deepcopy(inscription.get("creators", [])),
        "extra": "\n".join(extra_assertion(phrase, slug)),
        "collections": [cle_collection],
        "tags": [],
    }
    for champ in ("date", "publisher"):
        if inscription.get(champ):
            gabarit[champ] = inscription[champ]
    return gabarit


def controler_entree(entree, chunks_par_assertion):
    """Message de faute d'une entrée du JSON semence, ou None (pré-validation du lot)."""
    manques = [champ for champ in ("inscription_key", "assertion", "localisation")
               if not normaliser(entree.get(champ, ""))]
    if manques:
        return "champ(s) manquant(s) : %s" % ", ".join(manques)
    chunks = chunks_par_assertion.get(entree["assertion_key"]) or []
    if not chunks:
        return "aucun chunk du cache n'atteste %s" % entree["assertion_key"]
    if any(not c.get("chunk_key") for c in chunks):
        return "chunk sans clé Zotero pour %s" % entree["assertion_key"]
    if any(not c.get("inscription_key_zotero") for c in chunks):
        return "chunk sans inscription Zotero pour %s" % entree["assertion_key"]
    if any(normaliser(c.get("inscription_key")) != normaliser(entree["inscription_key"])
           for c in chunks):
        return ("slug d'inscription divergent entre le JSON (%s) et son chunk pour %s"
                % (entree["inscription_key"], entree["assertion_key"]))
    return None


CLE_DE_JOINTURE_REGISTRE = ("assertion_id ; le titre Assertion N est une série humaine, "
                          "jamais une clé")


def chemin_du_registre(args):
    """Registre à écrire ou à mettre à jour : --registre, sinon à côté du cache d'assertions."""
    if getattr(args, "registre", None):
        return args.registre
    base = args.assertions_json or "assertions.json"
    return (base[:-5] if base.lower().endswith(".json") else base) + ".registre.json"


def numero_de_vague(args):
    """Numéro de vague : --vague, sinon lu dans le nom du JSON (« …vague1.json »)."""
    if getattr(args, "vague", None) is not None:
        return args.vague
    m = re.search(r"vague[-_]?(\d+)", os.path.basename(args.assertions_json or ""), re.I)
    return int(m.group(1)) if m else None


def table_items_assertions(items, crees=()):
    """{signature (slug, phrase) -> (clé d'item, titre)} des assertions présentes.

    Les items de la collection sont lus par leur `extra` ; les assertions créées
    dans le passage en cours apportent leur clé et leur titre, que la relecture
    de collection ne connaît pas encore.
    """
    table = {}
    for item in items:
        if item["data"].get("itemType") == "note":
            continue
        signature = cle_idempotence_assertion(item)
        if signature:
            table.setdefault(signature, (item["key"], item["data"].get("title")))
    for attendu in crees:
        lignes = attendu.get("extra") or []
        if len(lignes) < 3:
            continue
        signature = (normaliser(lignes[2][len(PREF_INSCRIPTION):]) if lignes[2].startswith(PREF_INSCRIPTION) else "",
                     normaliser(lignes[1][len(PREF_ASSERTION):]) if lignes[1].startswith(PREF_ASSERTION) else "")
        if attendu.get("cle"):
            table[signature] = (attendu["cle"], attendu.get("titre"))
    return table


def construire_registre(args, entrees, chunks_par_assertion, items, crees=(), ancien=None):
    """Registre de la vague : une entrée par assertion du JSON, jointe par assertion_id.

    Chaque entrée porte assertion_id (« assertion-NNNN », rang dans le fichier
    d'assertions), item_key, titre (affichage seul, jamais une clé), slug,
    chunk_keys et phrase_sha1. Une entrée déjà présente est mise à jour sur
    place, jamais dupliquée ; une entrée du registre absente du JSON est
    conservée telle quelle (aucune perte), à la fin.
    """
    table = table_items_assertions(items, crees)
    anciennes = {e.get("assertion_id"): e for e in (ancien or []) if isinstance(e, dict)}
    assertions = []
    for rang, entree in enumerate(entrees, start=1):
        ident = "assertion-%04d" % rang
        signature = (normaliser(entree.get("inscription_key")),
                     normaliser(entree.get("assertion")))
        item_key, titre = table.get(signature, (None, None))
        if item_key is None and ident in anciennes:
            item_key = anciennes[ident].get("item_key")
            titre = titre or anciennes[ident].get("titre")
        chunk_keys = sorted({c.get("chunk_key")
                             for c in chunks_par_assertion.get(entree.get("assertion_key"), [])
                             if c.get("chunk_key")})
        assertions.append({
            "assertion_id": ident,
            "item_key": item_key,
            "titre": titre,
            "slug": (entree.get("inscription_key") or "").strip(),
            "chunk_keys": chunk_keys,
            "phrase_sha1": hashlib.sha1(normaliser(entree.get("assertion")).encode("utf-8")
                                        ).hexdigest()[:12],
        })
    connus = {e["assertion_id"] for e in assertions}
    assertions.extend(dict(e) for ident, e in anciennes.items() if ident not in connus)
    assertions.sort(key=lambda e: str(e.get("assertion_id") or ""))
    return {
        "vague": numero_de_vague(args),
        "collections": {"assertions": args.assertions, "chunks": args.chunks,
                        "corpus": getattr(args, "corpus", None)},
        "cle_de_jointure": CLE_DE_JOINTURE_REGISTRE,
        "total": len(assertions),
        "assertions": assertions,
    }


def ecrire_registre(chemin, registre):
    """Écrit le registre si son contenu change ; renvoie (écrit, raison).

    Idempotence : une relance qui produit le même contenu ne touche pas au
    fichier (mtime inchangé) et le dit. Écriture atomique par fichier temporaire.
    """
    texte = json.dumps(registre, ensure_ascii=False, indent=1)
    if os.path.isfile(chemin):
        try:
            with open(chemin, encoding="utf-8") as fic:
                if fic.read() == texte:
                    return False, "inchangé"
        except OSError:
            pass
    dossier = os.path.dirname(os.path.abspath(chemin))
    if dossier and not os.path.isdir(dossier):
        os.makedirs(dossier, exist_ok=True)
    temporaire = "%s.tmp" % chemin
    with open(temporaire, "w", encoding="utf-8") as fic:
        fic.write(texte)
    os.replace(temporaire, chemin)
    return True, "écrit"


def maj_registre(args, entrees, chunks_par_assertion, items, crees=()):
    """Construit et écrit le registre de la vague ; bilan de comptes pour l'agent."""
    chemin = chemin_du_registre(args)
    if getattr(args, "limite", None):
        return {"chemin": chemin, "total": 0, "sans_item": 0, "sans_chunk": 0,
                "ecrit": False, "raison": "registration bornée (--limite) : registre non écrit"}
    ancien = None
    if os.path.isfile(chemin):
        contenu = lire_json(chemin, defaut=None)
        if isinstance(contenu, dict):
            ancien = contenu
    if not getattr(args, "corpus", None) and ancien:
        args.corpus = (ancien.get("collections") or {}).get("corpus")
    registre = construire_registre(args, entrees, chunks_par_assertion, items, crees,
                                   (ancien or {}).get("assertions"))
    bilan = {
        "chemin": chemin,
        "total": registre["total"],
        "sans_item": sum(1 for e in registre["assertions"] if not e.get("item_key")),
        "sans_chunk": sum(1 for e in registre["assertions"] if not e.get("chunk_keys")),
    }
    if getattr(args, "dry_run", False):
        bilan["ecrit"] = False
        bilan["raison"] = "dry-run : registre non écrit"
        return bilan
    ecrit, raison = ecrire_registre(chemin, registre)
    bilan["ecrit"] = ecrit
    bilan["raison"] = raison
    return bilan


def journal_assertions():
    """Journal de comptes de la registration des assertions."""
    return {"a_creer": 0, "crees": 0, "deja_present": 0, "chips_poses": 0,
            "notes_creees": 0, "notes_reprises": 0, "erreurs": 0, "verifies": 0}


# --------------------------------------------------------------------------- #
# LightRAG (conventions de miroir.py : port, clé facultative, en-tête X-API-Key)
# --------------------------------------------------------------------------- #
def cle_lightrag(chemin_env=None):
    """Clé de l'instance : $LIGHTRAG_API_KEY, sinon le .env du dossier RAG ; None si absente."""
    cle = os.environ.get("LIGHTRAG_API_KEY", "").strip()
    if cle:
        return cle
    if chemin_env and os.path.isfile(chemin_env):
        with open(chemin_env, encoding="utf-8") as fic:
            m = re.search(r"^LIGHTRAG_API_KEY=(.+)$", fic.read(), re.M)
            if m:
                return m.group(1).strip().strip("'\"")
    return None


def interroger_lightrag(requete, cle=None, port=None, mode="mix", url=None):
    """POST /query sur l'instance LightRAG ; renvoie la réponse JSON."""
    base = url or "http://127.0.0.1:%s" % (port or os.environ.get("LIGHTRAG_PORT", "9621"))
    requete_http = urllib.request.Request(
        base.rstrip("/") + "/query", data=json.dumps({"query": requete, "mode": mode}).encode("utf-8"),
        method="POST", headers={"Content-Type": "application/json", "Accept": "application/json"})
    if cle:
        requete_http.add_header("X-API-Key", cle)
    with urllib.request.urlopen(requete_http, timeout=300) as reponse:
        return json.loads(reponse.read().decode("utf-8"))


# --------------------------------------------------------------------------- #
# Cache
# --------------------------------------------------------------------------- #
def charger_cache(chemin):
    """Cache assertion.json : liste plate (l'objet {assertions: [...]} est accepté)."""
    contenu = lire_json(chemin, defaut=[])
    if isinstance(contenu, dict) and "assertions" in contenu:
        contenu = contenu["assertions"]
    return contenu if isinstance(contenu, list) else []


def registre_chunks(chemin_chunk_json):
    """Chunks du cache dotés d'une clé Zotero : {chunk_key: chunk}."""
    return {c["chunk_key"]: c for c in lire_json(chemin_chunk_json, defaut=[])
            if isinstance(c, dict) and c.get("chunk_key")}


def ajouter_propositions(assertions, propositions):
    """Ajoute les propositions au cache, dédupliquées par assertion_id (l'existante l'emporte)."""
    vus = {a.get("assertion_id") for a in assertions}
    for proposition in propositions:
        if proposition["assertion_id"] in vus:
            continue
        vus.add(proposition["assertion_id"])
        assertions.append(proposition)
    return assertions


# --------------------------------------------------------------------------- #
# Écritures Zotero
# --------------------------------------------------------------------------- #
def lire_csl(group_id, cles, cle_api):
    """CSL JSON des items (lots de 10) : {clé: itemData}.

    Même appel que chunk.lire_csljson, mais l'`id` rendu par Zotero en CSL est
    « <libId>/<clé> » (et non l'URI de l'item) : la clé est le dernier segment.
    Passer par chunk.lire_csljson rendrait une table vide, donc aucun chip.
    """
    resultat = {}
    cles = [cle for cle in dict.fromkeys(cles) if cle]
    for debut in range(0, len(cles), 10):
        lot = cles[debut:debut + 10]
        _, reponse = json_api(
            "GET", "/groups/%s/items?format=csljson&itemKey=%s" % (group_id, ",".join(lot)),
            cle_api)
        for item in (reponse or {}).get("items", []):
            cle = (item.get("id") or "").rstrip("/").rsplit("/", 1)[-1]
            if cle:
                resultat[cle] = item
    return resultat


def creer_note_assertion(group_id, cle_collection, cle_api, html):
    """POST de la note autonome dans la collection « assertions » ; renvoie (clé, item relu)."""
    gabarit = {"itemType": "note", "note": html, "collections": [cle_collection],
               "tags": [], "relations": {}}
    _, reponse = json_api("POST", "/groups/%s/items" % group_id, cle_api, [gabarit])
    if reponse.get("failed") or not reponse.get("successful"):
        raise ErreurZotero("POST note d'assertion refusé : %s"
                           % json.dumps(reponse, ensure_ascii=False)[:300])
    cle = reponse["successful"]["0"]["key"]
    return cle, lire_item(group_id, cle, cle_api)


def mettre_a_jour_note(group_id, cle_api, note, html):
    """PUT versionné du HTML d'une note ; renvoie la note relue."""
    donnees = copy.deepcopy(note["data"])
    donnees["note"] = html
    ecrire_item(group_id, cle_api, note, donnees)
    return lire_item(group_id, note["key"], cle_api)


def chips_et_note(group_id, entree, chunks, csl):
    """(chips, entrées CSL, HTML de note) d'une assertion, dédupliqués par clé.

    Le chip est celui de chunk.py (chip_html) : URI de groupe + clé du chunk,
    locator = localisation de l'assertion, label = page ; le texte affiché est
    le rendu auteur/année tiré de la donnée CSL (rendu_du_csl). Une donnée CSL
    manquante est une faute de contrôle, jamais un chip vide.
    """
    chips, entrees, vues = [], [], set()
    for chunk in chunks:
        cle = chunk["chunk_key"]
        if cle in vues:
            continue
        vues.add(cle)
        donnees = csl.get(cle)
        if donnees is None:
            raise ErreurControle("donnée CSL introuvable pour le chunk %s (%s)"
                                 % (cle, entree["assertion_key"]))
        chips.append(chip_html(group_id, cle, locator=entree["localisation"],
                               rendu=rendu_du_csl(donnees)))
        entrees.append({"uris": [uri_item(group_id, cle)], "itemData": donnees})
    return chips, entrees, note_assertion(chips, entrees, entree["localisation"])


def ecrire_lot_assertions(args, group_id, cle_api, tranche, suivant, chunks_par_assertion):
    """Un lot (50 au plus) : tout préparer et contrôler, puis POST items et notes.

    Les inscriptions sont relues par leur clé (inscription_key_zotero du chunk),
    les données CSL des chunks en une passe : une inscription ou une CSL
    manquante rejette le lot AVANT le premier POST, sans écriture partielle.
    Renvoie (attendus du contrôle, numéro suivant).
    """
    cles_inscriptions = sorted({chunks_par_assertion[e["assertion_key"]][0]["inscription_key_zotero"]
                                for e in tranche})
    inscriptions = items_par_cles(group_id, cles_inscriptions, cle_api)
    manquantes = [cle for cle in cles_inscriptions if cle not in inscriptions]
    if manquantes:
        raise ErreurControle("inscription(s) Zotero introuvable(s) : %s" % ", ".join(manquantes))
    csl = lire_csl(group_id, [c["chunk_key"] for e in tranche
                             for c in chunks_par_assertion[e["assertion_key"]]], cle_api)
    gabarits, notes, attendus = [], [], []
    for entree in tranche:
        chunks = chunks_par_assertion[entree["assertion_key"]]
        cle_inscription = chunks[0]["inscription_key_zotero"]
        phrase = normaliser(entree["assertion"])
        numero = suivant
        suivant += 1
        _, _, html = chips_et_note(group_id, entree, chunks, csl)
        gabarits.append(gabarit_assertion(args.assertions, numero,
                                          inscriptions[cle_inscription]["data"],
                                          phrase, entree["inscription_key"]))
        notes.append(html)
        attendus.append({"titre": "Assertion %d" % numero,
                         "extra": extra_assertion(phrase, entree["inscription_key"]),
                         "chunks": [c["chunk_key"] for c in chunks],
                         "localisation": entree["localisation"],
                         "assertion_key": entree["assertion_key"]})
    cles = poster_items(group_id, cle_api, gabarits, quoi="assertion")
    for attendu, cle in zip(attendus, cles):
        attendu["cle"] = cle
    poster_items(group_id, cle_api,
                 [{"itemType": "note", "note": html, "parentItem": cle,
                   "tags": [], "collections": []} for cle, html in zip(cles, notes)],
                 quoi="note")
    return attendus, suivant


def verifier_lot_assertions(group_id, cle_api, cle_collection, crees, cles_chunks, notes):
    """Relecture API du lot créé : item, extra, collection, note et chips.

    Contrôles : itemType document, titre « Assertion N », appartenance à la
    collection, champ extra égal aux trois lignes attendues, note enfant à
    racine data-schema-version 9 dont le registre et les payloads data-citation
    se décodent et dont les URI pointent des chunks réels de la vague.
    Renvoie {verifies, chips, ecarts}.
    """
    items = items_par_cles(group_id, [c["cle"] for c in crees], cle_api)
    ecarts, verifies, chips = [], 0, 0
    for attendu in crees:
        item = items.get(attendu["cle"])
        if item is None:
            ecarts.append("%s : assertion introuvable après création" % attendu["cle"])
            continue
        donnees = item["data"]
        problemes, poses = [], 0
        if donnees.get("itemType") != "document":
            problemes.append("itemType %r au lieu de « document »" % donnees.get("itemType"))
        if donnees.get("title") != attendu["titre"]:
            problemes.append("titre %r au lieu de %r" % (donnees.get("title"), attendu["titre"]))
        if cle_collection not in (donnees.get("collections") or []):
            problemes.append("absent de la collection %s" % cle_collection)
        lignes = (donnees.get("extra") or "").split("\n")
        if lignes != attendu["extra"]:
            problemes.append("champ extra non conforme (%d ligne(s))" % len(lignes))
        html = next((n for n in notes.get(attendu["cle"], [])
                     if 'data-schema-version="9"' in n), None)
        if html is None:
            problemes.append("note enfant à racine data-schema-version 9 introuvable")
        else:
            poses = len(RE_DATA_CITATION.findall(html))
            m = RE_REGISTRE.search(html)
            registre = None
            if m:
                try:
                    registre = json.loads(urllib.parse.unquote(m.group(1)))
                except ValueError:
                    registre = None
            if not isinstance(registre, list) or not registre:
                problemes.append("registre data-citation-items absent ou illisible")
            else:
                uris = {u for e in registre if isinstance(e, dict)
                        for u in (cle_depuis_uri(uri) for uri in e.get("uris") or []) if u}
                if uris != set(attendu["chunks"]):
                    problemes.append("registre %s au lieu de %s"
                                     % (sorted(uris), sorted(attendu["chunks"])))
            cites = chunks_cites(html)
            if not cites:
                problemes.append("aucun payload data-citation décodable")
            elif cites != set(attendu["chunks"]):
                problemes.append("chips %s au lieu de %s"
                                 % (sorted(cites), sorted(attendu["chunks"])))
            if cites - set(cles_chunks):
                problemes.append("chip(s) hors de la collection des chunks : %s"
                                 % ", ".join(sorted(cites - set(cles_chunks))))
            if "<p>Localisation : " not in html:
                problemes.append("ligne « Localisation » absente de la note")
        chips += poses
        if problemes:
            ecarts.append("%s : %s" % (attendu["cle"], " ; ".join(problemes)))
        else:
            verifies += 1
    return {"verifies": verifies, "chips": chips, "ecarts": ecarts}


def reparer_notes(args, group_id, cle_api, deja, chunks_par_assertion):
    """Reprise : un item déjà présent dont la note à chips manque la reçoit.

    Aucun item n'est recréé : la passe de reprise ne peut pas fabriquer de
    doublon. Renvoie le nombre de notes reposées.
    """
    index = notes_par_parent(group_id, cle_api)
    a_reparer = [(entree, item) for entree, item in deja
                 if not any('data-schema-version="9"' in n for n in index.get(item["key"], []))]
    reposees = 0
    for debut in range(0, len(a_reparer), TAILLE_LOT):
        tranche = [paire for paire in a_reparer[debut:debut + TAILLE_LOT]
                   if (chunks_par_assertion.get(paire[0]["assertion_key"]) or [])
                   and all(c.get("chunk_key") for c in chunks_par_assertion[paire[0]["assertion_key"]])]
        if not tranche:
            continue
        csl = lire_csl(group_id, [c["chunk_key"] for e, _ in tranche
                                 for c in chunks_par_assertion[e["assertion_key"]]], cle_api)
        gabarits = []
        for entree, item in tranche:
            _, _, html = chips_et_note(group_id, entree,
                                       chunks_par_assertion[entree["assertion_key"]], csl)
            gabarits.append({"itemType": "note", "note": html, "parentItem": item["key"],
                             "tags": [], "collections": []})
        poster_items(group_id, cle_api, gabarits, quoi="note")
        reposees += len(gabarits)
    return reposees


# --------------------------------------------------------------------------- #
# Sous-commandes
# --------------------------------------------------------------------------- #
def extraire(args):
    """Extraction : propositions d'assertions depuis les réponses LightRAG."""
    questions = [q.strip() for q in (args.questions or []) if q.strip()]
    if args.fichier_questions:
        with open(args.fichier_questions, encoding="utf-8") as fic:
            questions += [l.strip() for l in fic if l.strip() and not l.startswith("#")]
    if args.reponses:
        with open(args.reponses, encoding="utf-8") as fic:
            reponses = json.load(fic)
    else:
        if not questions:
            raise SystemExit("ERREUR : --questions ou --fichier-questions requis sans --reponses.")
        cle = cle_lightrag(args.rag_env)
        reponses = []
        for question in questions:
            reponse = interroger_lightrag(question, cle=cle, port=args.rag_port, mode=args.mode)
            reponses.append({"requete": question, "response": reponse.get("response"),
                             "references": reponse.get("references") or {}})
    propositions = propositions_depuis_reponses(reponses)
    assertions = ajouter_propositions(charger_cache(args.assertion_json), propositions)
    if not args.dry_run:
        ecrire_json(args.assertion_json, assertions)
    return {"reponses": len(reponses), "propositions": len(propositions),
            "trop_longues": sum(1 for p in propositions if p["trop_longue"]),
            "total": len(assertions)}


def enregistrer_notes(args, group_id, cle_api):
    """Chemin historique : notes autonomes des assertions du cache assertion.json."""
    assertions = charger_cache(args.assertion_json)
    registre = registre_chunks(args.chunk_json)
    cles_csl = sorted({k for a in assertions for k in a.get("chunk_keys") or []})
    csl = lire_csljson(group_id, cles_csl, cle_api)
    bilan = {"enregistrees": 0, "deja_present": 0, "rejetees": 0, "erreurs": []}
    for assertion in assertions:
        if assertion.get("assertion_key"):
            bilan["deja_present"] += 1
            continue
        if assertion.get("tri") == "rejetee":
            bilan["rejetees"] += 1
            continue
        if not longueur_valide(assertion.get("texte")):
            bilan["erreurs"].append("assertion trop longue (%d) : %s" % (
                len(normaliser(assertion.get("texte"))), assertion.get("assertion_id")))
            continue
        chunk_keys = [k for k in assertion.get("chunk_keys") or []]
        chips, entrees = chips_d_assertion(group_id, chunk_keys, registre, csl)
        html = note_html(assertion["texte"], chips, entrees)
        if args.dry_run:
            bilan["a_enregistrer"] = bilan.get("a_enregistrer", 0) + 1
            continue
        cle, relue = creer_note_assertion(group_id, args.assertions, cle_api, html)
        if chunks_cites(relue["data"].get("note") or "") != set(chunk_keys) & set(registre):
            bilan["erreurs"].append("chips de la note %s non conformes après dépôt" % cle)
            continue
        assertion.update(assertion_key=cle, statut="enregistree", tags=tags_de(relue))
        bilan["enregistrees"] += 1
    if not args.dry_run:
        ecrire_json(args.assertion_json, assertions)
    return bilan


def enregistrer_assertions(args, group_id, cle_api):
    """Registration des assertions depuis le JSON localisé : items + notes à chips.

    Le JSON semence (inscription_key = slug, citation, localisation, assertion)
    est joint au cache des chunks par assertion_keys. Chaque assertion devient
    un item « document » « Assertion N » de la collection, à la suite de la
    numérotation existante (série immuable), avec les créateurs/date/éditeur de
    son inscription et l'extra à trois lignes ; sa note enfant porte le registre
    CSL et les chips vers les chunks qui l'attestent. Le registre de la vague
    (`<assertions-json>.registre.json`, ou `--registre`) est écrit ou mis à jour
    au passage : une entrée par assertion (`assertion_id`, `item_key`, `titre`,
    `slug`, `chunk_keys`, `phrase_sha1`), la clé de jointure étant `assertion_id` ;
    une relance à contenu égal ne touche pas au fichier.

    Idempotence : couple (slug d'inscription, phrase normalisée aux espaces),
    relu dans l'extra des items de la collection AVANT toute écriture — une
    relance ne crée rien et le dit. Un item déjà là dont la note manque est
    réparé (note reposée), jamais dupliqué. Pré-validation du lot entier avant
    écriture : un fautif rejette le lot sans écriture partielle ; les écritures
    partent par lots de 50 au plus, chaque lot validé (inscriptions, CSL) avant
    son premier POST. Vérification par relecture API après création.
    """
    entrees = charger_assertions_localisees(args.assertions_json)
    chunks = lire_json(args.chunk_json, defaut=[]) or []
    chunks_par_assertion = associer_chunks(chunks)
    bilan: dict = journal_assertions()
    bilan["assertions_json"] = len(entrees)
    bilan["chunks_json"] = len(chunks_par_assertion)

    # -- 1. État de la collection : numérotation et table d'idempotence.
    items = balayer_collection(group_id, args.assertions, cle_api)
    connus = {}
    for item in items:
        if item["data"].get("itemType") == "note":
            continue
        signature = cle_idempotence_assertion(item)
        if signature:
            connus.setdefault(signature, item)
    bilan["collection"] = len(items)

    # -- 2. Pré-validation du lot entier : un fautif rejette le lot, aucune écriture.
    #       `--limite` borne la SÉLECTION (témoins) avant la table d'idempotence :
    #       les mêmes N assertions sont donc choisies à chaque passage, et une
    #       relance les retrouve toutes déjà présentes (0 créé).
    candidats = echantillon_reparti(entrees, args.limite) if args.limite else entrees
    lot, fautifs, deja = [], [], []
    for entree in candidats:
        signature = (normaliser(entree["inscription_key"]), normaliser(entree["assertion"]))
        if signature in connus:
            bilan["deja_present"] += 1
            deja.append((entree, connus[signature]))
            continue
        message = controler_entree(entree, chunks_par_assertion)
        if message:
            fautifs.append("%s : %s" % (entree["assertion_key"], message))
            continue
        lot.append(entree)
    if fautifs:
        bilan["erreurs"] = len(fautifs)
        bilan["messages"] = fautifs
        bilan["erreur"] = ("lot rejeté : %d assertion(s) fautive(s), rien n'a été créé"
                           % len(fautifs))
        return bilan
    bilan["a_creer"] = len(lot)
    bilan["notes_a_creer"] = len(lot)
    bilan["chips_a_poser"] = sum(len(chunks_par_assertion[e["assertion_key"]]) for e in lot)
    bilan["inscriptions"] = len({e["inscription_key"] for e in lot})
    if args.dry_run:
        bilan["registre"] = maj_registre(args, entrees, chunks_par_assertion, items)
        if not lot:
            bilan["message"] = ("second passage : aucune assertion créée, %d déjà présente(s)"
                                % bilan["deja_present"])
        return bilan
    if not lot and not deja:
        bilan["registre"] = maj_registre(args, entrees, chunks_par_assertion, items)
        bilan["message"] = "aucune assertion à traiter"
        return bilan

    # -- 3. Reprise : notes manquantes d'items déjà présents, sans création d'item.
    if deja:
        bilan["notes_reprises"] = reparer_notes(args, group_id, cle_api, deja,
                                                chunks_par_assertion)

    # -- 4. Écriture par lots de 50 au plus, numérotation à la suite.
    suivant = numero_suivant_assertions(items)
    crees = []
    for debut in range(0, len(lot), TAILLE_LOT):
        tranche = lot[debut:debut + TAILLE_LOT]
        attendus, suivant = ecrire_lot_assertions(args, group_id, cle_api, tranche,
                                                  suivant, chunks_par_assertion)
        crees.extend(attendus)
    bilan["crees"] = len(crees)
    bilan["notes_creees"] = len(crees)

    # -- 5. Vérification après création : relecture API, tout écart en erreur.
    if args.chunks:
        cles_chunks = {i["key"] for i in balayer_collection(group_id, args.chunks, cle_api)
                       if i["data"].get("itemType") != "note"}
    else:
        cles_chunks = {c["chunk_key"] for c in chunks if c.get("chunk_key")}
    if crees:
        controle = verifier_lot_assertions(group_id, cle_api, args.assertions, crees,
                                           cles_chunks, notes_par_parent(group_id, cle_api))
        bilan["verifies"] = controle["verifies"]
        bilan["chips_poses"] = controle["chips"]
        if controle["ecarts"]:
            bilan["erreurs"] += len(controle["ecarts"])
            bilan["ecarts"] = controle["ecarts"]
    if not lot:
        bilan["message"] = ("second passage : aucune assertion créée, %d déjà présente(s)"
                            % bilan["deja_present"])
    # -- 6. Registre de la vague : une entrée par assertion, jointe par assertion_id.
    bilan["registre"] = maj_registre(args, entrees, chunks_par_assertion, items, crees)
    if bilan["registre"].get("sans_item"):
        bilan["erreurs"] += 1
        bilan.setdefault("messages", []).append(
            "registre : %d assertion(s) sans item Zotero, jointure incomplète"
            % bilan["registre"]["sans_item"])
    return bilan


def fusionner(args, group_id, cle_api):
    """Fusion de deux assertions enregistrées (clés Zotero), reformulation fournie."""
    assertions = charger_cache(args.assertion_json)
    par_cle = {a.get("assertion_key"): a for a in assertions}
    a, b = par_cle.get(args.a), par_cle.get(args.b)
    if not a or not b:
        raise SystemExit("ERREUR : assertions %s / %s introuvables dans %s." % (args.a, args.b, args.assertion_json))
    fusionnee, raison = fusionner_assertions(a, b, args.texte)
    if fusionnee is None:
        return {"fusion": "refusee", "raison": raison}, assertions
    if args.dry_run:
        return {"fusion": "acceptee", "caracteres": len(fusionnee["texte"]),
                "chunk_keys": fusionnee["chunk_keys"]}, assertions
    registre = registre_chunks(args.chunk_json)
    csl = lire_csljson(group_id, fusionnee["chunk_keys"], cle_api)
    chips, entrees = chips_d_assertion(group_id, fusionnee["chunk_keys"], registre, csl)
    note_a = lire_item(group_id, args.a, cle_api)
    note_b = lire_item(group_id, args.b, cle_api)
    mettre_a_jour_note(group_id, cle_api, note_a, note_html(fusionnee["texte"], chips, entrees))
    poser_tag(group_id, cle_api, note_b, TAG_INUTILISEE, True)
    a.update(fusionnee)
    b.update(statut="fusionnee", fusionne_dans=args.a, tags=sorted(set(b.get("tags") or []) | {TAG_INUTILISEE}))
    ecrire_json(args.assertion_json, assertions)
    return {"fusion": "acceptee", "caracteres": len(fusionnee["texte"]),
            "chunk_keys": fusionnee["chunk_keys"]}, assertions


def evaluer(args, group_id, cle_api):
    """Evaluation : tags « non-sourcée » et « inutilisée » sur les notes d'assertion."""
    notes = notes_dune_collection(group_id, args.assertions, cle_api)
    cles_chunks = {i["key"] for i in balayer_collection(group_id, args.chunks, cle_api)
                   if i["data"].get("itemType") != "note"}
    cles_narratives = (cles_citees_par_notes(notes_dune_collection(group_id, args.narratives, cle_api))
                       if args.narratives else None)
    assertions = charger_cache(args.assertion_json)
    cache = {a.get("assertion_key"): a for a in assertions if a.get("assertion_key")}
    bilan = {"non_sourcees": [], "inutilisees": [], "retires": [], "inchanges": 0,
             "sans_narratives": cles_narratives is None}
    for note in notes:
        cles = chunks_cites(note["data"].get("note") or "")
        chunks_ok = cles & cles_chunks
        a = cache.get(note["key"])
        localisation = (a or {}).get("localisation") or {}
        non_sourcee = (not chunks_ok and localisation.get("effectuee")
                       and localisation.get("candidats", 0) == 0)
        inutilisee = cles_narratives is not None and not (cles & cles_narratives)
        tags = set(tags_de(note))
        cible = {TAG_NON_SOURCEE: non_sourcee, TAG_INUTILISEE: inutilisee}
        for tag, present in cible.items():
            if present == (tag in tags):
                bilan["inchanges"] += 1
                continue
            if present:
                bilan["non_sourcees" if tag == TAG_NON_SOURCEE else "inutilisees"].append(note["key"])
            else:
                bilan["retires"].append("%s:%s" % (note["key"], tag))
            if not args.dry_run:
                poser_tag(group_id, cle_api, note, tag, present)
        if a is not None:
            a["chunk_keys"] = sorted(chunks_ok)
            if not args.dry_run:
                relue = lire_item(group_id, note["key"], cle_api)
                if relue:
                    a["tags"] = tags_de(relue)
    if not args.dry_run:
        ecrire_json(args.assertion_json, assertions)
    return bilan


def main(argv=None):
    """Point d'entrée : sous-commandes extraction, registration, fusion, evaluation."""
    parseur = argparse.ArgumentParser(prog="assertion.py", description=__doc__.split("\n")[0])
    communs = argparse.ArgumentParser(add_help=False)
    communs.add_argument("--group", default=None, help="identifiant du groupe Zotero (défaut : $ZOTERO_GROUP_ID)")
    communs.add_argument("--api-key", default=None, help="clé API Zotero (défaut : $ZOTERO_API_KEY)")
    communs.add_argument("--assertions", default=None, help="clé de la collection « assertions » de la vague")
    communs.add_argument("--chunks", default=None,
                         help="clé de la collection « chunks » de la vague (évaluation)")
    communs.add_argument("--narratives", default=None, help="clé de la collection « Narratives » de la vague (évaluation)")
    communs.add_argument("--assertion-json", default="assertion.json", help="cache des assertions (défaut : ./assertion.json)")
    communs.add_argument("--chunk-json", default="chunk.json", help="cache des chunks (défaut : ./chunk.json)")
    communs.add_argument("--assertions-json", default=None,
                         help="JSON d'assertions localisées (slug, citation, localisation, assertion) — lecture seule")
    communs.add_argument("--limite", type=int, default=None,
                         help="borner la registration à N assertions (témoins), réparties sur les inscriptions")
    communs.add_argument("--dry-run", action="store_true", help="ne rien écrire (ni Zotero ni cache)")
    communs.add_argument("--json", action="store_true", help="sortie JSON pour l'agent")
    sous = parseur.add_subparsers(dest="commande", required=True)
    p_ex = sous.add_parser("extraction", help="proposer des assertions depuis LightRAG", parents=[communs])
    p_ex.add_argument("--questions", nargs="*", default=[], help="questions posées au corpus")
    p_ex.add_argument("--fichier-questions", default=None, help="fichier des questions (une par ligne)")
    p_ex.add_argument("--reponses", default=None, help="réponses LightRAG déjà sauvegardées (JSON), sans réseau")
    p_ex.add_argument("--mode", default="mix", help="mode de requête LightRAG (défaut : mix)")
    p_ex.add_argument("--rag-port", default=None, help="port de l'instance LightRAG (défaut : $LIGHTRAG_PORT ou 9621)")
    p_ex.add_argument("--rag-env", default=None, help=".env du RAG portant LIGHTRAG_API_KEY (facultatif)")
    p_reg = sous.add_parser("registration",
                            help="enregistrer les assertions du JSON localisé (items « Assertion N » + notes à chips)",
                            parents=[communs])
    p_reg.add_argument("--corpus", default=None,
                       help="clé de la collection du corpus final, portée au registre")
    p_reg.add_argument("--vague", type=int, default=None,
                       help="numéro de vague du registre (défaut : lu dans le nom du JSON)")
    p_reg.add_argument("--registre", default=None,
                       help="registre à écrire (défaut : <assertions-json sans .json>.registre.json)")
    p_fus = sous.add_parser("fusion", help="fusionner deux assertions (--a, --b, --texte)", parents=[communs])
    p_fus.add_argument("--a", required=True, help="clé Zotero de l'assertion conservée")
    p_fus.add_argument("--b", required=True, help="clé Zotero de l'assertion absorbée")
    p_fus.add_argument("--texte", required=True, help="reformulation fusionnée (300 caractères au plus)")
    p_eval = sous.add_parser("evaluation", help="poser « non-sourcée » et « inutilisée »", parents=[communs])
    args = parseur.parse_args(argv)

    if args.commande == "extraction":
        bilan = extraire(args)
        print(json.dumps(bilan, ensure_ascii=False, indent=2) if args.json else bilan)
        return 0
    group_id, cle_api = lire_group_id(args.group), lire_cle_api(args.api_key)
    if not group_id or not cle_api or not args.assertions:
        print("Groupe, clé API et --assertions requis.", file=sys.stderr)
        return 2
    if args.commande == "evaluation" and not args.chunks:
        print("--chunks requis pour l'évaluation.", file=sys.stderr)
        return 2
    if args.commande == "registration" and args.assertions_json:
        for chemin in (args.assertions_json, args.chunk_json):
            if not os.path.isfile(chemin):
                print("Fichier introuvable : %s" % chemin, file=sys.stderr)
                return 2
    try:
        if args.commande == "registration":
            bilan = (enregistrer_assertions(args, group_id, cle_api) if args.assertions_json
                     else enregistrer_notes(args, group_id, cle_api))
        elif args.commande == "fusion":
            bilan, _ = fusionner(args, group_id, cle_api)
        else:
            bilan = evaluer(args, group_id, cle_api)
    except ErreurControle as err:
        print("Échec de contrôle : %s" % err, file=sys.stderr)
        return 1
    except ErreurZotero as err:
        print("Erreur API : %s" % err, file=sys.stderr)
        return 1
    code = 0 if not bilan.get("erreurs") and bilan.get("fusion") != "refusee" else 1
    print(json.dumps(bilan, ensure_ascii=False, indent=2) if args.json else bilan)
    return code


if __name__ == "__main__":
    sys.exit(main())
