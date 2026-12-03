#!/usr/bin/env python3
"""assertion.py : assertions d'une vague (Narragora) — extraction, registration,
fusion, evaluation.

Une assertion est un mini-énoncé de SEUIL_LONGUEUR = 300 caractères au plus,
embarquant des chips de citation Zotero qui citent des chunks (clé Zotero du
chunk, jamais l'inscription : « sans chunk, pas d'assertion sourcée »). Elle vit
dans Zotero comme note autonome de la collection « assertions » de la vague :
le texte de l'assertion, puis ses chips, sous une racine
<div data-schema-version="9" data-citation-items="…"> porteuse du registre CSL
des chunks cités. Une assertion peut être portée par plusieurs chunks, un chunk
peut appuyer plusieurs assertions (plusieurs-à-plusieurs).

L'extraction propose des assertions en vrac : LightRAG (corpus final ingéré)
répond aux questions de la vague, chaque phrase de réponse est une assertion
candidate ; l'humain trie après coup (tri « rejetee » dans le cache ou
suppression d'items Zotero), aucune validation préalable. Zotero fait foi en cas
d'écart : assertion.json n'est qu'un cache.

Tags Zotero natifs sur la note (jamais des notes JSON), posés par `evaluation` :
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
deux assertions d'origine ; dans Zotero, la note conservée est réécrite
(chips de l'union), l'absorbée reçoit « inutilisée ».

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
  python3 assertion.py registration --group <id> --assertions <clé> [--narratives <clé>]
  python3 assertion.py fusion --a <clé> --b <clé> --texte "<reformulation>" --group <id> --assertions <clé>
  python3 assertion.py evaluation --group <id> --assertions <clé> [--narratives <clé>]
Groupe : --group ou $ZOTERO_GROUP_ID ; clé API : --api-key ou $ZOTERO_API_KEY.
LightRAG : $LIGHTRAG_PORT (défaut 9621), $LIGHTRAG_API_KEY (sinon .env du RAG).
Codes de sortie : 0 réussite, 1 échec, 2 erreur d'usage.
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
    ErreurZotero, RE_DATA_CITATION, balayer_collection, cles_citees_par_notes,
    chip_html, ecrire_item, ecrire_json, encoder_payload, json_api, lire_cle_api,
    lire_csljson, lire_group_id, lire_item, lire_json, notes_dune_collection,
    normaliser, poser_tag, rendu_chip, tags_de, uri_item,
)

SEUIL_LONGUEUR = 300
TAG_NON_SOURCEE = "non-sourcée"
TAG_INUTILISEE = "inutilisée"
COLLECTION_DEFAUT = "assertions"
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
    from chunk import cle_depuis_payload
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


def enregistrer(args, group_id, cle_api):
    """Registration : notes Zotero des assertions du cache non encore enregistrées."""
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
    p_reg = sous.add_parser("registration", help="enregistrer les assertions dans la collection « assertions »", parents=[communs])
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
    try:
        if args.commande == "registration":
            bilan = enregistrer(args, group_id, cle_api)
        elif args.commande == "fusion":
            bilan, _ = fusionner(args, group_id, cle_api)
        else:
            bilan = evaluer(args, group_id, cle_api)
    except ErreurZotero as err:
        print("Erreur API : %s" % err, file=sys.stderr)
        return 1
    code = 0 if not bilan.get("erreurs") and bilan.get("fusion") != "refusee" else 1
    print(json.dumps(bilan, ensure_ascii=False, indent=2) if args.json else bilan)
    return code


if __name__ == "__main__":
    sys.exit(main())
