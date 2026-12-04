#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Vérificateur de la chaîne de citation d'une vague Narragora (lecture seule).

Chaîne contrôlée, quatre étages et trois liens (doctrine §1) :

    Assertion  --chip de sa note enfant-->  Chunk  --dc:relation-->  Inscription
    (collection --assertions)               (--chunks)               (--corpus)

Cinq contrôles, sur la totalité des objets de la vague :

  1. chaque entrée du JSON d'assertions a son item « Assertion N », itemType
     `document`, `extra` aux trois lignes exactes (Type Narragora / Assertion
     Narragora / Inscription) ;
  2. chaque item Assertion a une note enfant unique, à racine
     `data-schema-version="9"` et registre `data-citation-items`, dont chaque
     chip (`class="citation"`) pointe un item de la collection Chunks et dont
     le registre décrit exactement les URIs citées ;
  3. chaque item Chunk porte un `dc:relation` vers une inscription du corpus
     (`--corpus`) et cette inscription porte la relation inverse ;
  4. ni chunk orphelin, ni assertion sans chunk, ni doublon (titres, couples
     slug + phrase, citations identiques) ; avec `--registre`, les chunks
     déclarés par l'entrée et ceux cités par les chips concordent ;
  5. le verbatim du chunk (« Citation Narragora : ») est identique à la
     citation du JSON, blancs normalisés (seule tolérance).

Jointure JSON <-> item. Sans `--registre`, elle se fait par CONTENU : couple
(slug d'inscription, phrase d'assertion normalisée aux espaces). Avec
`--registre`, elle se fait par `assertion_id` (le titre « Assertion N » n'est
alors qu'un affichage) : chaque entrée porte `assertion_id`, `item_key`,
`titre`, `slug`, `chunk_keys`, `phrase_sha1`. Le registre est le cache de la
vague ; il est facultatif, et son absence ne change pas la jointure par
contenu.

Entrées. Les items sont lus soit d'un instantané hors ligne (`--snapshot`),
soit de l'API Zotero (pagination `limit=100` puis `start`, total vérifié :
aucune conclusion n'est tirée d'une lecture bornée). Les caches
(`--assertions-json`, `--chunk-json`) sont lus tels quels ; rien n'est écrit.

Usage :

  python3 verifier-chaine-citations.py --group <id> \\
      --assertions <clé-collection> --chunks <clé-collection> --corpus <clé-collection> \\
      --assertions-json assertions_vague1.json --chunk-json chunk_vague1.json \\
      [--registre assertions_vague1.registre.json] [--json]

  # rejeu hors ligne, sans réseau
  python3 verifier-chaine-citations.py --snapshot snapshot_zotero.json \\
      --assertions <clé> --chunks <clé> --corpus <clé> \\
      --assertions-json assertions_vague1.json --chunk-json chunk_vague1.json \\
      --registre assertions_vague1.registre.json

  # contrôle du vérificateur lui-même (témoin sain + témoins altérés)
  python3 verifier-chaine-citations.py --selftest

Groupe : `--group` ou `$ZOTERO_GROUP_ID`. Clé API : `--api-key` ou
`$ZOTERO_API_KEY` ; aucune clé n'est écrite ni affichée. Aucun chemin
d'enquête, aucune clé de collection n'est en dur : tout passe par les options.

Codes de sortie : 0 chaîne conforme, 1 faute détectée, 2 erreur d'usage.
Avec `--selftest` : 0 si le vérificateur discrimine correctement (témoin sain
accepté, chaque témoin altéré signalé), 1 sinon.
"""
import argparse
import copy
import html
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict

API_BASE = "https://api.zotero.org"
TAILLE_PAGE = 100
TYPE_NARRAGORA = "Document (thsna:Document)"
LABELS_ASSERTION = ["Type Narragora", "Assertion Narragora", "Inscription"]
LABELS_CHUNK = ["Type Narragora", "Citation Narragora"]

SPAN_RE = re.compile(r'<span[^>]*class="citation"[^>]*>', re.I)
ATTR_RE = re.compile(r'data-(citation|citation-items)="([^"]*)"', re.I)
ROOT_RE = re.compile(r'<div[^>]*data-schema-version="9"[^>]*>', re.I)
URI_RE = re.compile(r"^https?://zotero\.org/(?:groups/(\d+)/|users/\d+/)?items/([A-Z0-9]{8})/?$")
TITRE_ASSERTION_RE = re.compile(r"^Assertion (\d+)$")
TITRE_CHUNK_RE = re.compile(r"^Chunk (\d+)$")


class ErreurUsage(Exception):
    """Erreur d'usage ou de lecture : code de sortie 2."""


# ---------------------------------------------------------------- utilitaires
def norm_ws(texte):
    """Blancs normalisés : toute suite d'espaces Unicode (insécables inclus) -> un espace."""
    return " ".join((texte or "").split())


def extra_lines(extra, labels):
    """Découpe un `extra` en {label: valeur}, la valeur allant jusqu'au label suivant.

    Les valeurs peuvent contenir des retours à la ligne (verbatim multi-paragraphes).
    """
    extra = extra or ""
    motif = re.compile(r"(?m)^(%s) ?: ?" % "|".join(re.escape(l) for l in labels))
    marques = [(m.start(), m.end(), m.group(1)) for m in motif.finditer(extra)]
    sortie = {}
    for i, (debut, fin, label) in enumerate(marques):
        arret = marques[i + 1][0] if i + 1 < len(marques) else len(extra)
        sortie[label] = extra[fin:arret].rstrip("\n")
    return sortie


def as_list(valeur):
    if valeur is None:
        return []
    return list(valeur) if isinstance(valeur, list) else [valeur]


def uri_key(uri):
    if not isinstance(uri, str):
        return None
    m = URI_RE.match(uri.strip())
    return m.group(2) if m else None


def uri_group(uri):
    m = URI_RE.match((uri or "").strip())
    return m.group(1) if m else None


def decode_attr(brut):
    valeur = html.unescape(brut)
    encode = "%" in valeur
    try:
        return json.loads(urllib.parse.unquote(valeur)), encode, None
    except Exception as err:  # noqa: BLE001
        return None, encode, "%s: %s" % (type(err).__name__, err)


def parse_note(note_html):
    note_html = note_html or ""
    chips, registre = [], None
    for balise in SPAN_RE.findall(note_html):
        m = ATTR_RE.search(balise)
        if m and m.group(1) == "citation":
            chips.append(m.group(2))
    racines = ROOT_RE.findall(note_html)
    for balise in racines:
        m = ATTR_RE.search(balise)
        if m and m.group(1) == "citation-items":
            registre = m.group(2)
            break
    return {"chips": chips, "registre": registre, "racine": bool(racines)}


def identifiant_entree(entree, rang):
    """Identifiant de jointure d'une entrée du JSON : assertion_id, sinon le rang."""
    propre = (entree.get("assertion_key") or "").strip()
    if re.match(r"^assertion-\d+$", propre):
        return propre
    return "assertion-%04d" % rang


# ---------------------------------------------------------------- lecture
def appeler_api(chemin, cle_api, timeout=90, essais=4):
    """GET paginé sur l'API Zotero ; renvoie (page, en-têtes)."""
    url = API_BASE + chemin
    dernier = None
    for tentative in range(essais):
        requete = urllib.request.Request(url, headers={
            "Zotero-API-Key": cle_api, "Zotero-API-Version": "3",
            "Accept": "application/json"})
        try:
            with urllib.request.urlopen(requete, timeout=timeout) as reponse:
                return json.loads(reponse.read().decode("utf-8")), dict(reponse.headers)
        except urllib.error.HTTPError as err:
            dernier = "HTTP %s sur %s" % (err.code, chemin)
            if err.code == 429 and tentative + 1 < essais:
                import time
                time.sleep(min(30, int(err.headers.get("Retry-After") or 5)))
                continue
            raise ErreurUsage(dernier) from err
        except urllib.error.URLError as err:
            dernier = "réseau : %s" % err.reason
            raise ErreurUsage(dernier) from err
    raise ErreurUsage(dernier or "échec de lecture")


def balayer_bibliotheque(group_id, cle_api):
    """Tous les items du groupe, paginés ; le total annoncé est vérifié."""
    items, debut, total = [], 0, None
    while True:
        page, entetes = appeler_api(
            "/groups/%s/items?limit=%d&start=%d" % (group_id, TAILLE_PAGE, debut), cle_api)
        if not isinstance(page, list):
            raise ErreurUsage("réponse inattendue de l'API (page non-liste)")
        annonce = entetes.get("Total-Results") or entetes.get("total-results")
        if annonce is not None:
            total = int(annonce)
        items.extend(page)
        if len(page) < TAILLE_PAGE:
            break
        debut += TAILLE_PAGE
    if total is not None and len(items) != total:
        raise ErreurUsage(
            "lecture bornée : %d items lus pour %d annoncés ; aucune conclusion n'est tirée"
            % (len(items), total))
    return items


def charger_json(chemin, quoi):
    if not chemin or not os.path.isfile(chemin):
        raise ErreurUsage("%s introuvable : %s" % (quoi, chemin))
    try:
        with open(chemin, encoding="utf-8") as fic:
            return json.load(fic)
    except (OSError, ValueError) as err:
        raise ErreurUsage("%s illisible (%s) : %s" % (quoi, err, chemin)) from err


def lire_assertions(chemin):
    contenu = charger_json(chemin, "JSON d'assertions")
    if isinstance(contenu, dict):
        liste = next((contenu[cle] for cle in ("assertions", "entrees", "items")
                      if isinstance(contenu.get(cle), list)), None)
        contenu = liste if liste is not None else [contenu]
    if not isinstance(contenu, list) or not contenu:
        raise ErreurUsage("aucune assertion lisible dans %s" % chemin)
    return contenu


def lire_chunks(chemin):
    contenu = charger_json(chemin, "cache des chunks")
    if isinstance(contenu, dict):
        contenu = next((contenu[cle] for cle in ("chunks", "items") if isinstance(contenu.get(cle), list)), [])
    if not isinstance(contenu, list):
        raise ErreurUsage("cache des chunks illisible : %s" % chemin)
    return contenu


def lire_registre(chemin):
    contenu = charger_json(chemin, "registre")
    liste = contenu.get("assertions") if isinstance(contenu, dict) else contenu
    if not isinstance(liste, list):
        raise ErreurUsage("registre illisible : %s" % chemin)
    return liste


# ---------------------------------------------------------------- chaîne
class Chaine:
    """État contrôlé : items de la bibliothèque, caches, registre facultatif."""

    def __init__(self, items, gid, collections, assertions, chunks, registre=None):
        self.gid = gid
        self.collections = collections
        self.items = items
        self.bykey = {it["key"]: it for it in items}
        self.kids = defaultdict(list)
        for it in items:
            parent = it["data"].get("parentItem")
            if parent:
                self.kids[parent].append(it)
        self.ec_items = [it for it in items
                         if collections["corpus"] in (it["data"].get("collections") or [])]
        self.cta_items = [it for it in items
                          if collections["chunks"] in (it["data"].get("collections") or [])]
        self.mt_items = [it for it in items
                         if collections["assertions"] in (it["data"].get("collections") or [])]
        self.ec_keys = {it["key"] for it in self.ec_items}
        self.ec_inscriptions = {it["key"] for it in self.ec_items
                                if it["data"].get("itemType") != "note"}
        self.cta_keys = {it["key"] for it in self.cta_items}
        self.mt_keys = {it["key"] for it in self.mt_items}
        self.A = assertions
        self.C = chunks
        self.R = registre
        self.chunk_json = {c.get("chunk_key"): c for c in chunks if c.get("chunk_key")}
        self.cites = {}          # item Assertion -> {clés de chunks citées}
        self.entry_of = {}       # item Assertion -> entrée JSON
        self.item_of_entry = {}  # entrée JSON (id()) -> item Assertion
        self.entry_rank = {id(e): i for i, e in enumerate(assertions, start=1)}
        self.entree_id = {}      # id(entrée) -> assertion_id
        self.reg_by_id = {}
        self.fautes = []
        self.comptes = Counter()
        self.remarques = []
        self._apparie()

    def _apparie(self):
        """Jointure JSON <-> item : par assertion_id si registre, sinon par contenu."""
        self.entree_id = {id(e): identifiant_entree(e, i)
                          for i, e in enumerate(self.A, start=1)}
        if self.R is not None:
            self.reg_by_id = {r.get("assertion_id"): r for r in self.R}
            if len(self.reg_by_id) != len(self.R):
                self.faute(1, "REGISTRE_DOUBLON_ID", "registre", "-",
                           "plusieurs entrées du registre portent le même assertion_id")
            for i, entree in enumerate(self.A, start=1):
                aide = self.entree_id[id(entree)]
                reg = self.reg_by_id.get(aide)
                if not reg:
                    continue
                item = self.bykey.get(reg.get("item_key"))
                if item is None:
                    continue
                self.entry_of[item["key"]] = entree
                self.item_of_entry[id(entree)] = item
            return
        index = {}
        for entree in self.A:
            cle = (norm_ws(entree.get("inscription_key")), norm_ws(entree.get("assertion")
                                                                   or entree.get("texte")))
            index.setdefault(cle, entree)
        for item in self.mt_items:
            lignes = extra_lines(item["data"].get("extra"), LABELS_ASSERTION)
            cle = (norm_ws(lignes.get("Inscription", "")),
                   norm_ws(lignes.get("Assertion Narragora", "")))
            entree = index.get(cle)
            if entree is not None and item["key"] not in self.entry_of:
                self.entry_of[item["key"]] = entree
                self.item_of_entry.setdefault(id(entree), item)

    def faute(self, controle, code, cle_item, assertion, motif, detail=""):
        self.fautes.append({"controle": controle, "code": code, "cle_item": cle_item,
                            "assertion": assertion, "motif": motif, "detail": detail})

    def phrase(self, entree):
        return norm_ws(entree.get("assertion") or entree.get("texte") or "")

    def citation(self, entree):
        return norm_ws(entree.get("citation") or "")

    # ------------------------------------------------------------ contrôle 1
    def controle1(self):
        """Item « Assertion N » par entrée du JSON, itemType document, extra à trois lignes."""
        ctrl = 1
        self.comptes["json_assertions"] = len(self.A)
        self.comptes["items_assertion"] = len(self.mt_items)
        if len(self.mt_items) != len(self.A):
            self.faute(ctrl, "COMPTE_ITEMS", "collection %s" % self.collections["assertions"], "-",
                       "le nombre d'items Assertion diffère du JSON",
                       "%d items pour %d entrées JSON" % (len(self.mt_items), len(self.A)))
        numeros = []
        for item in self.mt_items:
            titre = item["data"].get("title") or ""
            m = TITRE_ASSERTION_RE.match(titre)
            if m:
                numeros.append(int(m.group(1)))
            else:
                self.faute(ctrl, "TITRE_HORS_SERIE", item["key"], norm_ws(titre),
                           "titre hors de la série « Assertion N »", "titre=%r" % titre)
        for numero, compte in Counter(numeros).items():
            if compte > 1:
                self.faute(ctrl, "TITRE_DOUBLON", "Assertion %d" % numero, "Assertion %d" % numero,
                           "plusieurs items portent le même titre",
                           ", ".join(it["key"] for it in self.mt_items
                                     if it["data"].get("title") == "Assertion %d" % numero))
        trous = [n for n in range(1, len(self.A) + 1) if n not in set(numeros)]
        if trous:
            self.faute(ctrl, "SERIE_INCOMPLETE", "collection %s" % self.collections["assertions"], "-",
                       "numéros manquants dans la série Assertion N",
                       ", ".join(map(str, trous[:20])) + (" …" if len(trous) > 20 else ""))

        decales, exemples = 0, []
        for i, entree in enumerate(self.A, start=1):
            ident = self.entree_id[id(entree)]
            item = self.item_of_entry.get(id(entree))
            if self.R is not None:
                reg = self.reg_by_id.get(ident)
                if reg is None:
                    self.faute(ctrl, "REGISTRE_ENTREE_MANQUANTE", ident, self.phrase(entree),
                               "aucune entrée du registre pour cette assertion",
                               "slug=%r" % entree.get("inscription_key"))
                    continue
                if not item:
                    self.faute(ctrl, "ASSERTION_MANQUANTE", reg.get("item_key") or ident,
                               self.phrase(entree),
                               "l'item_key du registre n'est pas un item de la collection Assertions",
                               "item_key=%r" % reg.get("item_key"))
                    continue
                if reg.get("phrase_sha1"):
                    import hashlib
                    attendu = hashlib.sha1(self.phrase(entree).encode("utf-8")).hexdigest()[:12]
                    if reg["phrase_sha1"] != attendu:
                        self.faute(ctrl, "REGISTRE_PHRASE_DIVERGENTE", item["key"], self.phrase(entree),
                                   "phrase_sha1 du registre différent de la phrase du JSON",
                                   "registre=%s calculé=%s" % (reg["phrase_sha1"], attendu))
            else:
                if item is None:
                    self.faute(ctrl, "ASSERTION_MANQUANTE", "assertions#%d" % i, self.phrase(entree),
                               "aucun item Assertion ne porte cette phrase avec ce slug",
                               "slug attendu=%r" % entree.get("inscription_key"))
                    continue
            donnees = item["data"]
            if donnees.get("itemType") != "document":
                self.faute(ctrl, "TYPE_ITEM", item["key"], self.phrase(entree),
                           "itemType incorrect",
                           "attendu document, trouvé %s" % donnees.get("itemType"))
            lignes = extra_lines(donnees.get("extra"), LABELS_ASSERTION)
            for label, attendu, code in (
                    ("Type Narragora", TYPE_NARRAGORA, "ASSERTION_TYPE_EXTRA"),
                    ("Assertion Narragora", self.phrase(entree), "ASSERTION_PHRASE_EXTRA"),
                    ("Inscription", (entree.get("inscription_key") or "").strip(),
                     "ASSERTION_INSCRIPTION_EXTRA")):
                trouve = lignes.get(label)
                if trouve is None:
                    self.faute(ctrl, code, item["key"], self.phrase(entree),
                               "ligne « %s : » absente du champ extra" % label,
                               "extra=%r" % str(donnees.get("extra"))[:200])
                elif norm_ws(trouve) != norm_ws(attendu):
                    self.faute(ctrl, code, item["key"], self.phrase(entree),
                               "ligne « %s : » divergente" % label,
                               "attendu=%r | trouvé=%r" % (attendu, trouve))
            m = TITRE_ASSERTION_RE.match(donnees.get("title") or "")
            if m and int(m.group(1)) != i:
                decales += 1
                if len(exemples) < 5:
                    exemples.append("%s = entrée JSON %d" % (donnees.get("title"), i))
            self.comptes["c1_entrees_appariees"] += 1
            self.comptes["c1_conformes"] += 1

        if decales:
            self.remarques.append(
                "%d entrées du JSON ne portent pas le rang de leur titre « Assertion N » (ex. %s) : "
                "l'ordre du cache diffère de la série des titres, sans conséquence sur la chaîne "
                "(jointure par contenu ou par assertion_id)." % (decales, ", ".join(exemples)))
        for item in self.mt_items:
            if item["key"] not in self.entry_of:
                lignes = extra_lines(item["data"].get("extra"), LABELS_ASSERTION)
                self.faute(ctrl, "ASSERTION_HORS_JSON", item["key"],
                           norm_ws(lignes.get("Assertion Narragora", "")),
                           "item Assertion sans entrée correspondante dans le JSON",
                           "titre=%r slug=%r" % (item["data"].get("title"),
                                                 lignes.get("Inscription")))

    # ------------------------------------------------------------ contrôle 2
    def verifier_chips(self, item, entree, rapport=True):
        """Note enfant unique, chip vers un chunk de la collection, registre cohérent."""
        ctrl = 2
        texte = self.phrase(entree) if entree else norm_ws(item["data"].get("title"))
        cle = item["key"]
        notes = [k for k in self.kids.get(cle, []) if k["data"].get("itemType") == "note"]
        cites, ok = set(), True

        def bad(code, motif, detail=""):
            nonlocal ok
            ok = False
            if rapport:
                self.faute(ctrl, code, cle, texte, motif, detail)

        if not notes:
            bad("NOTE_MANQUANTE", "aucune note enfant sur l'item Assertion")
            return cites, ok
        if len(notes) > 1:
            bad("NOTE_MULTIPLE", "plusieurs notes enfants sur l'item Assertion",
                "clés : " + ", ".join(n["key"] for n in notes))
        porteuses = []
        for note in notes:
            p = parse_note(note["data"].get("note"))
            if p["chips"] or p["registre"]:
                porteuses.append((note, p))
        if not porteuses:
            bad("CHIP_ABSENT", "aucune note enfant ne porte de chip de citation")
            return cites, ok
        if len(porteuses) > 1:
            bad("NOTE_MULTIPLE", "plusieurs notes enfants portent des chips",
                "clés : " + ", ".join(n["key"] for n, _ in porteuses))
        note, p = porteuses[0]
        if not p["racine"]:
            bad("NOTE_SANS_RACINE", "note à chips sans racine data-schema-version=9", note["key"])

        uris_span = []
        for brut in p["chips"]:
            obj, encode, err = decode_attr(brut)
            if err:
                bad("CHIP_PAYLOAD_INVALIDE", "payload de chip illisible", "%s | %s" % (err, brut[:80]))
                continue
            if not encode:
                bad("CHIP_NON_ENCODE", "payload de chip non URL-encodé", brut[:80])
            if not isinstance(obj, dict) or not isinstance(obj.get("citationItems"), list) \
                    or not obj["citationItems"]:
                bad("CHIP_PAYLOAD_INVALIDE", "payload sans citationItems", brut[:80])
                continue
            for ci in obj["citationItems"]:
                uris = ci.get("uris") or ([ci["uri"]] if ci.get("uri") else [])
                if not uris:
                    bad("CHIP_PAYLOAD_INVALIDE", "citationItem sans uris",
                        json.dumps(ci, ensure_ascii=False)[:120])
                    continue
                for uri in uris:
                    uris_span.append(uri)
                    k = uri_key(uri)
                    groupe = uri_group(uri)
                    if groupe is not None and self.gid and groupe != str(self.gid):
                        bad("CHIP_MAUVAIS_GROUPE", "URI de chip sur un autre groupe", uri)
                    if k is None:
                        bad("CHIP_URI_INVALIDE", "URI de chip de forme inattendue", uri)
                        continue
                    if k in self.mt_keys:
                        bad("CHIP_NON_CHUNK", "le chip de l'assertion pointe une Assertion", uri)
                        continue
                    if k in self.ec_keys:
                        bad("CHIP_NON_CHUNK", "le chip de l'assertion pointe une Inscription", uri)
                        continue
                    if k not in self.cta_keys:
                        bad("CHIP_HORS_COLLECTION",
                            "le chip pointe un item absent de la collection Chunks", uri)
                        continue
                    cites.add(k)
                locator, label = ci.get("locator"), ci.get("label")
                if bool(locator) != bool(label):
                    bad("CHIP_LOCATOR_SANS_LABEL" if locator else "CHIP_LABEL_SANS_LOCATOR",
                        "locator et label dissociés",
                        "locator=%r label=%r" % (locator, label))

        if p["registre"] is None:
            bad("REGISTRE_MANQUANT", "racine sans attribut data-citation-items")
        else:
            registre, _encode, err = decode_attr(p["registre"])
            if err or not isinstance(registre, list):
                bad("REGISTRE_DIVERGENT", "registre data-citation-items illisible",
                    "%s | %s" % (err, str(p["registre"])[:80]))
            else:
                uris_reg, sans_itemdata, mal_formes = [], [], []
                for e in registre:
                    if not isinstance(e, dict):
                        mal_formes.append(repr(e)[:40])
                        continue
                    us = e.get("uris") or []
                    if not isinstance(us, list) or len(us) != 1:
                        mal_formes.append(json.dumps(e, ensure_ascii=False)[:80])
                    uris_reg.extend(as_list(us))
                    if not e.get("itemData"):
                        sans_itemdata.append(us[0] if us else "?")
                set_span, set_reg = set(uris_span), set(uris_reg)
                if set_span - set_reg:
                    bad("REGISTRE_MANQUANT", "URI citée absente du registre",
                        ", ".join(sorted(set_span - set_reg)))
                if set_reg - set_span:
                    bad("REGISTRE_ORPHELIN", "entrée de registre non citée par un chip",
                        ", ".join(sorted(set_reg - set_span)))
                if sans_itemdata:
                    bad("REGISTRE_ITEMDATA_ABSENT", "entrée de registre sans itemData",
                        ", ".join(sans_itemdata))
                if mal_formes:
                    bad("REGISTRE_DIVERGENT", "entrée de registre mal formée (uris unique attendu)",
                        "; ".join(mal_formes[:3]))
                doublons = [u for u, n in Counter(uris_reg).items() if n > 1]
                if doublons:
                    bad("REGISTRE_DIVERGENT", "URI présente plusieurs fois au registre",
                        ", ".join(doublons))
                for e in registre:
                    us = e.get("uris") or []
                    if len(us) == 1:
                        k = uri_key(us[0])
                        if k and k in self.bykey:
                            cible = self.bykey[k]["data"]
                            idata = e.get("itemData") or {}
                            if cible.get("title") and idata.get("title") \
                                    and idata["title"] != cible["title"]:
                                bad("REGISTRE_DIVERGENT",
                                    "itemData du registre ne décrit pas l'item cité",
                                    "%s : titre registre=%r titre item=%r"
                                    % (us[0], idata["title"], cible["title"]))
        return cites, ok

    def controle2(self):
        for item in self.mt_items:
            entree = self.entry_of.get(item["key"])
            if entree is None:
                lignes = extra_lines(item["data"].get("extra"), LABELS_ASSERTION)
                entree = {"assertion": lignes.get("Assertion Narragora", ""),
                          "inscription_key": lignes.get("Inscription", "")}
            cites, ok = self.verifier_chips(item, entree)
            self.cites[item["key"]] = cites
            if ok and cites:
                self.comptes["c2_conformes"] += 1

    # ------------------------------------------------------------ contrôle 3
    def verifier_chunk_relation(self, item, rapport=True):
        """dc:relation unique vers une inscription du corpus, relation inverse posée."""
        ctrl = 3
        cle, titre = item["key"], item["data"].get("title")
        rels = as_list((item["data"].get("relations") or {}).get("dc:relation"))
        ok = True

        def bad(code, motif, detail=""):
            nonlocal ok
            ok = False
            if rapport:
                self.faute(ctrl, code, cle, titre, motif, detail)

        if not rels:
            bad("REL_MANQUANTE", "chunk sans dc:relation")
            return ok
        if len(rels) > 1:
            bad("REL_MULTIPLE", "chunk lié à plusieurs inscriptions", ", ".join(rels))
        for uri in rels:
            k = uri_key(uri)
            if k is None:
                bad("REL_URI_INVALIDE", "dc:relation de forme inattendue", uri)
                continue
            if k in self.cta_keys or k in self.mt_keys:
                bad("REL_CIBLE_NON_INSCRIPTION", "dc:relation pointe un chunk ou une assertion", uri)
                continue
            if k not in self.ec_keys:
                bad("REL_CIBLE_HORS_CORPUS",
                    "dc:relation ne pointe pas un item du corpus final", uri)
                continue
            if k not in self.ec_inscriptions:
                bad("REL_CIBLE_NON_INSCRIPTION",
                    "dc:relation pointe un item non-inscription du corpus final", uri)
                continue
            inverse = [uri_key(x) for x in
                       as_list((self.bykey[k]["data"].get("relations") or {}).get("dc:relation"))]
            if cle not in inverse:
                bad("REL_INVERSE_MANQUANTE", "la relation inverse manque sur l'inscription",
                    "inscription %s ne cite pas %s" % (k, cle))
        cache = self.chunk_json.get(cle)
        cibles = [uri_key(u) for u in rels]
        if cache and cibles and cibles[0]:
            k = cibles[0]
            if cache.get("inscription_key_zotero") and k != cache["inscription_key_zotero"]:
                bad("REL_CIBLE_DIVERGENTE", "inscription liée différente de celle du cache",
                    "cache=%s relation=%s" % (cache["inscription_key_zotero"], k))
            if k in self.bykey and cache.get("inscription_titre"):
                titre_cible = self.bykey[k]["data"].get("title")
                if titre_cible and norm_ws(titre_cible) != norm_ws(cache["inscription_titre"]):
                    bad("REL_CIBLE_DIVERGENTE", "titre de l'inscription liée différent du cache",
                        "cache=%r réel=%r" % (cache["inscription_titre"], titre_cible))
        return ok

    def controle3(self):
        self.comptes["items_chunk"] = len(self.cta_items)
        if len(self.cta_items) != len(self.C):
            self.faute(3, "COMPTE_ITEMS", "collection %s" % self.collections["chunks"], "-",
                       "le nombre d'items Chunk diffère du cache",
                       "%d items pour %d chunks au cache" % (len(self.cta_items), len(self.C)))
        for item in self.cta_items:
            if self.verifier_chunk_relation(item):
                self.comptes["c3_conformes"] += 1
        for akey, cks in self.cites.items():
            entree = self.entry_of.get(akey)
            if not entree:
                continue
            for ck in cks:
                cache = self.chunk_json.get(ck)
                if cache and cache.get("inscription_key") \
                        and norm_ws(cache["inscription_key"]) \
                        != norm_ws(entree.get("inscription_key")):
                    self.faute(3, "CHUNK_AUTRE_INSCRIPTION", ck, self.phrase(entree),
                               "le chunk cité relève d'une autre inscription que celle de l'assertion",
                               "chunk=%r assertion=%r" % (cache["inscription_key"],
                                                          entree.get("inscription_key")))

    # ------------------------------------------------------------ contrôle 4
    def controle4(self):
        """Ni orphelin, ni assertion sans chunk, ni doublon."""
        ctrl = 4
        self.comptes["items_corpus"] = len(self.ec_items)
        self.comptes["inscriptions"] = len(self.ec_inscriptions)
        notes_corpus = [it for it in self.ec_items if it["data"].get("itemType") == "note"]
        if notes_corpus:
            self.remarques.append(
                "le corpus porte %d note(s) en plus des %d inscriptions (%s) : aucun chunk ne s'y "
                "rattache, la bijection des inscriptions tient."
                % (len(notes_corpus), len(self.ec_inscriptions),
                   ", ".join(it["key"] for it in notes_corpus)))
        for collection, items_, etiquette in (
                (self.collections["assertions"], self.mt_items, "ASSERTION"),
                (self.collections["chunks"], self.cta_items, "CHUNK")):
            for titre, compte in Counter(it["data"].get("title") or "" for it in items_).items():
                if compte > 1:
                    self.faute(ctrl, "TITRE_DOUBLON_%s" % etiquette,
                               "%s/%s" % (collection, titre), titre,
                               "plusieurs items portent le même titre",
                               ", ".join(it["key"] for it in items_
                                         if (it["data"].get("title") or "") == titre))
        signatures = Counter((norm_ws(e.get("inscription_key")), self.phrase(e)) for e in self.A)
        for (slug, phrase), compte in signatures.items():
            if compte > 1:
                self.faute(ctrl, "ASSERTION_DOUBLON_JSON", "assertions/%s" % slug, phrase,
                           "couple slug + phrase présent plusieurs fois au JSON",
                           "%d occurrences" % compte)
        signatures_items = Counter()
        for item in self.mt_items:
            lignes = extra_lines(item["data"].get("extra"), LABELS_ASSERTION)
            signatures_items[(norm_ws(lignes.get("Inscription", "")),
                              norm_ws(lignes.get("Assertion Narragora", "")))] += 1
        for (slug, phrase), compte in signatures_items.items():
            if compte > 1:
                self.faute(ctrl, "ASSERTION_DOUBLON_ITEM",
                           "%s/%s" % (self.collections["assertions"], slug), phrase,
                           "couple slug + phrase porté par plusieurs items",
                           "%d items" % compte)
        citations = Counter()
        for item in self.cta_items:
            lignes = extra_lines(item["data"].get("extra"), LABELS_CHUNK)
            cache = self.chunk_json.get(item["key"]) or {}
            slug_chunk = cache.get("inscription_key") or ""
            citations[(norm_ws(slug_chunk), norm_ws(lignes.get("Citation Narragora", "")))] += 1
        for (slug, citation), compte in citations.items():
            if compte > 1:
                self.faute(ctrl, "CHUNK_DOUBLON_CITATION", slug, citation,
                           "citation identique portée par plusieurs chunks (mutualisation non faite)",
                           "%d chunks" % compte)
        cites_global = set()
        for ensemble in self.cites.values():
            cites_global |= ensemble
        for item in self.cta_items:
            if item["key"] not in cites_global:
                lignes = extra_lines(item["data"].get("extra"), LABELS_CHUNK)
                self.faute(ctrl, "CHUNK_ORPHELIN", item["key"], item["data"].get("title"),
                           "aucune assertion ne cite ce chunk",
                           "citation=" + norm_ws(lignes.get("Citation Narragora", ""))[:100])
        for item in self.mt_items:
            if self.cites.get(item["key"]):
                self.comptes["c4_assertions_avec_chunk"] += 1
            else:
                self.faute(ctrl, "ASSERTION_SANS_CHUNK", item["key"], item["data"].get("title"),
                           "assertion sans chip vers un chunk")
        self.comptes["chunks_cites"] = len(cites_global)
        if self.R is not None:
            self.controle4_registre(ctrl)
        total_relations = 0
        for k in self.ec_inscriptions:
            total_relations += len(as_list((self.bykey[k]["data"].get("relations") or {})
                                           .get("dc:relation")))
        self.comptes["relations_inscriptions"] = total_relations
        for chunk in self.C:
            if chunk.get("chunk_key") not in self.cta_keys:
                self.faute(ctrl, "CHUNK_MANQUANT", chunk.get("chunk_key"), chunk.get("chunk_titre"),
                           "chunk du cache absent de la collection Chunks")

    def controle4_registre(self, ctrl):
        """Le registre est cohérent avec les caches : une entrée par assertion, au moins un chunk."""
        if len(self.R) != len(self.A):
            self.faute(ctrl, "REGISTRE_COMPTE", "registre", "-",
                       "le registre n'a pas une entrée par assertion du JSON",
                       "%d entrées pour %d assertions" % (len(self.R), len(self.A)))
        for reg in self.R:
            if not reg.get("chunk_keys"):
                self.faute(ctrl, "REGISTRE_ENTREE_SANS_CHUNK", reg.get("item_key") or "-",
                           reg.get("titre") or reg.get("assertion_id"),
                           "entrée de registre sans chunk")
                continue
            item = self.bykey.get(reg.get("item_key"))
            if not item:
                continue
            cites = self.cites.get(item["key"]) or set()
            if set(reg["chunk_keys"]) != set(cites):
                self.faute(ctrl, "REGISTRE_CHUNK_DIVERGENT", item["key"], reg.get("titre"),
                           "chunks du registre différents des chunks cités par les chips",
                           "registre=%s chips=%s" % (sorted(reg["chunk_keys"]), sorted(cites)))
            if reg.get("slug") and self.entry_of.get(item["key"]) \
                    and norm_ws(reg["slug"]) != norm_ws(self.entry_of[item["key"]].get("inscription_key")):
                self.faute(ctrl, "REGISTRE_SLUG_DIVERGENT", item["key"], reg.get("titre"),
                           "slug du registre différent du slug du JSON",
                           "registre=%r json=%r" % (reg["slug"],
                                                    self.entry_of[item["key"]].get("inscription_key")))
            cache = self.chunk_json
            for ck in reg["chunk_keys"]:
                j = cache.get(ck)
                if j and j.get("assertion_keys") and reg.get("assertion_id") \
                        and reg["assertion_id"] not in j["assertion_keys"]:
                    self.faute(ctrl, "LIEN_NON_RECIPROQUE", ck, reg.get("titre"),
                               "le chunk cité ne déclare pas cette assertion au cache",
                               "assertion_keys=%s" % j["assertion_keys"])

    # ------------------------------------------------------------ contrôle 5
    def verifier_verbatim(self, entree, chunk_key, rapport=True, ctrl=5):
        """Verbatim du chunk == citation du JSON, blancs normalisés."""
        texte = self.phrase(entree)
        item = self.bykey.get(chunk_key)
        if item is None:
            if rapport:
                self.faute(ctrl, "VERBATIM_SANS_CHUNK", chunk_key, texte,
                           "chunk cité introuvable dans la bibliothèque")
            return False
        lignes = extra_lines(item["data"].get("extra"), LABELS_CHUNK)
        trouve = lignes.get("Citation Narragora")
        if trouve is None:
            if rapport:
                self.faute(ctrl, "VERBATIM_ABSENT", chunk_key, texte,
                           "le chunk ne porte pas de ligne « Citation Narragora : »")
            return False
        if norm_ws(trouve) != self.citation(entree):
            if rapport:
                a, b = norm_ws(trouve), self.citation(entree)
                i = next((j for j in range(min(len(a), len(b))) if a[j] != b[j]), min(len(a), len(b)))
                indice = ""
                if abs(len(a) - len(b)) == 1 and a[:i] == b[:i]:
                    indice = " ; un caractère de plus dans le chunk" if len(a) > len(b) \
                        else " ; un caractère de moins dans le chunk"
                self.faute(ctrl, "VERBATIM_DIVERGENT", chunk_key, texte,
                           "citation du chunk différente de la citation du JSON",
                           "1re différence au caractère %d : chunk=%r | json=%r%s"
                           % (i, a[max(0, i - 40):i + 60], b[max(0, i - 40):i + 60], indice))
            return False
        return True

    def controle5(self):
        for item in self.mt_items:
            entree = self.entry_of.get(item["key"])
            if entree is None:
                continue
            cks = sorted(self.cites.get(item["key"], set()))
            if not cks:
                self.faute(5, "VERBATIM_SANS_CHUNK", item["key"], self.phrase(entree),
                           "aucun chunk à contrôler (assertion sans chip valide)")
                continue
            ok = all([self.verifier_verbatim(entree, ck) for ck in cks])
            self.comptes["c5_couples"] += len(cks)
            if ok:
                self.comptes["c5_conformes"] += 1

    # ------------------------------------------------------------ exécution
    def executer(self):
        self.controle1()
        self.controle2()
        self.controle3()
        self.controle4()
        self.controle5()
        par_code = Counter((f["controle"], f["code"]) for f in self.fautes)
        return {
            "collections": dict(self.collections),
            "gid": self.gid,
            "comptes": dict(self.comptes),
            "fautes_par_controle": dict(sorted(Counter(f["controle"] for f in self.fautes).items())),
            "fautes_par_code": {"%s:%s" % k: v for k, v in sorted(par_code.items())},
            "remarques": self.remarques,
            "total_fautes": len(self.fautes),
            "fautes": self.fautes,
        }


def lignes_de_slug(item):
    """Slug d'inscription lu dans l'extra d'un chunk (ligne Inscription, si présente)."""
    lignes = extra_lines(item["data"].get("extra"),
                         list(LABELS_CHUNK) + ["Inscription"])
    return lignes.get("Inscription", "")


# ---------------------------------------------------------------- témoins
def temoins(chaine, verbose=True):
    """Témoin sain conforme (doit passer) et témoins altérés en mémoire (doivent être signalés)."""
    sain = None
    for item in chaine.mt_items:
        entree = chaine.entry_of.get(item["key"])
        if entree is None:
            continue
        essai = Chaine(copy.deepcopy(chaine.items), chaine.gid, chaine.collections,
                       chaine.A, chaine.C, chaine.R)
        cites, ok2 = essai.verifier_chips(essai.bykey[item["key"]], entree, rapport=True)
        essai.cites[item["key"]] = cites
        ok5 = all([essai.verifier_verbatim(entree, ck) for ck in sorted(cites)]) if cites else False
        lignes = extra_lines(item["data"].get("extra"), LABELS_ASSERTION)
        ok1 = (norm_ws(lignes.get("Assertion Narragora", "")) == essai.phrase(entree))
        if ok1 and ok2 and ok5 and cites and not essai.fautes:
            sain = (item, entree, cites)
            break
    if sain is None:
        raise SystemExit("TEMOIN_SAIN_INTROUVABLE : le vérificateur ne valide aucun item conforme.")

    item, entree, cites = sain
    note = [k for k in chaine.kids.get(item["key"], [])
            if k["data"].get("itemType") == "note"][0]
    resultat = {"sain": {"cle": item["key"], "titre": item["data"].get("title"), "fautes": 0,
                         "chunk_cite": sorted(cites)},
                "alteres": []}

    def enregistrer(nom, fautes, attendu, doit_detecter=True):
        detecte = bool(fautes)
        codes = [f["code"] for f in fautes]
        resultat["alteres"].append({"nom": nom, "detecte": detecte, "codes": codes,
                                    "attendu": attendu})
        if doit_detecter and not detecte:
            resultat["echec"] = "témoin non détecté : %s" % nom
        if not doit_detecter and detecte:
            resultat["echec"] = "faux positif : %s" % nom

    def essai_avec(remplacements):
        items = copy.deepcopy(chaine.items)
        par_cle = {it["key"]: it for it in items}
        for cle, remplacement in remplacements.items():
            par_cle[cle] = remplacement
        bibliotheque = [par_cle.get(it["key"], it) for it in items]
        return Chaine(bibliotheque, chaine.gid, chaine.collections, chaine.A, chaine.C, chaine.R)

    # 1. chip retiré de la note, registre retiré aussi
    note_vide = copy.deepcopy(note)
    note_vide["data"]["note"] = re.sub(r'<span[^>]*class="citation".*?</span></span>', "",
                                       note_vide["data"]["note"], flags=re.S)
    note_vide["data"]["note"] = re.sub(r'data-citation-items="[^"]*"', "",
                                       note_vide["data"]["note"])
    essai = essai_avec({note["key"]: note_vide})
    essai.verifier_chips(essai.bykey[item["key"]], entree, rapport=True)
    enregistrer("chip retiré de la note", essai.fautes, ["CHIP_ABSENT", "NOTE_SANS_RACINE"])

    # 2. URI du chip redirigée vers une inscription du corpus
    inscription = sorted(chaine.ec_inscriptions)[0] if chaine.ec_inscriptions else None
    if inscription:
        note_insc = copy.deepcopy(note)
        note_insc["data"]["note"] = note_insc["data"]["note"].replace(sorted(cites)[0], inscription)
        note_insc["data"]["note"] = re.sub(r'data-citation-items="[^"]*"', "",
                                           note_insc["data"]["note"])
        essai = essai_avec({note["key"]: note_insc})
        essai.verifier_chips(essai.bykey[item["key"]], entree, rapport=True)
        enregistrer("URI du chip -> inscription", essai.fautes,
                    ["CHIP_NON_CHUNK", "REGISTRE_MANQUANT"])

    # 3. URI du chip vers un item hors des trois collections
    hors = [k for k in chaine.bykey if k not in chaine.cta_keys
            and k not in chaine.mt_keys and k not in chaine.ec_keys]
    if hors:
        note_hors = copy.deepcopy(note)
        note_hors["data"]["note"] = note_hors["data"]["note"].replace(sorted(cites)[0], hors[0])
        note_hors["data"]["note"] = re.sub(r'data-citation-items="[^"]*"', "",
                                           note_hors["data"]["note"])
        essai = essai_avec({note["key"]: note_hors})
        essai.verifier_chips(essai.bykey[item["key"]], entree, rapport=True)
        enregistrer("URI du chip -> item hors collection", essai.fautes,
                    ["CHIP_HORS_COLLECTION", "REGISTRE_MANQUANT"])

    # 4. un caractère ajouté au verbatim du chunk
    chunk_key = sorted(cites)[0]
    chunk_faux = copy.deepcopy(chaine.bykey[chunk_key])
    chunk_faux["data"]["extra"] = chunk_faux["data"]["extra"].replace(
        "Citation Narragora : ", "Citation Narragora : X", 1)
    essai = essai_avec({chunk_key: chunk_faux})
    essai.cites[item["key"]] = {chunk_key}
    essai.verifier_verbatim(entree, chunk_key, rapport=True)
    enregistrer("un caractère ajouté au verbatim", essai.fautes, ["VERBATIM_DIVERGENT"])

    # 5. dc:relation du chunk redirigée vers une assertion
    chunk_rel = copy.deepcopy(chaine.bykey[chunk_key])
    uri_assertion = "http://zotero.org/groups/%s/items/%s" % (
        chaine.gid or uri_group(chunk_rel["data"]["extra"]) or "0", item["key"])
    chunk_rel["data"].setdefault("relations", {})["dc:relation"] = uri_assertion
    essai = essai_avec({chunk_key: chunk_rel})
    essai.verifier_chunk_relation(essai.bykey[chunk_key], rapport=True)
    enregistrer("dc:relation du chunk -> assertion", essai.fautes,
                ["REL_CIBLE_NON_INSCRIPTION"])

    # 6. garde anti-faux-positif : mêmes mots, blancs doublés, ne doit RIEN signaler
    chunk_espace = copy.deepcopy(chaine.bykey[chunk_key])
    tete, _, queue = chunk_espace["data"]["extra"].partition("Citation Narragora : ")
    chunk_espace["data"]["extra"] = tete + "Citation Narragora : " + queue.replace(" ", "  ", 4)
    essai = essai_avec({chunk_key: chunk_espace})
    essai.cites[item["key"]] = {chunk_key}
    essai.verifier_verbatim(entree, chunk_key, rapport=True)
    enregistrer("blancs doublés (doit passer)", essai.fautes, [], doit_detecter=False)

    resultat["discrimine"] = "echec" not in resultat
    if verbose:
        print("[selftest] témoin sain : %s « %s » (chunk %s) — 0 faute"
              % (resultat["sain"]["cle"], resultat["sain"]["titre"],
                 ", ".join(resultat["sain"]["chunk_cite"])))
        for alteration in resultat["alteres"]:
            print("[selftest] %-38s détecté=%s codes=%s"
                  % (alteration["nom"], alteration["detecte"], alteration["codes"]))
    return resultat


# ---------------------------------------------------------------- selftest
def fixture(prefixe="TEST"):
    """Bibliothèque conforme minimale, entièrement en mémoire (aucun fait local)."""
    gid = "0000000"
    uri = lambda cle: "http://zotero.org/groups/%s/items/%s" % (gid, cle)
    coll_assertions, coll_chunks, coll_corpus = "AAAAAAA1", "BBBBBBB2", "CCCCCCC3"
    cle_items = [prefixe[:2] + "%06d" % i for i in range(1, 12)]
    a1, c1, ins1, ins2, x1 = cle_items[0], cle_items[1], cle_items[2], cle_items[3], cle_items[4]
    phrase = "Le service public de l'eau est un commun politique."
    verbatim = "Le service public de l’eau est un commun politique, non une marchandise."
    slug = "inscription_un"

    def chip(cle, locator):
        payload = {"citationItems": [{"uris": [uri(cle)], "locator": locator, "label": "page"}],
                   "properties": {}}
        encode = urllib.parse.quote(json.dumps(payload, ensure_ascii=False), safe="")
        return '<span class="citation" data-citation="%s"><span class="citation-item">'\
               '(Auteur, 2024, p. %s)</span></span>' % (html.escape(encode), locator)

    entree_registre = [{"uris": [uri(c1)],
                        "itemData": {"id": uri(c1), "type": "document", "title": "Chunk 1"}}]
    racine = '<div data-schema-version="9" data-citation-items="%s">' % html.escape(
        urllib.parse.quote(json.dumps(entree_registre, ensure_ascii=False), safe=""))
    note_assertion = (racine + "<p>" + chip(c1, "4") + "</p>"
                      + "<p>Localisation : p. 4</p></div>")
    note_chunk = ('<div data-schema-version="9"><blockquote><p>%s</p></blockquote>'
                  "<p>Localisation : p. 4</p></div>" % verbatim)

    def item(cle, data, version=1):
        return {"key": cle, "version": version, "data": data}

    items = [
        item(a1, {"itemType": "document", "title": "Assertion 1",
                  "collections": [coll_assertions],
                  "extra": "Type Narragora : Document (thsna:Document)\n"
                           "Assertion Narragora : %s\nInscription : %s" % (phrase, slug),
                  "creators": [{"creatorType": "author", "lastName": "Auteur"}],
                  "date": "2024", "relations": {}}),
        item(c1, {"itemType": "document", "title": "Chunk 1",
                  "collections": [coll_chunks],
                  "extra": "Type Narragora : Document (thsna:Document)\n"
                           "Citation Narragora : %s" % verbatim,
                  "relations": {"dc:relation": uri(ins1)}}),
        item(ins1, {"itemType": "blogPost", "title": "Inscription une",
                    "collections": [coll_corpus],
                    "relations": {"dc:relation": [uri(c1)]}}),
        item(ins2, {"itemType": "blogPost", "title": "Inscription deux",
                    "collections": [coll_corpus], "relations": {}}),
        item(x1, {"itemType": "document", "title": "Hors collection", "relations": {}}),
        item(cle_items[5], {"itemType": "note", "parentItem": a1, "note": note_assertion}),
        item(cle_items[6], {"itemType": "note", "parentItem": c1, "note": note_chunk}),
    ]
    assertions = [{"inscription_key": slug, "citation": verbatim,
                   "localisation": "p. 4", "assertion": phrase}]
    chunks = [{"chunk_key": c1, "chunk_titre": "Chunk 1", "inscription_key": slug,
               "inscription_key_zotero": ins1, "inscription_titre": "Inscription une",
               "citation": verbatim, "assertion_keys": ["assertion-0001"]}]
    registre = [{"assertion_id": "assertion-0001", "item_key": a1, "titre": "Assertion 1",
                 "slug": slug, "chunk_keys": [c1],
                 "phrase_sha1": __import__("hashlib").sha1(
                     norm_ws(phrase).encode("utf-8")).hexdigest()[:12]}]
    return items, gid, {"assertions": coll_assertions, "chunks": coll_chunks,
                        "corpus": coll_corpus}, assertions, chunks, registre


# ---------------------------------------------------------------- sortie
def rendre_prose(resultat):
    comptes = resultat["comptes"]
    lignes = ["Vérification de la chaîne de citation — collections %s / %s / %s"
              % (resultat["collections"].get("assertions"), resultat["collections"].get("chunks"),
                 resultat["collections"].get("corpus")),
              "",
              "  contrôle 1 (item Assertion + extra à trois lignes) : %d/%d conformes"
              % (comptes.get("c1_conformes", 0), comptes.get("json_assertions", 0)),
              "  contrôle 2 (note enfant unique, chip -> chunk, registre) : %d/%d conformes"
              % (comptes.get("c2_conformes", 0), comptes.get("items_assertion", 0)),
              "  contrôle 3 (dc:relation chunk <-> inscription) : %d/%d conformes"
              % (comptes.get("c3_conformes", 0), comptes.get("items_chunk", 0)),
              "  contrôle 4 (orphelins, assertions sans chunk, doublons) : %d/%d assertions "
              "sourcees, %d chunks cités, %d fautes"
              % (comptes.get("c4_assertions_avec_chunk", 0), comptes.get("items_assertion", 0),
                 comptes.get("chunks_cites", 0),
                 resultat["fautes_par_controle"].get(4, 0)),
              "  contrôle 5 (verbatim du chunk = citation du JSON) : %d/%d couples conformes"
              % (comptes.get("c5_conformes", 0), comptes.get("json_assertions", 0)),
              ""]
    if resultat["total_fautes"]:
        lignes.append("VERDICT : NON CONFORME — %d faute(s)" % resultat["total_fautes"])
        for controle, compte in resultat["fautes_par_controle"].items():
            codes = ["%s (%d)" % (c.split(":", 1)[1], n) for c, n in
                     resultat["fautes_par_code"].items() if c.startswith("%s:" % controle)]
            lignes.append("  contrôle %s : %d — %s" % (controle, compte, ", ".join(codes)))
        for faute in resultat["fautes"][:20]:
            lignes.append("  [c%s %s] %s : %s %s" % (faute["controle"], faute["code"],
                                                     faute["cle_item"], faute["motif"],
                                                     faute["detail"]))
        if resultat["total_fautes"] > 20:
            lignes.append("  … %d autres fautes (voir --json)" % (resultat["total_fautes"] - 20))
    else:
        lignes.append("VERDICT : chaîne conforme — 0 faute")
    for remarque in resultat["remarques"]:
        lignes.append("  [remarque] %s" % remarque)
    return "\n".join(lignes)


def construire(args, items, gid):
    assertions = lire_assertions(args.assertions_json)
    chunks = lire_chunks(args.chunk_json)
    registre = lire_registre(args.registre) if args.registre else None
    collections = {"assertions": args.assertions, "chunks": args.chunks, "corpus": args.corpus}
    return Chaine(items, gid, collections, assertions, chunks, registre)


def main(argv=None):
    parseur = argparse.ArgumentParser(
        prog="verifier-chaine-citations.py", description=__doc__.split("\n")[0],
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parseur.add_argument("--group", default=os.environ.get("ZOTERO_GROUP_ID"),
                         help="identifiant du groupe Zotero (défaut : $ZOTERO_GROUP_ID)")
    parseur.add_argument("--api-key", default=os.environ.get("ZOTERO_API_KEY"),
                         help="clé API Zotero (défaut : $ZOTERO_API_KEY)")
    parseur.add_argument("--assertions", default=None, help="clé de la collection Assertions")
    parseur.add_argument("--chunks", default=None, help="clé de la collection Chunks")
    parseur.add_argument("--corpus", default=None, help="clé de la collection du corpus final")
    parseur.add_argument("--assertions-json", default=None, help="JSON d'assertions (cache d'alimentation)")
    parseur.add_argument("--chunk-json", default=None, help="cache des chunks")
    parseur.add_argument("--registre", default=None,
                         help="registre de la vague (facultatif : jointure par assertion_id)")
    parseur.add_argument("--snapshot", default=None,
                         help="instantané d'items hors ligne (facultatif : sinon lecture de l'API)")
    parseur.add_argument("--json", action="store_true", help="sortie JSON pour l'agent")
    parseur.add_argument("--selftest", action="store_true",
                         help="contrôler le vérificateur (témoin sain + témoins altérés)")
    args = parseur.parse_args(argv)

    if args.selftest:
        try:
            if args.snapshot:
                instantane = charger_json(args.snapshot, "instantané")
                items = instantane.get("items") if isinstance(instantane, dict) else instantane
                if not isinstance(items, list):
                    raise ErreurUsage("instantané illisible : %s" % args.snapshot)
                gid = (instantane.get("gid") if isinstance(instantane, dict) else None) or args.group
                if not (args.assertions and args.chunks and args.corpus
                        and args.assertions_json and args.chunk_json):
                    raise ErreurUsage(
                        "--assertions, --chunks, --corpus, --assertions-json et --chunk-json "
                        "sont requis pour un selftest sur données réelles")
                chaine = construire(args, items, gid)
            else:
                items, gid, collections, assertions, chunks, registre = fixture()
                chaine = Chaine(items, gid, collections, assertions, chunks, registre)
        except ErreurUsage as err:
            print("Erreur d'usage : %s" % err, file=sys.stderr)
            return 1
        resultat = temoins(chaine, verbose=not args.json)
        verdict = {"selftest": resultat["discrimine"], "temoins": resultat}
        if args.json:
            print(json.dumps(verdict, ensure_ascii=False, indent=1))
        if not resultat["discrimine"]:
            print("[selftest] ÉCHEC : %s" % resultat.get("echec"), file=sys.stderr)
            return 1
        if not args.json:
            print("[selftest] vérificateur discriminant : témoin sain accepté, "
                  "témoins altérés signalés.")
        return 0

    for option in ("assertions", "chunks", "corpus", "assertions_json", "chunk_json"):
        if not getattr(args, option):
            print("Erreur d'usage : --%s requis." % option.replace("_", "-"), file=sys.stderr)
            return 2
    try:
        if args.snapshot:
            instantane = charger_json(args.snapshot, "instantané")
            items = instantane.get("items") if isinstance(instantane, dict) else instantane
            if not isinstance(items, list):
                raise ErreurUsage("instantané illisible : %s" % args.snapshot)
            gid = (instantane.get("gid") if isinstance(instantane, dict) else None) or args.group
        else:
            if not args.group or not args.api_key:
                raise ErreurUsage("--group et --api-key requis sans --snapshot "
                                  "(ou $ZOTERO_GROUP_ID / $ZOTERO_API_KEY).")
            items = balayer_bibliotheque(args.group, args.api_key)
            gid = args.group
        chaine = construire(args, items, gid)
        resultat = chaine.executer()
    except ErreurUsage as err:
        print("Erreur d'usage : %s" % err, file=sys.stderr)
        return 2
    resultat["source"] = ("snapshot " + os.path.basename(args.snapshot)) if args.snapshot else "api"
    if args.json:
        print(json.dumps(resultat, ensure_ascii=False, indent=1))
    else:
        print(rendre_prose(resultat))
    return 0 if resultat["total_fautes"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
