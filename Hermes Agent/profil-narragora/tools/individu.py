#!/usr/bin/env python3
"""individu.py : individus d'une vague (Narragora) depuis les assertions —
extraction (passe unique ou sections P5, gleaning P6), registration, kumu
(export, import, evaluation), fusion, evaluation.

individus.ttl est le fichier de l'agent, référence canonique, déposé en git :
UN SEUL item Zotero (le fichier joint) contenant de nombreux items internes,
géré exclusivement par l'agent — l'humain ne le touche pas, il ne peut que
supprimer des items Zotero (assertions, chunks), l'agent reconstruit.

Chaîne unique : individu → assertion sourcée → chunk → corpus final. La chaîne
vit dans l'ABox : un individu est relié à un nœud :Proposition (NOnt, le terme
ontologique de l'assertion : :propSubject / :propObject), la proposition porte
:hasChunk vers un nar:chunk-<clé> (:TextChunk, P190 citation, P106i vers
l'inscription E73, P48 vers un E42 d'URI Zotéro) ; l'inscription vit dans le
corpus final. PLUS AUCUN LIEN DIRECT individu-chunk : le TextChunk « Narration
source » de l'ancien peuplement n'est plus émis.

SOUS-COMMANDES
  extraction   des assertions vers les individus : les assertions de
               assertion.json forment le texte soumis au modèle
               (« [[CHUNK:CLÉ]] texte », table des chunks en tête), le
               registre des chunks est chunk.json ; normalisation, fusion
               intra-extraction (P1), rapprochement inter-vagues (P7),
               résolution des IRI inclus ; P5 : extraction par sections
               au-delà de SEUIL_SECTIONS (12000 caractères) ou --sections ;
               P6 : relance --gleaning « qu'as-tu manqué » (passe unique
               uniquement, ignorée en mode sections) ; tolérance cache LLM :
               purge et un seul rappel si le JSON en cache est invalide
               (tronqué, corrompu) — le cache ne bloque jamais l'extraction.
               GARDE NARRATIVE, déterministe, AVANT tout appel au modèle
               (--dry-run inclus) : le peuplement part des assertions que les
               narratives citent, donc --narratif (item Zotero « Narration
               vague N - v1 », répétable) est OBLIGATOIRE ; ses notes enfants
               portent dans data-citation-items les item_key cités, mappés sur
               les assertion_id du registre de la vague (--registre, défaut
               <cache>.registre.json). Le cache doit être EXACTEMENT le
               sous-ensemble cité : une assertion en trop, une citée manquante
               ou un item_key cité hors registre font sortir en 2 sans appel
               au modèle et sans écriture. --liste-non-citees imprime les
               assertions du cache non citées et sort en 2 ; --selftest rejoue
               la garde hors réseau sur fixtures synthétiques.
  registration  écrire individus.ttl : bloc de vague appendé (mode additif,
               validation TTL avant écriture, idempotence par bandeau de
               vague) ; après l'append, auto-vérification de la convention de
               vague (chaque individu porte nar:deVague, verdict rapporté
               dans le bilan). Il relance l'extraction quand le bloc n'est pas
               fourni : la GARDE NARRATIVE s'y applique à l'identique, donc
               --narratif y est OBLIGATOIRE aussi — un cache qui ne concorde
               pas avec ce que les narratives citent ne s'écrit jamais dans
               l'ABox.
  kumu         export (format existant : feuilles Elements + Connections, tout
               individu non traçable EXCLU), import (différences import-kumu.xlsx
               ↔ export-kumu.xlsx : ajouts appendés, corrections de description
               appliquées, retraits signalés jamais appliqués), evaluation
               (équivalence ttl ↔ export, individus importés non traçables listés).
  fusion        logique proche de l'actuel : au niveau du ttl, un individu B est
               absorbé par A (labels et types de A conservés, notes de B
               ajoutées si absentes, toutes les références à B re-pointées sur A).
  evaluation    contrôle de traçabilité : chaîne individu → assertion sourcée →
               chunk → item corpus complet ; supprime automatiquement tout
               individu dont aucune assertion n'est sourcée (l'ossature — période
               de vague, rôles, participations, récit, propositions, chunks,
               identifiants — n'est jamais supprimée ; les inscriptions visées par
               un chunk d'une assertion sourcée sont conservées). --dry-run liste
               sans écrire.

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

Interpréteur cible : ~/miniconda3/envs/sna-docs/bin/python (rdflib + openpyxl).
Usage :
  python3 individu.py extraction --vague "vague 2" --narratif QEZEHDUK [--registre CHEMIN] [--liste-non-citees] [--ttl ABox/individus.ttl] [--sections] [--gleaning]
  python3 individu.py extraction --selftest          # garde narrative, hors réseau
  python3 individu.py registration --vague "vague 2"
  python3 individu.py kumu export|import|evaluation --vague "vague 2" [--kumu import-kumu.xlsx] [--export export-kumu.xlsx]
  python3 individu.py fusion --a nar:x --b nar:y
  python3 individu.py evaluation [--dry-run]
Codes de sortie : 0 réussite, 1 échec, 2 erreur d'usage.
"""
import argparse
import calendar
import datetime
import difflib
import glob
import hashlib
import html
import json
import os
import re
import sys
import tempfile
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

CHEMIN_OUTILS = os.path.dirname(os.path.abspath(__file__))
if CHEMIN_OUTILS not in sys.path:
    sys.path.insert(0, CHEMIN_OUTILS)

from chunk import (ErreurZotero, lire_cle_api as lire_cle_zotero,  # noqa: E402
                   lire_enfants, lire_group_id, lire_json, normaliser)

NAR = "https://konsilion.github.io/narragora-ontologie/abox#"
NONT = "https://dlnarratives.eu/ontology#"
CRM = "http://www.cidoc-crm.org/cidoc-crm/"
CRMDIG = "http://www.cidoc-crm.org/extensions/crmdig/"
RDFS = "http://www.w3.org/2000/01/rdf-schema#"
MARQUEUR_VAGUE = "# =========== VAGUE %s ("
SCRATCH = os.path.join(os.path.expanduser("~"), ".hermes", "cache", "scratch", "individu")

# Classes du terrain soumises au contrôle de traçabilité
CLASSES_TERRAIN = {CRM + c for c in ("E21_Person", "E74_Group", "E39_Actor", "E53_Place",
                                     "E52_Time-Span", "E4_Period", "E5_Event",
                                     "E73_Information_Object")} | {
    CRMDIG + "D1_Digital_Object", NONT + "Event"}
# Ossature de l'enquête : jamais supprimée
CLASSES_OSSATURE = {NONT + c for c in ("ActorWithRole", "Role", "Narrative", "Proposition",
                                       "MediaChunk", "TextChunk", "ImageChunk", "AudioChunk",
                                       "VideoChunk")} | {CRM + "E42_Identifier"}
# Type Kumu → classe (reverse du mapping KUMU_TYPES défini dans la machinerie)
TYPE_VERS_CLASSE = {
    "Personne": CRM + "E21_Person", "Organisation": CRM + "E74_Group",
    "Lieu": CRM + "E53_Place", "Période": CRM + "E4_Period", "Document": CRM + "E73_Information_Object",
    "Récit": NONT + "Narrative", "Événement": NONT + "Event", "Proposition": NONT + "Proposition",
    "Participation": NONT + "ActorWithRole", "Rôle": NONT + "Role", "Chunk": NONT + "TextChunk",
}
PREFIXES = {"crm": CRM, "crmdig": CRMDIG, "": NONT, "nar": NAR, "rdfs": RDFS,
            "owl": "http://www.w3.org/2002/07/owl#", "xsd": "http://www.w3.org/2001/XMLSchema#",
            "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
            "thsna": "http://example.org/sna-ant/thesaurus/sna-ant#",
            "thnar": "http://example.org/sna-ant/thesaurus/narratif#"}
# --------------------------------------------------------------------------- #
# Machinerie d'extraction (prompts, appel LLM, caches P4, P5, P6, fusion P1,
# dédup P2, suspects P3, rapprochement P7, résolution des IRI, émission du
# bloc TTL, export Kumu, convention de vague) — tout est porté par ce script :
# aucun chargement de module d'extraction par chemin.
# --------------------------------------------------------------------------- #
ENDPOINT_DEFAUT = "https://api.mistral.ai/v1/chat/completions"
MODELE_DEFAUT = "zai-glm-5-3"
EFFORT_DEFAUT = "low"  # valeurs du modèle : none / low / high / max (docs.mistral.ai), le YAML fait foi
ENV_CLES_DEFAUT = ("MISTRAL_API_KEY", "HERMES_CUSTOM_API_MISTRAL_AI_API_KEY")  # nom documenté d'abord, nom historique en repli


def _reglages_llm():
    """Réglages LLM (endpoint, modèle, effort, noms de clés) depuis
    Hermes Agent/narragora-config.yaml, point d'entrée unique des réglages
    LLM du dispositif (appliqué aussi par tools/llm-config.py).
    En l'absence du fichier, repli sur les constantes par défaut ci-dessus."""
    chemin = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "narragora-config.yaml")
    if not os.path.isfile(chemin):
        return ENDPOINT_DEFAUT, MODELE_DEFAUT, EFFORT_DEFAUT, ENV_CLES_DEFAUT
    try:
        import yaml
        with open(chemin, encoding="utf-8") as f:
            cfg = yaml.safe_load(f) or {}
    except ImportError:
        raise SystemExit("ERREUR : narragora-config.yaml présent mais PyYAML absent du python3 (paquet python3-yaml).")
    llm = (((cfg.get("apps") or {}).get("outils-abox") or {}).get("llm")) or {}
    provider = (cfg.get("providers") or {}).get(llm.get("provider", cfg.get("provider_actif"))) or {}
    base_url = (provider.get("base_url") or "").rstrip("/")
    if not base_url:
        return ENDPOINT_DEFAUT, MODELE_DEFAUT, EFFORT_DEFAUT, ENV_CLES_DEFAUT
    key_env = provider.get("key_env")
    if key_env:
        repli = provider.get("key_env_repli") or []
        if isinstance(repli, str):
            repli = [repli]
        env_cles = tuple([key_env] + list(repli))
    else:
        env_cles = ENV_CLES_DEFAUT
    return (base_url + "/chat/completions",
            llm.get("model", MODELE_DEFAUT),
            llm.get("effort_raisonnement", EFFORT_DEFAUT),
            env_cles)


ENDPOINT, MODELE, EFFORT_RAISONNEMENT, ENV_CLES = _reglages_llm()
FICHIERS_ENV = sorted(glob.glob(os.path.expanduser("~/.hermes/profiles/*/.env"))) + [os.path.expanduser("~/.hermes/.env")]
PREFIXES_COURTS = {  # pour les noms courts Kumu
    CRM: "crm:", CRMDIG: "crmdig:", NONT: ":", NAR: "nar:",
    "http://www.w3.org/2000/01/rdf-schema#": "rdfs:",
    "http://www.w3.org/2002/07/owl#": "owl:",
    "http://www.w3.org/2001/XMLSchema#": "xsd:",
    "http://www.w3.org/1999/02/22-rdf-syntax-ns#": "rdf:",
}

# Types d'inscription — liste EXACTE du thésaurus (thesaurus-narragora.ttl,
# arbre 2 « type d'inscription », préfixe thsna:)
TYPES_INSCRIPTION = [
    "Artwork", "Attachment", "AudioRecording", "BlogPost", "Book",
    "BookSection", "ConferencePaper", "Dataset", "DictionaryEntry", "Document",
    "Email", "EncyclopediaArticle", "Film", "ForumPost", "Hearing",
    "InstantMessage", "Interview", "JournalArticle", "Letter",
    "MagazineArticle", "Manuscript", "Map", "NewspaperArticle", "Note",
    "Patent", "Podcast", "Preprint", "Presentation", "RadioBroadcast",
    "Report", "Software", "TVBroadcast", "Thesis", "VideoRecording", "Webpage",
    # types normatifs
    "Bill", "Case", "Standard", "Statute",
]
# Rôles narratifs — liste exacte du thésaurus (arbre 1, préfixe thnar:)
ROLES_NARRATIFS = ["Organisateur", "Scribe", "Expert"]
ROLE_DEFAUT = "Expert"

# Nature d'acteur (champ LLM « nature ») → classe CRM fine. E21 et E74 sont
# toutes deux sous-classes de E39_Actor (CIDOC-CRM v7.1.3, l. 737/1651) :
# les restrictions du pont vers E39 restent satisfaites par inférence.
NATURES_ACTEUR = {"personne": "E21_Person", "organisation": "E74_Group"}

# Prédicats autorisés pour les propositions réifiées (nar:propPredicate)
PREDICATS_PROPOSITION = {
    "crm:P129_is_about": CRM + "P129_is_about",
    "crm:P67_refers_to": CRM + "P67_refers_to",
    "crm:P12_occurred_in_the_presence_of": CRM + "P12_occurred_in_the_presence_of",
    "crm:P14_carried_out_by": CRM + "P14_carried_out_by",
    "crm:P7_took_place_at": CRM + "P7_took_place_at",
    "crm:P10_falls_within": CRM + "P10_falls_within",
    ":hasEntity": NONT + "hasEntity",
    ":causallyDependsOn": NONT + "causallyDependsOn",
    ":isPresentedBefore": NONT + "isPresentedBefore",
    ":partOfNarrative": NONT + "partOfNarrative",
}
PREDICAT_DEFAUT = "crm:P67_refers_to"

# Mapping classe → type Kumu (ordre = priorité si multi-typage)
KUMU_TYPES = [
    ("ActorWithRole", "Participation"),
    ("TextChunk", "Chunk"),
    ("Role", "Rôle"),
    ("Proposition", "Proposition"),
    ("Narrative", "Récit"),
    ("Event", "Événement"),
    ("E21_Person", "Personne"),
    ("E74_Group", "Organisation"),
    ("E39_Actor", "Personne"),  # hérité des vagues antérieures au typage fin
    ("E53_Place", "Lieu"),
    ("E4_Period", "Période"),
    ("E52_Time-Span", "Période"),  # extension documentée du mapping imposé
    ("D1_Digital_Object", "Document"),
    ("E73_Information_Object", "Document"),
]

# Classes d'individus de l'ABox (liste blanche ; les déclarations de schéma
# comme nar:deVague a owl:AnnotationProperty n'en font pas partie)
CLASSES_INDIVIDUS = {
    CRM + c for c in (
        "E21_Person", "E74_Group", "E39_Actor", "E53_Place",
        "E52_Time-Span", "E4_Period", "E5_Event",
        "E73_Information_Object", "E89_Propositional_Object",
        "E13_Attribute_Assignment", "E55_Type")
} | {CRMDIG + "D1_Digital_Object"} | {
    NONT + c for c in (
        "Event", "Narrative", "Fabula", "Narration", "ActorWithRole", "Role",
        "Proposition", "MediaChunk", "TextChunk", "ImageChunk",
        "AudioChunk", "VideoChunk")}

PROMPT_SYSTEME = """Tu es un extracteur ontologique au service de Narragora (ontologie CIDOC-CRM + module narratif NOnt). Tu lis un lot d'assertions en français et tu produis UNIQUEMENT un objet JSON valide (aucun texte hors JSON) décrivant individus et relations.

Schéma JSON STRICT à produire :
{
  "narrative": {
    "titre": "titre lisible du récit",
    "description": "1-2 phrases résumant la narration",
    "lieu_principal_slug": "slug du lieu principal, ou null"
  },
  "acteurs": [
    {"slug": "slug-lisible", "label": "Nom de l'acteur (personne ou organisation)",
     "nature": "personne OU organisation (personne physique OU collectif : collectivité, société, syndicat, association, instance, agence)",
     "note": "1 phrase descriptive"}
  ],
  "lieux": [
    {"slug": "slug-lisible", "label": "Nom du lieu", "note": "1 phrase descriptive"}
  ],
  "inscriptions": [
    {"slug": "slug-lisible", "label": "Titre du document (année)", "type": "TYPE_THSNA", "note": "1 phrase", "numerique": false,
     "sujets": ["slugs d'événements/acteurs/lieux dont ce document parle"]},
     RÈGLE : un dépôt Git (interne à Narragora ou externe) cité dans les assertions
     est une inscription avec numerique=true (il reçoit crmdig:D1 en plus d'E73).
  ],
  "evenements": [
    {"slug": "slug-lisible", "label": "Intitulé de l'événement", "description": "1-2 phrases",
     "date_debut": "AAAA ou AAAA-MM ou AAAA-MM-JJ ou vide", "date_fin": "idem ou vide",
     "lieu_slug": "slug du lieu ou null",
     "participants": [{"acteur_slug": "slug", "role": "ROLE_THNAR"}],
     "entites": ["slugs d'inscriptions/acteurs/lieux impliqués dans l'événement"],
     "presente_avant": "slug de l'événement présenté APRÈS celui-ci dans le récit, ou null",
     "cause": "slug de l'événement qui a CAUSÉ celui-ci, ou null"}
  ],
  "propositions": [
    {"slug": "slug-lisible", "label": "Intitulé court de l'affirmation", "texte": "l'affirmation reformulée en 1 phrase, avec son porteur",
     "event_sujet": "slug de l'événement dont cette proposition rend compte",
     "predicat": "PREDICAT_AUTORISE", "objet_slug": "slug de l'entité objet",
     "source_slug": "slug de l'inscription qui la porte, ou null",
     "chunk_key": "CLÉ du marqueur [[CHUNK:CLÉ]] qui source l'affirmation (OBLIGATOIRE : sans chunk, pas de proposition sourcée)"}
  ]
}

Contraintes ABSOLUES :
- "type" d'inscription : une valeur EXACTE de cette liste : JournalArticle, MagazineArticle, Report, Book, BookSection, NewspaperArticle, Webpage, Interview, Thesis, Presentation, Map, Document, Email, Note, Preprint, ConferencePaper, Dataset, Software, BlogPost, Podcast, RadioBroadcast, TVBroadcast, Film, AudioRecording, VideoRecording, Manuscript, Letter, Patent, Hearing, Case, Bill, Standard, Statute, Artwork, Attachment, DictionaryEntry, EncyclopediaArticle, ForumPost, InstantMessage.
- "role" de participant : une valeur EXACTE de : Organisateur, Scribe, Expert.
- "nature" d'acteur : une valeur EXACTE de : personne, organisation. Toute personne physique (nom propre individuel) est « personne » ; tout collectif (collectivité, société, syndicat, association, instance, agence, bureau d'études, régie) est « organisation ».
- "predicat" de proposition : une valeur EXACTE de : crm:P129_is_about, crm:P67_refers_to, crm:P12_occurred_in_the_presence_of, crm:P14_carried_out_by, crm:P7_took_place_at, crm:P10_falls_within, :hasEntity, :causallyDependsOn, :isPresentedBefore, :partOfNarrative.
- "chunk_key" de proposition : la CLÉ (8 caractères alphanumériques) d'un marqueur [[CHUNK:CLÉ]] présent dans le lot d'assertions. OBLIGATOIRE : toute affirmation sourcée par un marqueur [[CHUNK:CLE]] doit porter la clé de ce marqueur ; sans chunk, pas de proposition sourcée.
- Quand le message utilisateur commence par une « Table des chunks cités », les labels des inscriptions citées par ces chunks REPRENSENT LES TITRES EXACTS de la table, l'année de la narration pouvant suivre le titre entre parenthèses.
- Les slugs : minuscules, mots séparés par des tirets, stables et référencés : tout slug cité (lieu_slug, acteur_slug, entites, sujets, event_sujet, objet_slug, source_slug, presente_avant, cause) DOIT être défini dans acteurs, lieux, inscriptions ou evenements.
- N'utilise AUCUNE classe d'ontologie, AUCUN IRI : uniquement les champs ci-dessus.
- Extrais uniquement ce que les assertions disent ; n'invente pas de dates. Une controverse = deux propositions distinctes (une par porteur).
"""
def slugify(s):
    """Slug lisible : NFKD, sans accents, alphanumérique + tirets, minuscules."""
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-").lower()


def slug_vague(id_vague):
    """Slug de l'individu E4_Period : alphanumériques de l'ID (ex. 'vague 1' → 'vague1')."""
    s = re.sub(r"[^a-z0-9]+", "", (id_vague or "").lower())
    if not s:
        raise SystemExit("ERREUR : identifiant de vague vide.")
    return s
# Seuil de quasi-doublon P3 (difflib.SequenceMatcher, cf. docstring) : un
# couple (label extrait, label existant) au ratio ≥ SEUIL_QUASI mais de clé
# slugify différente est un SUSPECT — avertissement d'information, jamais
# une fusion automatique.
SEUIL_QUASI = 0.90

# Seuil de déclenchement automatique de l'extraction par sections (P5) :
# au-delà de SEUIL_SECTIONS caractères de narration décodée (après
# remplacement des chips), l'extraction se fait section par section ;
# en dessous (ou égale), une seule passe — comportement inchangé.
# --sections force le découpage quel que soit le seuil.
SEUIL_SECTIONS = 12000

# Séparateur du cache P4 en mode sections (P5) : les JSON bruts des
# sections sont concaténés dans l'ordre, séparés par un saut de ligne.
SEPARATEUR_SECTIONS = "\n"

# Prompt de la relance gleaning (P6) : system ; l'utilisateur porte le
# JSON déjà extrait + le texte de la narration (cf. appeler_gleaning).
PROMPT_GLEANING = ("Voici une extraction déjà faite. Liste UNIQUEMENT les "
                   "entités et propositions manquantes, au même format JSON.")
def chemin_cache_llm(chemin_ttl, id_vague):
    """Chemin du cache LLM (P4) : même répertoire que le ttl, nom
    « <nom-réel-du-ttl>.vague<N>.llm.json » où N = alphanumériques de l'ID
    de vague (même extraction que slug_vague, sans son préfixe « vague »
    quand l'ID commence par lui : « vague 2 » → N=2, « vague 2 » de
    l'exemple de la spec donne mon-abox.ttl.vague2.llm.json pour
    --ttl mon-abox.ttl ; un ID sans le mot « vague », ex. « passe 3 »,
    donne passe3 — les alphanumériques de l'ID, règle stable)."""
    n = slug_vague(id_vague)
    if n.startswith("vague"):
        n = n[len("vague"):]
    return f"{chemin_ttl}.vague{n}.llm.json"


def ecrire_cache_llm(chemin_ttl, id_vague, contenu):
    """Écrit le cache LLM (P4) : contenu brut renvoyé par appeler_llm AVANT
    extraire_json. Appelé dès la réponse arrivée (AVANT validation ET avant
    toute écriture du ttl) : un échec de validation laisse le cache en
    place, le re-run repart du même contenu sans rappeler le LLM."""
    chemin = chemin_cache_llm(chemin_ttl, id_vague)
    with open(chemin, "w", encoding="utf-8") as f:
        f.write(contenu)
    return chemin


def lire_cache_llm(chemin_ttl, id_vague):
    """Lit le cache LLM (P4) tel quel ; None s'il est absent. Une erreur de
    lecture (fichier corrompu, permissions) est UN AVERTISSEMENT, jamais un
    blocage : renvoie None, l'appel LLM reprend son cours normal."""
    chemin = chemin_cache_llm(chemin_ttl, id_vague)
    if not os.path.isfile(chemin):
        return None
    try:
        with open(chemin, encoding="utf-8") as f:
            contenu = f.read()
    except OSError as e:
        print(f"AVERTISSEMENT : cache LLM {chemin} illisible ({e}) — appel LLM.")
        return None
    if not (contenu or "").strip():
        print(f"AVERTISSEMENT : cache LLM {chemin} vide — appel LLM.")
        return None
    return contenu


def lire_cle_api():
    """Clé API : environnement d'abord, sinon les .env du poste (lecture seule)."""
    for env_cle in ENV_CLES:
        cle = os.environ.get(env_cle, "")
        if cle:
            return cle.strip()
    for env_cle in ENV_CLES:
        for fichier in FICHIERS_ENV:
            if os.path.isfile(fichier):
                with open(fichier, encoding="utf-8") as f:
                    for ligne in f:
                        m = re.match(rf"^\s*{env_cle}\s*=\s*(.+?)\s*$", ligne)
                        if m:
                            return m.group(1).strip().strip("'\"")
    raise SystemExit("ERREUR : clé API absente (%s, ni environnement ni .env du poste)."
                     % " ou ".join(ENV_CLES))
def parse_span(debut, fin):
    """(début, fin) ISO partielles → (P82a, P82b, label) ; (None, None, None) si vide."""
    debut, fin = (debut or "").strip(), (fin or "").strip()
    if not debut and not fin:
        return None, None, None
    if not fin:
        fin = debut
    if not debut:
        debut = fin

    def bornes(s):
        m = re.match(r"^(\d{4})(?:-(\d{2}))?(?:-(\d{2}))?", s)
        if not m:
            return None, None
        a, m_, j = m.group(1), m.group(2), m.group(3)
        if j:
            debut_iso = f"{a}-{m_}-{j}T00:00:00"
            fin_iso = f"{a}-{m_}-{j}T23:59:59"
        elif m_:
            mm = int(m_)
            d = calendar.monthrange(int(a), mm)[1]
            debut_iso = f"{a}-{m_}-01T00:00:00"
            fin_iso = f"{a}-{m_}-{d:02d}T23:59:59"
        else:
            debut_iso = f"{a}-01-01T00:00:00"
            fin_iso = f"{a}-12-31T23:59:59"
        return debut_iso, fin_iso

    b1, _ = bornes(debut)
    _, b2 = bornes(fin)
    if b1 is None:
        return None, None, None
    label = debut if debut == fin else f"{debut} — {fin}"
    return b1, b2, label
class EspaceSlugs:
    """Dernier recours d'allocation : garantit l'unicité des IRI nar: contre
    le fichier existant (append pur). Avec la fusion P1 et le rapprochement
    P7, le suffixe -2 ne tire plus que sur les collisions résiduelles vraies
    (événements homonymes inter-vagues, gardes de compatibilité de nature) :
    chaque suffixe émis produit un AVERTISSEMENT."""

    def __init__(self, existants, id_vague, avertissements=None):
        self.utilises = set(existants)
        self.id_vague = id_vague
        self.avertissements = avertissements if avertissements is not None else []

    def unique(self, base):
        s = slugify(base)
        if not s:
            s = "individu"
        cand, i = s, 2
        while cand in self.utilises:
            cand = f"{s}-{i}"
            i += 1
        if cand != s:
            self.avertissements.append(
                f"Collision d'IRI résiduelle : « {s} » déjà pris, suffixe "
                f"« {cand} » alloué (collision vraie, cf. fusion P1 / "
                f"rapprochement P7).")
        self.utilises.add(cand)
        return cand
def iris_existants(texte_ttl):
    """IRI nar: déjà présents (balayage texte, AUCUNE écriture ni re-parse requis).

    Couvre les deux formes d'écriture d'une même IRI : la forme préfixée
    (nar:xxx) ET la forme pleine (<https://…/abox#xxx>), pour qu'un individu
    saisi à la main en IRI pleine soit bien dédupliqué.
    """
    nars = set(re.findall(r"\bnar:([A-Za-z0-9][A-Za-z0-9_-]*)", texte_ttl or ""))
    pleines = re.findall(r"<([^>]*#)([A-Za-z0-9][A-Za-z0-9_-]*)>",
                         texte_ttl or "")
    for base, local in pleines:
        if base == NAR:
            nars.add(local)
    return nars
# Compatibilités de nature pour le rapprochement inter-vagues (P7) : la
# réutilisation d'IRI ne vaut que si les rdf:type existants de l'individu
# sont compatibles avec la catégorie de l'extrait.
TYPES_COMPATIBLES = {
    "acteur": {CRM + c for c in ("E39_Actor", "E21_Person", "E74_Group")},
    "lieu": {CRM + "E53_Place"},
    "inscription": {CRM + "E73_Information_Object", CRMDIG + "D1_Digital_Object"},
}
NATURES_FINES = {CRM + "E21_Person": "personne", CRM + "E74_Group": "organisation"}


def charger_rapprochement(chemin_ou_texte):
    """Charge le rapprochement inter-vagues depuis l'ABox existant (P7).

    Parse le ttl existant avec rdflib (publicID = espace nar:) et renvoie
    (correspondances, notes) :
      - correspondances : dict slugify(rdfs:label) -> liste d'entrées
        {"iri": local, "types": set des rdf:type, "label": le label source}
        pour chaque individu nar: existant (un individu à labels multiples
        mappe toutes ses clés ; une même clé peut pointer plusieurs
        individus homonymes de catégories différentes — la garde de
        compatibilité départage ; le label source alimente le balayage
        difflib des suspects de quasi-doublons P3) — le rapprochement tient
        sur un vrai ABox, pas sur un regex de lignes) ;
      - notes : dict IRI local -> set des textes de notes existants
        (crm:P3_has_note et rdfs:comment), pour l'append enrichi des
        réutilisations. Accepte un chemin de fichier OU un texte ttl (le
        paramètre qui contient un saut de ligne est traité comme du texte).
    Renvoie ({}, {}) si le ttl est vide ou non parsable (premier run : rien
    à rapprocher, comportement inchangé).
    """
    if chemin_ou_texte is None:
        return {}, {}
    texte = chemin_ou_texte
    if "\n" not in str(chemin_ou_texte) and os.path.isfile(str(chemin_ou_texte)):
        with open(chemin_ou_texte, encoding="utf-8") as f:
            texte = f.read()
    if not (texte or "").strip():
        return {}, {}
    rdflib = rdflib_()
    g = rdflib.Graph()
    try:
        g.parse(data=texte, format="turtle", publicID=NAR)
    except Exception as e:  # ABox existant non parsable : jamais bloquer
        print(f"AVERTISSEMENT : rapprochement inter-vagues impossible "
              f"(ttl existant non parsé : {e}).")
        return {}, {}

    correspondances, notes = {}, {}
    nar_sujets = {s for s, _, _ in g.triples((None, rdflib.RDF.type, None))
                  if isinstance(s, rdflib.URIRef) and str(s).startswith(NAR)}
    for s in nar_sujets:
        local = str(s)[len(NAR):]
        types = {str(o) for o in g.objects(s, rdflib.RDF.type)}
        for lab in g.objects(s, rdflib.RDFS.label):
            cle = slugify(str(lab))
            if cle:
                correspondances.setdefault(cle, []).append(
                    {"iri": local, "types": types, "label": str(lab)})
        texts = {str(o).strip() for o in g.objects(
            s, rdflib.URIRef(CRM + "P3_has_note"))}
        texts |= {str(o).strip() for o in g.objects(s, rdflib.RDFS.comment)}
        notes[local] = texts
    return correspondances, notes


def suspects_quasi_doublons(donnees, correspondances, av):
    """Suspects de quasi-doublons (P3) : balayage difflib des labels.

    Après la fusion intra-extraction P1 et AVANT l'allocation : chaque
    label d'acteur/lieu/inscription de l'extraction (JAMAIS les
    événements, hors rapprochement) est comparé aux labels des individus
    nar: existants par difflib.SequenceMatcher. Un couple au ratio ≥
    SEUIL_QUASI mais de clé slugify DIFFÉRENTE (même clé = rapprochement
    P7, pas un suspect) ET de catégorie compatible (mêmes gardes que P7)
    produit un AVERTISSEMENT d'information : jamais de fusion automatique,
    l'extrait reçoit une allocation normale par EspaceSlugs. Renvoie le
    nombre de suspects émis.
    """
    if not correspondances:
        return 0
    # étiquettes existantes par catégorie compatible : une même clé peut
    # porter plusieurs individus homonymes (lieu + acteur), le suspect ne
    # vaut que si AU MOINS un individu de la clé est de catégorie
    # compatible avec l'extrait.
    par_categorie = {"acteur": [], "lieu": [], "inscription": []}
    for cle, entrees in correspondances.items():
        for e in entrees:
            for cat, types_ok in TYPES_COMPATIBLES.items():
                if e["types"] & types_ok:
                    par_categorie[cat].append((cle, e["label"]))
    vus = set()  # (label extrait, label existant) : un avertissement par couple
    for categorie, items in (("acteur", donnees["acteurs"]),
                             ("lieu", donnees["lieux"]),
                             ("inscription", donnees["inscriptions"])):
        for entree in items:
            label = entree["label"]
            cle_ext = slugify(label)
            if not cle_ext or cle_ext in correspondances:
                continue  # même clé : rapprochement P7, pas un suspect
            for cle_exi, label_exi in par_categorie[categorie]:
                if cle_exi == cle_ext:
                    continue
                ratio = difflib.SequenceMatcher(None, label, label_exi).ratio()
                if ratio < SEUIL_QUASI:
                    continue
                couple = (label, label_exi)
                if couple in vus:
                    continue
                vus.add(couple)
                av.append(
                    f"Suspect de quasi-doublon : « {label} » ≈ "
                    f"« {label_exi} » (ratio {ratio:.2f}) — à vérifier "
                    f"dans Kumu.")
    return len(vus)
ANNEE_FINALE_RE = re.compile(r"\s*\((?:[^\d)]*\d{4}[^\d)]*)\)\s*$")
def normaliser_titre(titre):
    """Normalisation de rapprochement : minuscules, accents aplatis,
    ponctuation et espaces réduits à un séparateur unique."""
    s = unicodedata.normalize("NFKD", titre or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.lower()
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return s.strip()


def titre_pour_rapprochement(label_llm):
    """Label LLM « Titre (année) » → « Titre » pour comparer aux
    inscription_titre du registre (l'année finale entre parenthèses est
    retirée du côté LLM uniquement)."""
    return ANNEE_FINALE_RE.sub("", label_llm or "").strip()
# --------------------------------------------------------------------------- #
# Appel LLM
# --------------------------------------------------------------------------- #
def appeler_llm(texte, cle, max_tentatives=3):
    """Appel chat/completions en mode json_object ; renvoie (json_str, durée, usage).

    Le modèle renvoie message.content soit en chaîne, soit en liste de blocs
    (thinking/text) : seuls les blocs texte sont concaténés. Si la réponse est
    tronquée (finish_reason=length), la tentative compte comme échouée.

    Le message utilisateur est déjà le lot d'assertions mis en forme par
    texte_assertions (table des chunks cités en tête) ; l'instruction de
    reprendre ces titres EXACTS vit dans PROMPT_SYSTEME.
    """
    payload = {
        "model": MODELE,
        "reasoning_effort": EFFORT_RAISONNEMENT,
        "messages": [
            {"role": "system", "content": PROMPT_SYSTEME},
            {"role": "user", "content": texte},
        ],
        "temperature": 0.2,
        "max_tokens": 32768,
        "response_format": {"type": "json_object"},
    }
    corps = json.dumps(payload).encode("utf-8")
    derniere = None
    for tentative in range(1, max_tentatives + 1):
        req = urllib.request.Request(
            ENDPOINT, data=corps, method="POST",
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "Authorization": f"Bearer {cle}",
            },
        )
        t0 = time.time()
        try:
            with urllib.request.urlopen(req, timeout=240) as rep:
                data = json.loads(rep.read().decode("utf-8"))
            duree = time.time() - t0
            choix = data["choices"][0]
            if choix.get("finish_reason") == "length":
                derniere = "réponse tronquée (finish_reason=length)"
                raise RuntimeError(derniere)
            contenu = choix["message"].get("content")
            if isinstance(contenu, list):  # blocs thinking/text (modèles récents)
                contenu = "".join(
                    b.get("text", "") for b in contenu
                    if isinstance(b, dict) and b.get("type") == "text")
            if not isinstance(contenu, str) or not contenu.strip():
                raise RuntimeError("message.content vide ou inattendu")
            return contenu, duree, data.get("usage", {})
        except urllib.error.HTTPError as e:
            derniere = f"HTTP {e.code} : {e.read().decode('utf-8', 'replace')[:400]}"
        except (urllib.error.URLError, KeyError, IndexError, RuntimeError) as e:
            derniere = str(e) if str(e) else repr(e)
        if tentative < max_tentatives:
            time.sleep(3 * tentative)
    raise SystemExit(f"ERREUR : appel LLM impossible après {max_tentatives} tentatives ({derniere}).")
def extraire_json(contenu):
    """Extrait l'objet JSON du contenu (tolère les clôtures ```json …```)."""
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", contenu, re.S)
    brut = m.group(1) if m else contenu.strip()
    if not brut.startswith("{"):
        d = brut.find("{")
        f = brut.rfind("}")
        if d >= 0 and f > d:
            brut = brut[d:f + 1]
    return json.loads(brut), brut
# --------------------------------------------------------------------------- #
# Extraction par sections (P5) + gleaning (P6)
# --------------------------------------------------------------------------- #
RE_TITRE_MD = re.compile(r"^#{1,6}\s+.*", re.M)


def decouper_sections(narration):
    """Découpe le texte soumis au modèle sur ses titres markdown (P5).

    Chaque section = le texte sous un titre, LE TITRE INCLUS comme contexte
    (le LLM voit « Section « <titre> » du lot d'assertions : » + le texte
    de la section). Le texte éventuel AVANT le premier titre forme une section
    d'ouverture SANS titre (titre None). Renvoie une liste de
    (titre_ou_None, texte_de_la_section).
    """
    bornes = [(m.start(), m.group(0).strip()) for m in RE_TITRE_MD.finditer(narration)]
    if not bornes:
        return [(None, narration)]
    sections = []
    debut_texte = 0
    if bornes[0][0] > 0 and narration[:bornes[0][0]].strip():
        # texte avant le premier titre : section d'ouverture sans titre
        sections.append((None, narration[:bornes[0][0]]))
    for i, (pos, titre) in enumerate(bornes):
        fin = bornes[i + 1][0] if i + 1 < len(bornes) else len(narration)
        sections.append((titre, narration[pos:fin]))
    return sections


def message_section(titre, texte):
    """Message utilisateur d'une section (P5) : titre en contexte en tête."""
    if titre:
        return f"Section « {titre} » du lot d'assertions :\n\n{texte}"
    return ("Section d'ouverture (avant le premier titre) du lot d'assertions :\n\n"
            + texte)
def decouper_cache_sections(contenu):
    """Re-découpe le contenu du cache P4 en mode sections (P5) : un objet
    JSON par section, dans l'ordre (les JSON bruts des sections sont
    concaténés séparés par un saut de ligne). Renvoie la liste des objets
    ou None si le découpage échoue (contenu inadapté : mauvais nombre
    d'objets, JSON cassé, etc. — le LLM sera rappelé)."""
    objets = []
    reste = (contenu or "").strip()
    decoder = json.JSONDecoder()
    while reste:
        reste = reste.lstrip()
        if not reste:
            break
        try:
            obj, fin = decoder.raw_decode(reste)
        except ValueError:
            return None
        if not isinstance(obj, dict):
            return None
        objets.append(obj)
        reste = reste[fin:]
    return objets or None


def assembler_extractions(donnees_liste):
    """ASSEMBLAGE des résultats des sections (P5) : concatène les listes
    (acteurs, lieux, inscriptions, événements, propositions) ; le champ
    narrative de la PREMIÈRE extraction l'emporte. La fusion P1 est
    exécutée en aval sur l'assemblage (c'est elle qui dédoublonne les
    entités citées par plusieurs sections)."""
    if not donnees_liste:
        return None
    if len(donnees_liste) == 1:
        return donnees_liste[0]
    premiere = donnees_liste[0]
    assemblage = {**premiere}
    for cle in ("acteurs", "lieux", "inscriptions", "evenements", "propositions"):
        assemblage[cle] = list(premiere.get(cle) or [])
        for d in donnees_liste[1:]:
            assemblage[cle].extend(d.get(cle) or [])
    return assemblage
def appeler_gleaning(texte, cle, donnees_principales, av, max_tentatives=3):
    """Relance gleaning (P6) : « qu'as-tu manqué » après l'extraction
    principale en PASSE UNIQUE.

    system : PROMPT_GLEANING ; user : le JSON déjà extrait + le texte du
    lot d'assertions. La réponse passe par extraire_json/normaliser en amont
    (l'appelant), puis est CONCATÉNÉE au résultat principal AVANT la fusion
    P1. La réponse n'est PAS cachée (elle se repaye à chaque --gleaning).
    Renvoie (contenu_brut, durée, usage) comme appeler_llm.
    """
    json_extrait = json.dumps(donnees_principales, ensure_ascii=False, indent=2)
    payload = {
        "model": MODELE,
        "reasoning_effort": EFFORT_RAISONNEMENT,
        "messages": [
            {"role": "system", "content": PROMPT_GLEANING},
            {"role": "user", "content":
                "Extraction déjà faite :\n" + json_extrait
                + "\n\nLot d'assertions :\n" + texte},
        ],
        "temperature": 0.2,
        "max_tokens": 32768,
        "response_format": {"type": "json_object"},
    }
    corps = json.dumps(payload).encode("utf-8")
    derniere = None
    for tentative in range(1, max_tentatives + 1):
        req = urllib.request.Request(
            ENDPOINT, data=corps, method="POST",
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "Authorization": f"Bearer {cle}",
            },
        )
        t0 = time.time()
        try:
            with urllib.request.urlopen(req, timeout=240) as rep:
                data = json.loads(rep.read().decode("utf-8"))
            duree = time.time() - t0
            choix = data["choices"][0]
            if choix.get("finish_reason") == "length":
                derniere = "réponse tronquée (finish_reason=length)"
                raise RuntimeError(derniere)
            contenu = choix["message"].get("content")
            if isinstance(contenu, list):  # blocs thinking/text
                contenu = "".join(
                    b.get("text", "") for b in contenu
                    if isinstance(b, dict) and b.get("type") == "text")
            if not isinstance(contenu, str) or not contenu.strip():
                raise RuntimeError("message.content vide ou inattendu")
            return contenu, duree, data.get("usage", {})
        except urllib.error.HTTPError as e:
            derniere = f"HTTP {e.code} : {e.read().decode('utf-8', 'replace')[:400]}"
        except (urllib.error.URLError, KeyError, IndexError, RuntimeError) as e:
            derniere = str(e) if str(e) else repr(e)
        if tentative < max_tentatives:
            time.sleep(3 * tentative)
    # le gleaning est un COMPLÉMENT : un échec n'arrête pas l'extraction
    av.append(f"Gleaning (P6) impossible après {max_tentatives} tentatives "
              f"({derniere}) — extraction principale conservée seule.")
    return None, None, {}
def champ(d, *cles):
    for c in cles:
        v = d.get(c) if isinstance(d, dict) else None
        if isinstance(v, str) and v.strip():
            return v.strip()
        if isinstance(v, (int, float)):
            return v
    return ""
def normaliser_extraction(data, avertissements):
    """Valide et normalise : QUE du vocabulaire autorisé, aucune classe git."""
    if not isinstance(data, dict):
        raise SystemExit("ERREUR : JSON LLM inattendu (objet attendu).")

    acteurs, lieux, inscriptions, evenements, propositions = [], [], [], [], []
    # Acteurs (E39, typage fin E21/E74 par le champ « nature »)
    for a in data.get("acteurs") or []:
        if not isinstance(a, dict) or not champ(a, "label"):
            continue
        nature = champ(a, "nature")
        nature = nature.lower() if isinstance(nature, str) else ""
        if nature and nature not in NATURES_ACTEUR:
            avertissements.append(f"Nature d'acteur inconnue « {nature} » "
                                  f"({champ(a, 'label')}) → E39_Actor.")
        classe = NATURES_ACTEUR.get(nature)
        acteurs.append({"slug": champ(a, "slug") or champ(a, "label"),
                        "label": champ(a, "label"), "note": champ(a, "note", "description"),
                        "classe": classe})
    # Lieux (E53)
    for l in data.get("lieux") or []:
        if not isinstance(l, dict) or not champ(l, "label"):
            continue
        lieux.append({"slug": champ(l, "slug") or champ(l, "label"),
                      "label": champ(l, "label"), "note": champ(l, "note", "description")})
    # Inscriptions (E73 / D1) — type validé contre le thésaurus exact
    for i in data.get("inscriptions") or []:
        if not isinstance(i, dict) or not champ(i, "label"):
            continue
        t = champ(i, "type")
        if t not in TYPES_INSCRIPTION:
            if t:
                avertissements.append(f"Type d'inscription inconnu « {t} » → thsna:Document.")
            t = "Document"
        sujets = [s.strip() for s in (i.get("sujets") or []) if isinstance(s, str) and s.strip()]
        inscriptions.append({"slug": champ(i, "slug") or champ(i, "label"),
                             "label": champ(i, "label"), "type": t,
                             "note": champ(i, "note", "description"),
                             "numerique": bool(i.get("numerique", False)),
                             "sujets": sujets})
    # Événements (nar:Event ≡ E5)
    for e in data.get("evenements") or []:
        if not isinstance(e, dict) or not champ(e, "label"):
            continue
        parts = []
        for p in e.get("participants") or []:
            if isinstance(p, dict) and champ(p, "acteur_slug"):
                role = champ(p, "role")
                if role not in ROLES_NARRATIFS:
                    if role:
                        avertissements.append(f"Rôle inconnu « {role} » → thnar:{ROLE_DEFAUT}.")
                    role = ROLE_DEFAUT
                parts.append({"acteur_slug": champ(p, "acteur_slug"), "role": role})
        entites = [s.strip() for s in (e.get("entites") or []) if isinstance(s, str) and s.strip()]
        evenements.append({
            "slug": champ(e, "slug") or champ(e, "label"),
            "label": champ(e, "label"), "description": champ(e, "description", "note"),
            "date_debut": champ(e, "date_debut"), "date_fin": champ(e, "date_fin"),
            "lieu_slug": champ(e, "lieu_slug"),
            "participants": parts, "entites": entites,
            "presente_avant": champ(e, "presente_avant"),
            "cause": champ(e, "cause"),
        })
    # Propositions (réifiées) — prédicat validé
    for pr in data.get("propositions") or []:
        if not isinstance(pr, dict) or not champ(pr, "label"):
            continue
        pred = champ(pr, "predicat")
        if pred not in PREDICATS_PROPOSITION:
            if pred:
                avertissements.append(f"Prédicat inconnu « {pred} » → {PREDICAT_DEFAUT}.")
            pred = PREDICAT_DEFAUT
        propositions.append({
            "slug": champ(pr, "slug") or champ(pr, "label"),
            "label": champ(pr, "label"), "texte": champ(pr, "texte", "description"),
            "event_sujet": champ(pr, "event_sujet"),
            "predicat": pred, "objet_slug": champ(pr, "objet_slug"),
            "source_slug": champ(pr, "source_slug"),
            "chunk_key": champ(pr, "chunk_key"),
        })
    narrative = data.get("narrative") if isinstance(data.get("narrative"), dict) else {}
    narrative = {
        "titre": champ(narrative, "titre") or "Récit de la vague",
        "description": champ(narrative, "description"),
        "lieu_principal_slug": champ(narrative, "lieu_principal_slug"),
    }
    return {"narrative": narrative, "acteurs": acteurs, "lieux": lieux,
            "inscriptions": inscriptions, "evenements": evenements,
            "propositions": propositions}
# --------------------------------------------------------------------------- #
# Fusion intra-extraction (P1) : deux entités de la même vague partageant la
# clé slugify(label) sont un seul et même individu
# --------------------------------------------------------------------------- #
def fusionner_notes(notes):
    """Notes dédupliquées (comparaison exacte après strip) puis concaténées
    en une seule note (séparateur « — »)."""
    vues, propres = set(), []
    for n in notes:
        if not n:
            continue
        cle = n.strip()
        if cle not in vues:
            vues.add(cle)
            propres.append(cle)
    return " — ".join(propres)


def fusionner_intra(donnees, av, fusions):
    """Fusion intra-extraction (P1) par clé slugify(label), en place.

    Acteurs, lieux, inscriptions et événements de la MÊME extraction
    partageant la clé fusionnent. Chaque fusion est consignée dans la liste
    « fusions » (une ligne par fusion : labels concernés).
    """
    # -- acteurs : vote majoritaire sur la nature, notes fusionnées --
    par_cle = {}
    for a in donnees["acteurs"]:
        par_cle.setdefault(slugify(a["label"]), []).append(a)
    acteurs_fusionnes = []
    for cle, groupe in par_cle.items():
        if len(groupe) == 1:
            acteurs_fusionnes.append(groupe[0])
            continue
        premier = groupe[0]
        votes = {}
        for a in groupe:
            if a.get("classe") in NATURES_ACTEUR.values():
                votes[a["classe"]] = votes.get(a["classe"], 0) + 1
        if len(votes) > 1:
            classes = sorted(votes.items(), key=lambda kv: (-kv[1], kv[0]))
            if classes[0][1] == classes[1][1]:
                av.append(f"Fusion d'acteurs « {premier['label']} » : vote de "
                          f"nature à égalité, nature de la première entrée "
                          f"({premier.get('classe') or 'E39_Actor'}) retenue.")
            premier["classe"] = classes[0][0] if classes[0][1] > classes[1][1] \
                else premier.get("classe")
        premier["note"] = fusionner_notes(a.get("note") or "" for a in groupe)
        labels = [a["label"] for a in groupe]
        fusions.append(f"acteur « {premier['label']} » : fusion intra-vague de {labels}.")
        acteurs_fusionnes.append(premier)
    donnees["acteurs"] = acteurs_fusionnes

    # -- lieux --
    par_cle = {}
    for l in donnees["lieux"]:
        par_cle.setdefault(slugify(l["label"]), []).append(l)
    lieux_fusionnes = []
    for cle, groupe in par_cle.items():
        if len(groupe) == 1:
            lieux_fusionnes.append(groupe[0])
            continue
        premier = groupe[0]
        premier["note"] = fusionner_notes(l.get("note") or "" for l in groupe)
        labels = [l["label"] for l in groupe]
        fusions.append(f"lieu « {premier['label']} » : fusion intra-vague de {labels}.")
        lieux_fusionnes.append(premier)
    donnees["lieux"] = lieux_fusionnes

    # -- événements : participants dédupliqués par couple (acteur, rôle),
    #    sujets (entités) par union --
    par_cle = {}
    for e in donnees["evenements"]:
        par_cle.setdefault(slugify(e["label"]), []).append(e)
    evenements_fusionnes = []
    for cle, groupe in par_cle.items():
        if len(groupe) == 1:
            evenements_fusionnes.append(groupe[0])
            continue
        premier = groupe[0]
        premier["description"] = fusionner_notes(
            e.get("description") or "" for e in groupe)
        vus, parts = set(), []
        for e in groupe:
            for part in e["participants"]:
                k = (part["acteur_slug"], part["role"])
                if k not in vus:
                    vus.add(k)
                    parts.append(part)
        premier["participants"] = parts
        entites = list(dict.fromkeys(
            s for e in groupe for s in e.get("entites") or []))
        premier["entites"] = entites
        labels = [e["label"] for e in groupe]
        fusions.append(f"événement « {premier['label']} » : fusion intra-vague de {labels}.")
        evenements_fusionnes.append(premier)
    donnees["evenements"] = evenements_fusionnes


def fusionner_inscriptions(donnees, av, fusions, ids=None):
    """Fusion intra-extraction des inscriptions (P1), appelée depuis resoudre
    APRÈS le rapprochement Zotero : la clé de fusion est la clé Zotero en
    priorité (quand le raccord Zotero a apparié), sinon le titre
    normalisé avec l'année finale retirée. Les entrées éliminées voient leur
    slug remappé (ids) vers l'IRI de l'entrée gardée : les références ultérieures
    (source_slug des propositions, sujets) pointent le bon individu."""
    par_cle = {}
    for i in donnees["inscriptions"]:
        if i.get("zotero_inscription_key"):
            cle = f"zotero:{i['zotero_inscription_key']}"
        else:
            cle = "titre:" + normaliser_titre(titre_pour_rapprochement(i["label"]))
        par_cle.setdefault(cle, []).append(i)
    fusionnes = []
    for cle, groupe in par_cle.items():
        garde = groupe[0]
        for redondante in groupe[1:]:
            if ids is not None and redondante.get("slug"):
                ids[redondante["slug"]] = garde["iri"]
        if len(groupe) == 1:
            fusionnes.append(garde)
            continue
        garde["note"] = fusionner_notes(i.get("note") or "" for i in groupe)
        garde["sujets"] = list(dict.fromkeys(
            s for i in groupe for s in i.get("sujets") or []))
        labels = [i["label"] for i in groupe]
        fusions.append(f"inscription « {garde['label']} » : fusion "
                       f"intra-vague de {labels}.")
        fusionnes.append(garde)
    donnees["inscriptions"] = fusionnes
# --------------------------------------------------------------------------- #
# Résolution des slugs → IRI uniques
# --------------------------------------------------------------------------- #
def resoudre(donnees, espace, av, registre=None, ordre_registre=None,
             rapprochement=None, fusions=None, reutilisations=None):
    """Attribue un IRI unique à chaque entrée et traduit toutes les références.

    Ordre de résolution : fusion intra-extraction P1 (faite en amont par
    fusionner_intra, inscriptions par fusionner_inscriptions ci-dessous),
    puis rapprochement inter-vagues P7 (réutilisation d'IRI, portée acteurs,
    lieux, inscriptions — JAMAIS les événements), puis allocation par
    EspaceSlugs en dernier recours (suffixe -2 sur collision résiduelle
    vraie uniquement), puis dédup des propositions P2.

    Raccord Zotero (registre des chunks du cache chunk.json) :
      - chaque inscription LLM appariée par titre à une inscription_titre du
        registre porte sa clé Zotero (« zotero_key ») ;
      - les inscriptions du registre NON appariées sont ÉMISES comme
        individus à part (miroir complet : toute inscription du registre vit
        dans l'ABox) ;
      - chaque proposition doit porter une chunk_key dans le registre,
        sinon elle est REJETÉE (doctrine : sans chunk, pas de proposition
        sourcée) ;
      - les IRI des chunks (chunk-<clémin>) et identifiants (id-<clémin>)
      Zotero passent par l'espace de slugs : unicité et idempotence contre
      le fichier existant (append pur).

    rapprochement : (correspondances, notes) de charger_rapprochement
    (P7). reutilisations : liste remplie ici, bilan du main.
    """
    ids = {}  # slug LLM -> IRI (sans le préfixe nar:)
    registre = registre or {}
    ordre_registre = ordre_registre or list(registre)
    correspondances, notes_existantes = rapprochement or ({}, {})
    reutilisations = [] if reutilisations is None else reutilisations

    def iri_de(base):
        return espace.unique(base)

    def rapprocher(entree, categorie):
        """Rapprochement inter-vagues (P7) : IRI réutilisé, sinon None.

        Portée : acteurs, lieux, inscriptions (les événements ne sont JAMAIS
        rapprochés). Garde de compatibilité de nature : seuls les rdf:type
        existants compatibles avec la catégorie ouvrent la réutilisation ;
        une correspondance de label inter-catégories produit un
        AVERTISSEMENT et retombe sur l'allocation normale. Un individu
        réutilisé n'est pas redéclaré (aucun rdf:type, aucun rdfs:label,
        aucune seconde nar:deVague) ; une note nouvelle est appendée
        (réutilisation enrichie), une note déjà présente est ignorée.
        """
        cibles = correspondances.get(slugify(entree["label"])) or []
        compatible = next(
            (c for c in cibles if c["types"] & TYPES_COMPATIBLES[categorie]),
            None)
        if cibles and not compatible:
            av.append(f"{categorie} « {entree['label']} » : individu(s) "
                      f"existant(s) de même nom mais de catégorie "
                      f"incompatible — allocation normale, pas de "
                      f"réutilisation d'IRI.")
            return None
        if not compatible:
            return None
        iri = compatible["iri"]
        entree["reutilise"] = True
        entree["note_append"] = None
        # nature divergente (personne contre organisation) : AVERTISSEMENT,
        # jamais un second rdf:type
        if (categorie == "acteur"
                and entree.get("classe") in NATURES_ACTEUR.values()):
            extraite = {v: k for k, v in NATURES_ACTEUR.items()}[entree["classe"]]
            existantes = {NATURES_FINES[t] for t in compatible["types"]
                          if t in NATURES_FINES}
            if len(existantes) == 1 and extraite not in existantes:
                av.append(f"Acteur « {entree['label']} » réutilisé "
                          f"(nar:{iri}) : nature divergente ({extraite} "
                          f"contre {'/'.join(sorted(existantes))}) — aucun "
                          f"second rdf:type émis.")
        # note nouvelle : append en rdfs:comment (réutilisation enrichie) ;
        # note déjà présente à l'identique : ignorée silencieusement
        note = (entree.get("note") or "").strip()
        if note and note not in notes_existantes.get(iri, set()):
            entree["note_append"] = note
        reutilisations.append(
            {"categorie": categorie, "label": entree["label"], "iri": iri,
             "enrichie": bool(entree["note_append"])})
        return iri

    def enregistrer(entree, iri):
        """ids : le slug de l'entrée ET les alias de fusion P1 -> même IRI."""
        entree["iri"] = ids[entree["slug"]] = iri
        for alias in entree.get("slug_aliases") or []:
            ids.setdefault(alias, iri)

    for a in donnees["acteurs"]:
        enregistrer(a, rapprocher(a, "acteur") or iri_de(a["slug"]))
    for l in donnees["lieux"]:
        enregistrer(l, rapprocher(l, "lieu") or iri_de(l["slug"]))
    for i in donnees["inscriptions"]:
        enregistrer(i, rapprocher(i, "inscription") or iri_de(i["slug"]))
    # les événements ne réutilisent JAMAIS un IRI inter-vagues : propre à sa
    # vague (convention deVague, falls_within) ; collision d'IRI résiduelle
    # → suffixe -2 par EspaceSlugs, avec AVERTISSEMENT.
    for e in donnees["evenements"]:
        enregistrer(e, iri_de(e["slug"]))

    # -- Raccord Zotero : appariement par titre inscriptions LLM <-> registre.
    par_titre = {}
    for cle_chunk, assertion in registre.items():
        t = normaliser_titre(assertion.get("inscription_titre") or "")
        if t and t not in par_titre:
            par_titre[t] = cle_chunk
    apparies = {}  # clé inscription registre -> IRI de l'inscription ABox
    for i in donnees["inscriptions"]:
        titre_cmp = titre_pour_rapprochement(i["label"])
        cle_chunk = par_titre.get(normaliser_titre(titre_cmp))
        i["zotero_key"] = None
        i["zotero_inscription_key"] = None
        i["zotero_id_iri"] = None
        if cle_chunk:
            assertion = registre[cle_chunk]
            i["zotero_inscription_key"] = assertion.get("inscription_key")
            if assertion.get("inscription_key") not in apparies:
                apparies[assertion.get("inscription_key")] = i["iri"]
                i["zotero_key"] = assertion.get("inscription_key")
            else:
                av.append(f"Inscription « {i['label']} » : inscription Zotero "
                          f"{assertion.get('inscription_key')} déjà appariée, miroir non dupliqué.")
        elif registre:
            av.append(f"Inscription « {i['label']} » : aucune inscription du "
                      f"registre Zotero ne porte ce titre.")

    # Fusion P1 des inscriptions MAINTENANT : la clé Zotero est connue
    # (priorité), les références (sujets, source_slug) ne sont pas encore
    # traduites — les entrées éliminées voient leur slug remappé vers l'IRI
    # de l'entrée gardée.
    fusionner_inscriptions(donnees, av, fusions if fusions is not None else [],
                           ids=ids)

    def ref(slug):
        return ids.get((slug or "").strip(), "")

    # nettoyage des références non résolues (le LLM doit être cohérent)
    for i in donnees["inscriptions"]:
        i["sujets_iri"] = list(dict.fromkeys(ref(s) for s in i["sujets"] if ref(s)))
        perdus = [s for s in i["sujets"] if not ref(s)]
        if perdus:
            av.append(f"Inscription « {i['label']} » : sujets inconnus ignorés {perdus}.")
    for e in donnees["evenements"]:
        e["lieu_iri"] = ref(e["lieu_slug"]) or None
        e["participants_ok"] = []
        vus = set()
        for part in e["participants"]:
            r = ref(part["acteur_slug"])
            if not r:
                av.append(f"Événement « {e['label']} » : participant inconnu « {part['acteur_slug']} » ignoré.")
            elif (r, part["role"]) in vus:
                av.append(f"Événement « {e['label']} » : doublon ({r}, {part['role']}) ignoré.")
            else:
                vus.add((r, part["role"]))
                e["participants_ok"].append({"acteur_iri": r, "role": part["role"]})
        e["entites_iri"] = list(dict.fromkeys(ref(s) for s in e["entites"] if ref(s)))
        e["presente_avant_iri"] = None
        if e["presente_avant"]:
            r = ref(e["presente_avant"])
            if r:
                e["presente_avant_iri"] = r
            else:
                av.append(f"Événement « {e['label']} » : présente_avant inconnu ignoré.")
        e["cause_iri"] = None
        if e["cause"]:
            r = ref(e["cause"])
            if r:
                e["cause_iri"] = r
            else:
                av.append(f"Événement « {e['label']} » : cause inconnue ignorée.")
    propositions_ok = []
    for pr in donnees["propositions"]:
        sujet, objet = ref(pr["event_sujet"]), ref(pr["objet_slug"])
        if not sujet or not objet:
            av.append(f"Proposition « {pr['label']} » ignorée (sujet/objet non résolu).")
            continue
        cle_chunk = (pr.get("chunk_key") or "").strip()
        if registre:
            # raccord actif : sans chunk dans le registre, pas de
            # proposition sourcée (doctrine). Sans --chunks (registre
            # vide), comportement inchangé : la validation est sautée.
            if not cle_chunk:
                av.append(f"Proposition « {pr['label']} » REJETÉE : chunk_key absent "
                          "(doctrine : sans chunk, pas de proposition sourcée).")
                continue
            if cle_chunk not in registre:
                av.append(f"Proposition « {pr['label']} » REJETÉE : chunk_key « {cle_chunk} » "
                          "hors registre (chip pointant un chunk hors registre).")
                continue
        propositions_ok.append({**pr, "iri": espace.unique(pr["slug"]),
                                "sujet_iri": sujet, "objet_iri": objet,
                                "chunk_key": cle_chunk or None,
                                "chunk_keys": [cle_chunk] if cle_chunk else [],
                                "source_iri": ref(pr["source_slug"]) or None})
    donnees["propositions"] = propositions_ok
    donnees["narrative"]["lieu_principal_iri"] = ref(donnees["narrative"]["lieu_principal_slug"]) or None
    # IRI dérivés : ils passent par l'espace de slugs comme les autres,
    # l'unicité est donc garantie contre le fichier existant (append pur).
    sv = slug_vague(espace.id_vague)
    donnees["iri_narrative"] = espace.unique(f"narrative-{sv}")
    donnees["iri_chunk"] = espace.unique(f"chunk-{sv}")
    donnees["iri_vague"] = espace.unique(sv)
    for e in donnees["evenements"]:
        b1, _, _ = parse_span(e["date_debut"], e["date_fin"])
        e["iri_ts"] = espace.unique(f"ts-{e['iri']}") if b1 else None
    roles_emis = {}
    for e in donnees["evenements"]:
        for part in e["participants_ok"]:
            role_frag = slugify(part["role"])
            if role_frag not in roles_emis:
                roles_emis[role_frag] = espace.unique(f"role-{role_frag}-{sv}")
            part["iri_role"] = roles_emis[role_frag]
            part["iri_part"] = espace.unique(
                f"part-{e['iri']}-{part['acteur_iri']}-{role_frag}")

    # -- Raccord Zotero : inscriptions du registre NON appariées à une
    #    inscription LLM → émises comme individus à part (miroir complet :
    #    toute inscription et tout chunk du registre vivent dans l'ABox).
    donnees["inscriptions_registre"] = []
    for cle_chunk in ordre_registre:
        assertion = registre[cle_chunk]
        cle_inscr = assertion.get("inscription_key")
        if cle_inscr in apparies:
            continue
        titre = assertion.get("inscription_titre") or cle_inscr
        base = slugify(titre) or slugify(f"inscription-{cle_inscr}")
        t = assertion.get("inscription_type")
        if t and t not in TYPES_INSCRIPTION:
            av.append(f"Type Narragora « {t} » (inscription Zotero {cle_inscr}) "
                      f"inconnu du thésaurus → thsna:Document.")
            t = "Document"
        donnees["inscriptions_registre"].append({
            "iri": espace.unique(base),
            "label": titre,
            "type": t or "Document",
            "note": "inscription citée par les chunks Zotero de la vague",
            "zotero_key": cle_inscr,
        })
        apparies[cle_inscr] = donnees["inscriptions_registre"][-1]["iri"]

    # -- Raccord Zotero : IRI des chunks (chunk-<clémin>) et de l'IRI
    #    d'inscription de chaque assertion du registre ; identifiants E42
    #    (id-<clémin>) par item Zotero peuplé. Tout passe par EspaceSlugs :
    #    l'IRI résolu (potentiellement suffixé -2, -3 … en cas de collision
    #    avec le fichier existant) est REPARTI partout (inscription, chunk,
    #    proposition), jamais recalculé à l'émission.
    donnees["zotero"] = {
        "chunks": [],       # émission : une par assertion du registre
        "identifiants": [],    # émission : un nœud E42 par item Zotero peuplé
        "inscription_iri": {},  # clé inscription -> IRI de l'individu ABox
        "id_iri": {},           # clé item -> IRI du nœud E42
        "chunk_iri": {},         # clé chunk -> IRI du :TextChunk
    }
    deja_ids = set()
    for cle_chunk in ordre_registre:
        assertion = registre[cle_chunk]
        cle_min = (cle_chunk or "").lower()
        cle_inscr = assertion.get("inscription_key")
        inscription_iri = apparies.get(cle_inscr)
        if inscription_iri:
            donnees["zotero"]["inscription_iri"][cle_inscr] = inscription_iri
        chunk_iri = espace.unique(f"chunk-{cle_min}")
        donnees["zotero"]["chunk_iri"][cle_chunk] = chunk_iri
        donnees["zotero"]["chunks"].append({
            "cle": cle_chunk, "cle_min": cle_min, "iri": chunk_iri,
            "titre": assertion.get("chunk_titre") or f"Chunk {cle_chunk}",
            "inscription_titre": assertion.get("inscription_titre") or "",
            "citation": assertion.get("citation") or "",
            "localisation": assertion.get("localisation") or "",
            "inscription_iri": inscription_iri,
        })
        # nœud identifiant par ITEM Zotero peuplé (inscription appariée ou
        # émise, chaque chunk) : inscription d'abord, chunk ensuite
        for cle_item in (cle_inscr, cle_chunk):
            if not cle_item or cle_item.lower() in deja_ids:
                continue
            deja_ids.add(cle_item.lower())
            id_iri = espace.unique(f"id-{cle_item.lower()}")
            donnees["zotero"]["id_iri"][cle_item] = id_iri
            donnees["zotero"]["identifiants"].append({
                "cle": cle_item, "cle_min": cle_item.lower(),
                "iri": id_iri,
                "uri": assertion.get("inscription_uri") if cle_item == cle_inscr
                else assertion.get("chunk_uri"),
            })
    # IRI des nœuds identifiants des inscriptions (pour le P48 à l'émission)
    for i in donnees["inscriptions"]:
        if i.get("zotero_key") and i["zotero_key"] in donnees["zotero"]["id_iri"]:
            i["zotero_id_iri"] = donnees["zotero"]["id_iri"][i["zotero_key"]]
    for i in donnees.get("inscriptions_registre", []):
        if i.get("zotero_key") and i["zotero_key"] in donnees["zotero"]["id_iri"]:
            i["zotero_id_iri"] = donnees["zotero"]["id_iri"][i["zotero_key"]]
    # IRI des chunks des propositions (pour le :hasChunk à l'émission)
    for pr in donnees["propositions"]:
        pr["chunk_iri"] = donnees["zotero"]["chunk_iri"].get(pr.get("chunk_key"))

    # -- Dédup des propositions (P2) : clé (IRI sujet, prédicat, IRI objet)
    #    sur les propositions de l'extraction courante, intra-extraction
    #    uniquement (aucun rapprochement contre l'ABox existante). Rejet
    #    explicite sujet = objet. Les doublons fusionnent : tous les
    #    chunk_key deviennent autant de :hasChunk sur la proposition
    #    unique ; notes fusionnées comme en P1.
    dedup = {}
    for pr in donnees["propositions"]:
        if pr["sujet_iri"] == pr["objet_iri"]:
            av.append(f"Proposition « {pr['label']} » ÉCARTÉE : sujet = objet "
                      f"(nar:{pr['sujet_iri']}).")
            continue
        cle = (pr["sujet_iri"], pr["predicat"], pr["objet_iri"])
        if cle in dedup:
            garde = dedup[cle]
            garde["chunk_keys"] = list(dict.fromkeys(
                (garde.get("chunk_keys") or [])
                + (pr.get("chunk_keys") or [])))
            garde["texte"] = fusionner_notes(
                [garde.get("texte") or "", pr.get("texte") or ""])
            garde["chunks_iri"] = list(dict.fromkeys(
                (garde.get("chunks_iri") or [])
                + (pr.get("chunks_iri") or [])))
            av.append(f"Proposition « {pr['label']} » : doublon (sujet, "
                      f"prédicat, objet) fusionné dans « {garde['label']} » "
                      f"(chunks cumulés sur la proposition unique).")
        else:
            dedup[cle] = pr
    donnees["propositions"] = list(dedup.values())
    # :hasChunk par chunk_key cumulé (dédup P2) : un chunk IRI par
    # clé, ordre stable, jamais recalculé à l'émission.
    for pr in donnees["propositions"]:
        pr["chunks_iri"] = list(dict.fromkeys(
            donnees["zotero"]["chunk_iri"].get(k)
            for k in (pr.get("chunk_keys") or []) if k))
    return donnees, ids
# --------------------------------------------------------------------------- #
# Émission du bloc TTL (append)
# --------------------------------------------------------------------------- #
def emettre_bloc(donnees, id_vague, chemin_source, date_jour, declarer_devague=True):
    """Construit le bloc TTL de la vague (chaîne), conforme au squelette."""
    note_narration = donnees["narrative"]["description"] or donnees["narrative"]["titre"]
    lignes = []
    p = lignes.append

    p("")
    p(f"# =========== VAGUE {id_vague} (ajouts du {date_jour}) ===========")
    p(f"# Généré par individu.py depuis {os.path.basename(chemin_source)}")
    p(f"# (extraction LLM {MODELE}). Mode strictement additif : rien n'est réécrit ni retiré.")
    p("# Convention de vague : chaque NOUVEL individu ci-dessous porte nar:deVague ;")
    p("# les individus RÉUTILISÉS d'une vague antérieure (rapprochement P7) ne sont pas")
    p("# redéclarés — seule une note nouvelle peut leur être appendée. Les")
    p(f"# événements et périodes tombent en plus dans nar:{donnees['iri_vague']} (crm:E4_Period).")
    p("# Préfixes de thésaurus locaux à la vague (aucune classe git, cf. module git-crm) :")
    p("@prefix thnar: <http://example.org/sna-ant/thesaurus/narratif#> .")
    p("@prefix thsna: <http://example.org/sna-ant/thesaurus/sna-ant#> .")

    # --- propriété d'annotation de vague (maison, aucune contrainte CRM) ---
    if declarer_devague:
        p("")
        p("# --- Annotation de vague (propriété maison, cf. docstring du script) ---")
        p("nar:deVague a owl:AnnotationProperty ;")
        p('    rdfs:label "vague d\'ajout"@fr ;')
        p('    rdfs:comment "Portée par chaque NOUVEL individu ajouté par une vague ; valeur = l\'identifiant de vague (ex. \\"vague 1\\"). Convention de individu.py, vérifiable par verifier-individus.py ; un individu réutilisé d\'une vague antérieure garde l\'annotation de sa vague d\'origine."@fr .')

    def ann():
        return f'    nar:deVague "{ttl_escape(id_vague)}"^^xsd:string'

    # --- Période de vague (E4) ---
    p("")
    p("# --- Période de la vague (E4) ---")
    p(f"nar:{donnees['iri_vague']} a crm:E4_Period ;")
    p(f'    rdfs:label "{ttl_escape(id_vague)}"@fr ;')
    p(f'    rdfs:comment "Période de saisie additive correspondant à la {ttl_escape(id_vague)} (script individu.py, {date_jour})."@fr ;')
    p(f'    crm:P3_has_note "{ttl_escape(note_narration)}"@fr ;')
    p(f"{ann()} .")

    # --- Acteurs (E21/E74, typage fin par « nature » ; E39 pour les hérités) ---
    # Un acteur RÉUTILISÉ (rapprochement P7) n'est pas redéclaré : aucune
    # ligne ici. Seule une note nouvelle (réutilisation enrichie) est
    # appendée en rdfs:comment — additif pur, jamais de triplet retiré.
    acteurs = donnees["acteurs"]
    p("")
    p("# ---------------------------------------------------------------------------")
    p("# Acteurs (E21_Person / E74_Group ; E39_Actor pour les vagues antérieures)")
    p("# ---------------------------------------------------------------------------")
    for a in acteurs:
        if a.get("reutilise"):
            if a.get("note_append"):
                p(f"nar:{a['iri']} rdfs:comment \"{ttl_escape(a['note_append'])}\"@fr .")
                p("")
            continue
        p(f"nar:{a['iri']} a crm:{a.get('classe') or 'E39_Actor'} ;")
        p(f'    rdfs:label "{ttl_escape(a["label"])}"@fr ;')
        if a["note"]:
            p(f'    rdfs:comment "{ttl_escape(a["note"])}"@fr ;')
        p(f"{ann()} .")
        p("")

    # --- Événements (nar:Event ≡ E5) ---
    p("# ---------------------------------------------------------------------------")
    p("# Événements (nar:Event ≡ E5)")
    p("# ---------------------------------------------------------------------------")
    for e in donnees["evenements"]:
        iri = e["iri"]
        p(f"nar:{iri} a :Event ;")
        p(f'    rdfs:label "{ttl_escape(e["label"])}"@fr ;')
        if e["description"]:
            p(f'    rdfs:comment "{ttl_escape(e["description"])}"@fr ;')
            p(f'    :hasDescription "{ttl_escape(e["description"])}"^^xsd:string ;')
        if e["lieu_iri"]:
            p(f"    crm:P7_took_place_at nar:{e['lieu_iri']} ;")
        b1, b2, _lab = parse_span(e["date_debut"], e["date_fin"])
        if b1:
            p(f"    crm:P4_has_time-span nar:{e['iri_ts']} ;")
        p(f"    :partOfNarrative nar:{donnees['iri_narrative']} ;")
        for part in e["participants_ok"]:
            p(f"    :hadParticipant nar:{part['iri_part']} ;")
        for ent in e["entites_iri"]:
            p(f"    :hasEntity nar:{ent} ;")
        if e["presente_avant_iri"]:
            p(f"    :isPresentedBefore nar:{e['presente_avant_iri']} ;")
        if e["cause_iri"]:
            p(f"    :causallyDependsOn nar:{e['cause_iri']} ;")
        p(f"    crm:P10_falls_within nar:{donnees['iri_vague']} ;")
        p(f"{ann()} .")
        p("")

    # --- Lieux (E53) ---
    p("# ---------------------------------------------------------------------------")
    p("# Lieux (E53)")
    p("# ---------------------------------------------------------------------------")
    for l in donnees["lieux"]:
        if l.get("reutilise"):
            if l.get("note_append"):
                p(f"nar:{l['iri']} rdfs:comment \"{ttl_escape(l['note_append'])}\"@fr .")
                p("")
            continue
        p(f"nar:{l['iri']} a crm:E53_Place ;")
        p(f'    rdfs:label "{ttl_escape(l["label"])}"@fr ;')
        if l["note"]:
            p(f'    rdfs:comment "{ttl_escape(l["note"])}"@fr ;')
        p(f"{ann()} .")
        p("")

    # --- Inscriptions (E73 / D1, aucune classe git) ---
    p("# ---------------------------------------------------------------------------")
    p("# Inscriptions (E73, crmdig:D1 pour les objets numériques — aucune classe git)")
    p("# ---------------------------------------------------------------------------")
    for i in donnees["inscriptions"]:
        if i.get("reutilise"):
            if i.get("note_append"):
                p(f"nar:{i['iri']} rdfs:comment \"{ttl_escape(i['note_append'])}\"@fr .")
                p("")
            continue
        classes = "crm:E73_Information_Object"
        if i["numerique"]:
            classes += ", crmdig:D1_Digital_Object"
        p(f"nar:{i['iri']} a {classes} ;")
        p(f'    rdfs:label "{ttl_escape(i["label"])}"@fr ;')
        if i["note"]:
            p(f'    rdfs:comment "{ttl_escape(i["note"])}"@fr ;')
        p(f"    crm:P2_has_type thsna:{i['type']} ;")
        for s in i["sujets_iri"]:
            p(f"    crm:P129_is_about nar:{s} ;")
        if i.get("zotero_id_iri"):
            # raccord Zotero : identité de l'inscription par sa clé d'item
            p(f"    crm:P48_has_preferred_identifier nar:{i['zotero_id_iri']} ;")
        p(f"{ann()} .")
        p("")

    # --- Inscriptions du registre Zotero non extraites par le LLM (miroir) ---
    if donnees.get("inscriptions_registre"):
        p("# ---------------------------------------------------------------------------")
        p("# Inscriptions du registre Zotero non extraites par le LLM (miroir complet)")
        p("# ---------------------------------------------------------------------------")
        for i in donnees["inscriptions_registre"]:
            p(f"nar:{i['iri']} a crm:E73_Information_Object ;")
            p(f'    rdfs:label "{ttl_escape(i["label"])}"@fr ;')
            p(f'    rdfs:comment "{ttl_escape(i["note"])}"@fr ;')
            if i.get("type"):
                p(f"    crm:P2_has_type thsna:{i['type']} ;")
            if i.get("zotero_id_iri"):
                p(f"    crm:P48_has_preferred_identifier nar:{i['zotero_id_iri']} ;")
            p(f"{ann()} .")
            p("")

    # --- Narrative de la vague (nar:Narrative) ---
    p("# ---------------------------------------------------------------------------")
    p("# Narrative de la vague (nar:Narrative)")
    p("# ---------------------------------------------------------------------------")
    p(f"nar:{donnees['iri_narrative']} a :Narrative ;")
    p(f'    rdfs:label "{ttl_escape(donnees["narrative"]["titre"])}"@fr ;')
    p(f'    rdfs:comment "{ttl_escape(donnees["narrative"]["description"])}"@fr ;')
    p(f'    crm:P3_has_note "{ttl_escape(note_narration)}"@fr ;')
    p(f"    :hasText nar:{donnees['iri_chunk']} ;")
    if donnees["narrative"]["lieu_principal_iri"]:
        p(f"    :isAboutLAU nar:{donnees['narrative']['lieu_principal_iri']} ;")
    p(f"{ann()} .")
    p("")

    # --- Chunks (nar:TextChunk) ---
    p("# ---------------------------------------------------------------------------")
    p("# Chunks (nar:TextChunk)")
    p("# ---------------------------------------------------------------------------")
    p(f"nar:{donnees['iri_chunk']} a :TextChunk ;")
    p(f'    rdfs:label "Narration source — {ttl_escape(id_vague)}"@fr ;')
    p(f'    rdfs:comment "Fichier markdown source de la vague : {ttl_escape(chemin_source)}"@fr ;')
    p(f'    :hasLocator "file://{ttl_escape(os.path.abspath(chemin_source))}"^^xsd:anyURI ;')
    p(f"{ann()} .")
    p("")

    # --- Chunks Zotero (raccord, :TextChunk du registre) ---
    # Distincts du « Narration source » ci-dessus : ceux-ci portent la
    # citation exacte (P190), la localisation (P3_has_note) et l'identité
    # Zotero (P48 vers un nœud E42) — cf. docstring.
    zot = donnees.get("zotero") or {}
    if zot.get("chunks"):
        p("# ---------------------------------------------------------------------------")
        p("# Chunks Zotero (raccord :TextChunk — citation exacte, localisation,")
        p("# identité par clé Zotero en canonique CRM P48/E42)")
        p("# ---------------------------------------------------------------------------")
        for chunk in zot["chunks"]:
            p(f"nar:{chunk['iri']} a :TextChunk ;")
            p(f'    rdfs:label "{ttl_escape(chunk["titre"])} — {ttl_escape(chunk["inscription_titre"])}"@fr ;')
            p(f'    crm:P190_has_symbolic_content "{ttl_escape(chunk["citation"])}"^^xsd:string ;')
            p(f'    crm:P3_has_note "Localisation : {ttl_escape(chunk["localisation"])}"@fr ;')
            if chunk.get("inscription_iri"):
                p(f"    crm:P106i_forms_part_of nar:{chunk['inscription_iri']} ;")
            id_iri = (zot.get("id_iri") or {}).get(chunk["cle"])
            if id_iri:
                p(f"    crm:P48_has_preferred_identifier nar:{id_iri} ;")
            p(f"{ann()} .")
            p("")

    # --- Identifiants Zotero (raccord, nœuds crm:E42_Identifier) ---
    if zot.get("identifiants"):
        p("# ---------------------------------------------------------------------------")
        p("# Identifiants Zotero (raccord, nœuds crm:E42_Identifier — plomberie")
        p("# d'identité par clé d'item, hors export Kumu)")
        p("# ---------------------------------------------------------------------------")
        for ident in zot["identifiants"]:
            p(f"nar:{ident['iri']} a crm:E42_Identifier ;")
            p(f'    rdfs:label "Clé Zotero {ttl_escape(ident["cle"])}"@fr ;')
            p(f'    crm:P190_has_symbolic_content "uri {ttl_escape(ident["uri"] or "")}"^^xsd:string ;')
            p(f"{ann()} .")
            p("")

    # --- ActorWithRole + Role ---
    p("# ---------------------------------------------------------------------------")
    p("# ActorWithRole + Role (réification participant-événement)")
    p("# ---------------------------------------------------------------------------")
    roles_deja = set()
    for e in donnees["evenements"]:
        for part in e["participants_ok"]:
            if part["iri_role"] not in roles_deja:
                roles_deja.add(part["iri_role"])
                p(f"nar:{part['iri_role']} a :Role ;")
                p(f'    rdfs:label "{ttl_escape(part["role"])} ({ttl_escape(id_vague)})"@fr ;')
                p(f"    crm:P2_has_type thnar:{part['role']} ;")
                p(f"{ann()} .")
                p("")
            p(f"nar:{part['iri_part']} a :ActorWithRole ;")
            acteur = next((a for a in acteurs if a["iri"] == part["acteur_iri"]), None)
            lab = f"{acteur['label']} — {part['role']}" if acteur else f"{part['acteur_iri']} — {part['role']}"
            p(f'    rdfs:label "{ttl_escape(lab)}"@fr ;')
            p(f'    rdfs:comment "Réification : {ttl_escape(acteur["label"] if acteur else part["acteur_iri"])} participe à « {ttl_escape(e["label"])} » en tant que {ttl_escape(part["role"])}."@fr ;')
            p(f"    :hasSubject nar:{part['acteur_iri']} ;")
            p(f"    :hasRole nar:{part['iri_role']} ;")
            p(f"{ann()} .")
            p("")

    # --- Propositions ---
    p("# ---------------------------------------------------------------------------")
    p("# Propositions (nar:Proposition, réification sujet-prédicat-objet)")
    p("# ---------------------------------------------------------------------------")
    for pr in donnees["propositions"]:
        p(f"nar:{pr['iri']} a :Proposition ;")
        p(f'    rdfs:label "{ttl_escape(pr["label"])}"@fr ;')
        if pr["texte"]:
            p(f'    rdfs:comment "{ttl_escape(pr["texte"])}"@fr ;')
        p(f"    :propSubject nar:{pr['sujet_iri']} ;")
        p(f"    :propPredicate <{PREDICATS_PROPOSITION[pr['predicat']]}> ;")
        p(f"    :propObject nar:{pr['objet_iri']} ;")
        if pr.get("source_iri"):
            p(f"    :hasSource nar:{pr['source_iri']} ;")
        # raccord Zotero : le(s) chunk(s) qui source(nt) l'affirmation. En
        # sus de :hasSource (décision du professionnel : plus verbeux assumé).
        # Après la dédup P2, une proposition unique peut porter plusieurs
        # chunks (un :hasChunk par chunk_key cumulé).
        for chunk_iri in pr.get("chunks_iri") or ([pr["chunk_iri"]]
                                                    if pr.get("chunk_iri") else []):
            p(f"    :hasChunk nar:{chunk_iri} ;")
        p(f"{ann()} .")
        p("")

    # --- Time-Spans (E52) ---
    p("# ---------------------------------------------------------------------------")
    p("# Spans temporels (E52)")
    p("# ---------------------------------------------------------------------------")
    for e in donnees["evenements"]:
        b1, b2, lab = parse_span(e["date_debut"], e["date_fin"])
        if not b1:
            continue
        p(f"nar:{e['iri_ts']} a crm:E52_Time-Span ;")
        p(f'    rdfs:label "{ttl_escape(lab)}"@fr ;')
        p(f'    crm:P82a_begin_of_the_begin "{b1}"^^xsd:dateTime ;')
        p(f'    crm:P82b_end_of_the_end "{b2}"^^xsd:dateTime ;')
        p(f"{ann()} .")
        p("")
    return "\n".join(lignes).rstrip() + "\n"
# --------------------------------------------------------------------------- #
# Export Kumu (équivalence EXACTE du fichier ttl, re-parsé)
# --------------------------------------------------------------------------- #
def nom_court(iri):
    s = str(iri)
    for base, pref in PREFIXES_COURTS.items():
        if s.startswith(base):
            return pref + s[len(base):]
    return s


def export_kumu(chemin_ttl, chemin_xlsx):
    """Re-parse individus.ttl et écrit le xlsx Kumu équivalent (2 feuilles)."""
    rdflib = rdflib_()
    import openpyxl
    g = rdflib.Graph()
    g.parse(chemin_ttl, format="turtle")
    nar_ns = rdflib.Namespace(NAR)

    individus = {}  # IRI -> {types:set, label, comment, tags, vague}
    rdf_type = rdflib.RDF.type
    for s, _, o in g.triples((None, rdf_type, None)):
        if (isinstance(s, rdflib.URIRef) and str(s).startswith(NAR)
                and str(o) in CLASSES_INDIVIDUS):
            individus.setdefault(s, {"types": set(), "label": "", "comment": "",
                                     "tags": [], "vague": ""})["types"].add(str(o))
    for s in individus:
        for lab in g.objects(s, rdflib.RDFS.label):
            if individus[s]["label"] == "" or (getattr(lab, "language", "") or "") == "fr":
                individus[s]["label"] = str(lab)
        for c in g.objects(s, rdflib.RDFS.comment):
            if individus[s]["comment"] == "":
                individus[s]["comment"] = str(c)
        for t in g.objects(s, rdflib.Namespace(CRM).P2_has_type):
            individus[s]["tags"].append(str(t).rsplit("#", 1)[-1].rsplit("/", 1)[-1])
        for v in g.objects(s, nar_ns.deVague):
            individus[s]["vague"] = str(v)

    def type_kumu(types, iri=None):
        # Ossature de vague avant le mapping général : la période de vague
        # (E4_Period d'IRI nar:vague<N>) et les rôles réifiés (:Role d'IRI
        # nar:role-…) s'exportent « Narragora », indépendamment de leur
        # classe — c'est l'IRI qui fait l'ossature, pas le typage.
        frags = [str(t).rsplit("#", 1)[-1].rsplit("/", 1)[-1] for t in types]
        local = str(iri or "").rsplit("#", 1)[-1].rsplit("/", 1)[-1] if iri else ""
        if local.startswith("role-") or (local.startswith("vague")
                                          and "E4_Period" in frags):
            return "Narragora"
        for frag, kumu in KUMU_TYPES:
            if frag in frags:
                return kumu
        return "Individu"

    elements = sorted(
        ({"Label": d["label"], "Type": type_kumu(d["types"], iri=s),
          "Tags": ", ".join(sorted(set(d["tags"]))), "Description": d["comment"],
          "Source": d["vague"]} for s, d in individus.items()),
        key=lambda r: (r["Source"], r["Type"], r["Label"]))

    connexions = []
    NONT_PROPOSITION = rdflib.URIRef(NONT + "Proposition")
    propositions_iri = {s for s in individus
                        if NONT_PROPOSITION in individus[s]["types"]}
    for s, pr, o in g:
        if pr == rdflib.RDF.type or not isinstance(o, rdflib.URIRef):
            continue
        if s in individus and o in individus:
            nom = nom_court(pr)
            # Source de la connexion : vague du sujet, SAUF pour les
            # connexions issues de propositions (sujet ou objet du triplet =
            # nœud :Proposition réifiée) : la Source est alors la vague du
            # NŒUD PROPOSITION. Avec le rapprochement P7, une proposition de
            # la nouvelle vague peut avoir un sujet réutilisé (vague
            # d'origine) : la Source doit rester la vague qui émet la
            # proposition. Sur des données sans réutilisation, sujet et
            # proposition portent la même vague : comportement inchangé.
            source = individus[s]["vague"]
            if s not in propositions_iri and o in propositions_iri:
                # triplet dont seul l'OBJET est une proposition réifiée :
                # la vague porteuse est celle du nœud proposition
                source = individus[o]["vague"]
            elif s in propositions_iri:
                source = individus[s]["vague"]
            connexions.append({"From": individus[s]["label"], "To": individus[o]["label"],
                               "Direction": "directed", "Label": nom, "Type": nom,
                               "Description": "", "Source": source})
    connexions.sort(key=lambda r: (r["Source"], r["From"], r["To"], r["Label"]))

    wb = openpyxl.Workbook()
    ws_el = wb.active
    ws_el.title = "Elements"
    ws_el.append(["Label", "Type", "Tags", "Description", "Source"])
    for el in elements:
        ws_el.append([el["Label"], el["Type"], el["Tags"], el["Description"], el["Source"]])
    ws_co = wb.create_sheet("Connections")
    ws_co.append(["From", "To", "Direction", "Label", "Type", "Description", "Source"])
    for co in connexions:
        ws_co.append([co["From"], co["To"], co["Direction"], co["Label"],
                      co["Type"], co["Description"], co["Source"]])
    wb.save(chemin_xlsx)
    return len(individus), len(connexions)


def verifier_kumu(chemin_xlsx):
    """Ré-ouvre le xlsx et vérifie les deux feuilles + lignes attendues."""
    import openpyxl
    wb = openpyxl.load_workbook(chemin_xlsx)
    ok = "Elements" in wb.sheetnames and "Connections" in wb.sheetnames
    n_el = n_co = 0
    if ok:
        ws_el, ws_co = wb["Elements"], wb["Connections"]
        ent_el = [c.value for c in ws_el[1]]
        ent_co = [c.value for c in ws_co[1]]
        ok = (ent_el == ["Label", "Type", "Tags", "Description", "Source"]
              and ent_co == ["From", "To", "Direction", "Label", "Type", "Description", "Source"])
        n_el = max(0, ws_el.max_row - 1)
        n_co = max(0, ws_co.max_row - 1)
        ok = ok and n_el > 0
    return ok, n_el, n_co
def verif_convention_vague(chemin_ttl, id_vague):
    """Auto-vérification avant le passage de verifier-individus.py, chaque
    individu (nouveau ou réutilisé) porte au moins une nar:deVague — un individu RÉUTILISÉ
    d'une vague antérieure garde celle de sa vague d'origine et c'est LÉGAL
    (aucune seconde annotation, cf. docstring CONVENTION DE VAGUE). Le
    contrôle porte sur le fichier complet : il ne peut pas se déclencher sur
    une réutilisation, qui ne redéclare pas l'individu."""
    rdflib = rdflib_()
    g = rdflib.Graph()
    g.parse(chemin_ttl, format="turtle")
    nar_ns = rdflib.Namespace(NAR)
    sujets = {s for s, _, o in g.triples((None, rdflib.RDF.type, None))
              if isinstance(s, rdflib.URIRef) and str(s).startswith(NAR)
              and str(o) in CLASSES_INDIVIDUS}
    manquants = sorted(str(s) for s in sujets
                       if not list(g.objects(s, nar_ns.deVague)))
    cible = rdflib.Literal(id_vague, datatype=rdflib.XSD.string)
    n_annots = sum(1 for _ in g.triples((None, nar_ns.deVague, cible)))
    return (not manquants), manquants, n_annots

# --------------------------------------------------------------------------- #
# Chargements paresseux (rdflib, openpyxl)
# --------------------------------------------------------------------------- #
def rdflib_():
    """Module rdflib (import paresseux : la logique pure reste testable sans lui)."""
    try:
        import rdflib
    except ImportError:
        raise SystemExit("ERREUR : rdflib absent — interpréteur cible ~/miniconda3/envs/sna-docs/bin/python.")
    return rdflib


def chemin_ttl_defaut():
    """ABox/individus.ttl du dépôt (recherché en remontant depuis tools/), sinon ./individus.ttl."""
    dossier = CHEMIN_OUTILS
    for _ in range(6):
        candidat = os.path.join(dossier, "ABox", "individus.ttl")
        if os.path.isfile(candidat):
            return candidat
        dossier = os.path.dirname(dossier)
    return os.path.join(os.getcwd(), "individus.ttl")


def lire_ttl_texte(chemin):
    try:
        with open(chemin, encoding="utf-8") as fic:
            return fic.read()
    except FileNotFoundError:
        return ""


def charger_graphe(texte_ou_chemin):
    """Graphe rdflib d'un texte TTL ou d'un fichier (publicID = espace nar:)."""
    rdflib = rdflib_()
    g = rdflib.Graph()
    if "\n" in str(texte_ou_chemin) or not os.path.isfile(str(texte_ou_chemin)):
        g.parse(data=str(texte_ou_chemin), format="turtle", publicID=NAR)
    else:
        g.parse(texte_ou_chemin, format="turtle", publicID=NAR)
    return g


def lier_prefixes(g):
    """Lie les préfixes du projet pour une sérialisation lisible."""
    for prefixe, base in PREFIXES.items():
        g.bind(prefixe, base)
    g.bind("thsna", "http://example.org/sna-ant/thesaurus/sna-ant#")
    g.bind("thnar", "http://example.org/sna-ant/thesaurus/narratif#")


def ecrire_graphe(g, chemin):
    """Sérialise le graphe en Turtle (préfixes liés)."""
    lier_prefixes(g)
    g.serialize(destination=chemin, format="turtle")

# --------------------------------------------------------------------------- #
# Logique pure : entrées de l'extraction
# --------------------------------------------------------------------------- #
def registre_depuis_chunks(chunks):
    """Registre au format attendu par resoudre : {chunk_key: assertion du registre}."""
    registre, ordre = {}, []
    for chunk in chunks:
        cle = (chunk.get("chunk_key") or "").strip()
        if cle and cle not in registre and chunk.get("statut") in ("cree", "deja_present", "deja_ancre"):
            registre[cle] = chunk
            ordre.append(cle)
    return registre, ordre


def texte_assertions(assertions, registre):
    """Texte soumis au modèle : table des chunks cités, puis une ligne par assertion."""
    lignes = ["Table des chunks cités ci-dessous (clé du marqueur -> titre EXACT de l'inscription Zotero source)."]
    for cle in sorted(registre):
        lignes.append("  [[CHUNK:%s]] -> %s" % (cle, registre[cle].get("inscription_titre") or ""))
    lignes.append("")
    for assertion in assertions:
        if assertion.get("tri") == "rejetee":
            continue
        marqueurs = " ".join("[[CHUNK:%s]]" % k for k in assertion.get("chunk_keys") or [])
        lignes.append("- %s %s" % (marqueurs, normaliser(assertion.get("texte"))))
    return "\n".join(lignes)

# --------------------------------------------------------------------------- #
# Garde narrative (déterministe, avant tout appel au modèle) : le cache
# d'assertions soumis doit être EXACTEMENT le sous-ensemble que les notes des
# narratives citent — peuplement depuis les assertions citées, rien d'autre.
# --------------------------------------------------------------------------- #
ZOTERO_GROUP_ID = os.environ.get("ZOTERO_GROUP_ID", "").strip()
RE_CLE_ITEM = re.compile(r"/items/([A-Z0-9]{8})/?$")
RE_CITATION_ITEMS = re.compile(r'data-citation-items="([^"]*)"', re.I)


class RefusGarde(Exception):
    """Refus déterministe de la garde narrative : code 2, aucune écriture."""


def lire_assertions_cache(chemin):
    """Cache d'assertions en liste : forme nue ou objet {"assertions": [...]}."""
    donnees = lire_json(chemin, defaut=[])
    assertions = donnees.get("assertions") if isinstance(donnees, dict) else donnees
    if not isinstance(assertions, list):
        raise RefusGarde("garde : cache %s sans liste d'assertions." % chemin)
    return assertions


def empreinte_phrase(texte):
    """phrase_sha1 du registre : sha1 (12 hex) de la phrase normalisée aux espaces."""
    return hashlib.sha1(normaliser(texte).encode("utf-8")).hexdigest()[:12]


def cle_api_zotero():
    """Clé API Zotero : client partagé de la machinerie (environnement), puis .env du poste."""
    cle = lire_cle_zotero(None)
    if cle:
        return cle
    for fichier in FICHIERS_ENV:
        if not os.path.isfile(fichier):
            continue
        with open(fichier, encoding="utf-8") as fic:
            for ligne in fic:
                m = re.match(r"^\s*ZOTERO_API_KEY\s*=\s*(.+?)\s*$", ligne)
                if m:
                    return m.group(1).strip().strip("'\"")
    return None


def notes_narratives(cle_item):
    """HTML des notes enfants de l'item « Narration vague N - v1 » (lecture seule)."""
    groupe = ZOTERO_GROUP_ID or (lire_group_id(None) or "")
    cle_api = cle_api_zotero()
    if not groupe or not cle_api:
        raise RefusGarde("garde : groupe Zotero ($ZOTERO_GROUP_ID) et clé API ($ZOTERO_API_KEY) "
                         "requis pour lire les notes de %s — aucun appel au modèle." % cle_item)
    try:
        enfants = lire_enfants(groupe, cle_item, cle_api)
    except ErreurZotero as err:
        raise RefusGarde("garde : notes de %s illisibles (%s)." % (cle_item, err))
    return [(enfant.get("data") or {}).get("note") or "" for enfant in enfants
            if (enfant.get("data") or {}).get("itemType") == "note"]


def cles_citees_note(note_html):
    """item_key cités par une note narrative, lus dans data-citation-items.

    Le div racine porte le registre Zotero encodé en pourcent (parfois
    HTML-échappé) : liste d'objets {"uris": [.../items/CLE], "itemData": {...}}.
    Une note sans attribut est une note de texte libre : elle ne cite rien.
    """
    attribut = RE_CITATION_ITEMS.search(note_html or "")
    if not attribut:
        return set()
    try:
        entrees = json.loads(urllib.parse.unquote(html.unescape(attribut.group(1))))
    except ValueError as err:
        raise RefusGarde("garde : data-citation-items illisible dans une note narrative (%s) — "
                         "chaîne rompue, aucun appel au modèle." % err)
    if not isinstance(entrees, list):
        raise RefusGarde("garde : data-citation-items n'est pas une liste — chaîne rompue, "
                         "aucun appel au modèle.")
    cles = set()
    for entree in entrees:
        for uri in (entree or {}).get("uris") or []:
            m = RE_CLE_ITEM.search(str(uri).strip())
            if m:
                cles.add(m.group(1))
    return cles


def lire_registre_assertions(chemin):
    """Entrées du registre de la vague : assertion_id, item_key, slug, titre, phrase_sha1."""
    if not os.path.isfile(chemin):
        raise RefusGarde("garde : registre %s absent — nommez-le avec --registre." % chemin)
    try:
        with open(chemin, encoding="utf-8") as fic:
            donnees = json.load(fic)
    except ValueError as err:
        raise RefusGarde("garde : registre %s illisible (%s)." % (chemin, err))
    entrees = donnees.get("assertions") if isinstance(donnees, dict) else donnees
    if not isinstance(entrees, list) or not entrees:
        raise RefusGarde("garde : registre %s sans liste « assertions »." % chemin)
    for rang, entree in enumerate(entrees, 1):
        if (not isinstance(entree, dict) or not (entree.get("assertion_id") or "").strip()
                or not (entree.get("item_key") or "").strip()):
            raise RefusGarde("garde : registre %s, entrée %d sans assertion_id ou item_key — "
                             "chaîne rompue." % (chemin, rang))
    return entrees


def apparier_cache(assertions, entrees):
    """assertion_id de chaque entrée du cache, dans l'ordre du cache.

    Jointure positionnelle (contrat : ordre du registre = ordre du cache),
    vérifiée par inscription_key == slug et sha1(assertion) == phrase_sha1 ;
    repli sur la table (slug, phrase_sha1) pour un sous-ensemble non préfixé.
    """
    signatures = [((a.get("inscription_key") or "").strip(), empreinte_phrase(a.get("assertion")))
                  for a in assertions]
    signatures_registre = [((e.get("slug") or "").strip(), (e.get("phrase_sha1") or "").strip())
                           for e in entrees]
    if signatures == signatures_registre:
        return [e["assertion_id"] for e in entrees]
    table = {}
    for entree, signature in zip(entrees, signatures_registre):
        table.setdefault(signature, []).append(entree["assertion_id"])
    ids, fautives = [], []
    for rang, signature in enumerate(signatures, 1):
        candidats = table.get(signature) or []
        if len(candidats) != 1 or candidats[0] in ids:
            fautives.append("%s (entrée %d)" % (signature[0] or "?", rang))
            continue
        ids.append(candidats[0])
    if fautives:
        raise RefusGarde("garde : %d entrée(s) du cache sans correspondance unique dans le registre "
                         "(%s%s) — caches désynchronisés, aucun appel au modèle."
                         % (len(fautives), ", ".join(fautives[:10]),
                            " …" if len(fautives) > 10 else ""))
    return ids


def evaluer_garde(assertions, entrees, cles):
    """(ids du cache, assertion_id cités, en trop, manquantes) ; RefusGarde si chaîne rompue.

    Un item_key cité absent du registre arrête : le registre est incomplet.
    """
    par_cle = {}
    for entree in entrees:
        par_cle[(entree.get("item_key") or "").strip()] = entree
    inconnues = sorted(cle for cle in cles if cle not in par_cle)
    if inconnues:
        raise RefusGarde("garde : %d item_key cité(s) absent(s) du registre (%s%s) — registre "
                         "incomplet, chaîne rompue, aucun appel au modèle."
                         % (len(inconnues), ", ".join(inconnues[:10]),
                            " …" if len(inconnues) > 10 else ""))
    ids_cache = apparier_cache(assertions, entrees)
    cites = {par_cle[cle]["assertion_id"] for cle in cles}
    en_trop = [e for e in entrees
               if e["assertion_id"] in ids_cache and e["assertion_id"] not in cites]
    manquantes = [e for e in entrees
                  if e["assertion_id"] in cites and e["assertion_id"] not in ids_cache]
    return ids_cache, cites, en_trop, manquantes


def message_garde(nb_cache, cites, en_trop, manquantes):
    """Message de refus : une ligne de comptes, puis 10 identifiants fautifs au plus."""
    lignes = ["cache : %d assertions ; citées par les narratives : %d ; en trop : %d ; manquantes : %d"
              % (nb_cache, len(cites), len(en_trop), len(manquantes))]
    fautives = en_trop + manquantes
    for entree in fautives[:10]:
        lignes.append("  %s  %s  %s" % (entree["assertion_id"], entree.get("slug") or "",
                                        entree.get("titre") or ""))
    if len(fautives) > 10:
        lignes.append("  ... et %d autres (--liste-non-citees)" % (len(fautives) - 10))
    return "\n".join(lignes)


def controler_garde(assertions, entrees, cles):
    """Cache == sous-ensemble cité (même ensemble, ordre libre) ; RefusGarde sinon."""
    ids_cache, cites, en_trop, manquantes = evaluer_garde(assertions, entrees, cles)
    if en_trop or manquantes:
        raise RefusGarde(message_garde(len(assertions), cites, en_trop, manquantes))
    return ids_cache, cites, en_trop, manquantes


def garde_narrations(args, assertions):
    """Garde narrative : refuse un cache qui n'est pas exactement ce que citent les notes.

    Lit les notes enfants de chaque --narratif, décode data-citation-items,
    mappe les item_key sur le registre, compare au cache AVANT tout appel au
    modèle. --liste-non-citees imprime les assertions du cache non citées
    (stdout) et sort en 2. Sans --narratif — ou avec une clé vide — la garde
    refuse : nommer l'item de narration est le premier geste, extraction comme
    registration ; aucune valeur vide ne dispense du contrôle.
    """
    narratifs = [cle.strip() for cle in (getattr(args, "narratif", None) or []) if cle.strip()]
    if not narratifs:
        raise RefusGarde("garde : --narratif requis — le peuplement part des assertions que les "
                         "narratives citent et d'elles seules ; nommez l'item "
                         "« Narration vague N - v1 » (une clé vide ne dispense pas du contrôle).")
    chemin_registre = args.registre or re.sub(r"\.json$", "", args.assertion_json) + ".registre.json"
    entrees = lire_registre_assertions(chemin_registre)
    cles = set()
    for cle_item in narratifs:
        notes = [note for note in notes_narratives(cle_item) if note.strip()]
        if not notes:
            raise RefusGarde("garde : item de narration %s sans note enfant — nommez l'item "
                             "« Narration vague N - v1 »." % cle_item)
        avant = len(cles)
        for note in notes:
            cles |= cles_citees_note(note)
        print("garde : narration %s, %d note(s), %d item_key cité(s)."
              % (cle_item, len(notes), len(cles) - avant), file=sys.stderr)
    ids_cache, cites, en_trop, manquantes = evaluer_garde(assertions, entrees, cles)
    if getattr(args, "liste_non_citees", False):
        print(message_garde(len(assertions), cites, en_trop, manquantes), file=sys.stderr)
        for entree in en_trop:
            print("%s\t%s\t%s" % (entree["assertion_id"], entree.get("slug") or "",
                                  entree.get("titre") or ""))
        raise RefusGarde("")
    if en_trop or manquantes:
        raise RefusGarde(message_garde(len(assertions), cites, en_trop, manquantes))
    print("garde : %d assertions citées, cache conforme (%d assertions)."
          % (len(cites), len(assertions)))
    return {"narration": narratifs, "registre": chemin_registre, "citees": len(cites)}


def selftest():
    """Auto-test hors réseau de la garde narrative : quatre cas canoniques.

    Fabrique dans un répertoire temporaire deux notes narratives (3 item_key
    cités), un registre de 4 assertions et un cache de 4 entrées, puis prouve
    (a) cache filtré sur les 3 citées → passe, (b) une assertion en trop →
    refus, (c) une citée manquante → refus, (d) item_key cité hors registre →
    refus. Sortie 0 si les quatre verdicts sont conformes, 1 sinon.
    """
    cles = ["AAAA1111", "BBBB2222", "CCCC3333", "ZZZZ9999"]
    with tempfile.TemporaryDirectory() as dossier:
        def ecrire_note(nom, citees):
            entrees = [{"uris": ["http://zotero.org/groups/1/items/%s" % cle],
                        "itemData": {"id": "http://zotero.org/groups/1/items/%s" % cle,
                                     "type": "document", "title": "Assertion"}}
                       for cle in citees]
            contenu = '<div data-schema-version="9" data-citation-items="%s"><p>note</p></div>' % (
                urllib.parse.quote(json.dumps(entrees, ensure_ascii=False), safe=""))
            chemin = os.path.join(dossier, nom)
            with open(chemin, "w", encoding="utf-8") as fic:
                fic.write(contenu)
            return chemin

        note1 = ecrire_note("note1.html", cles[:2])
        note2 = ecrire_note("note2.html", cles[1:3])
        assertions = [{"inscription_key": "slug-%d" % rang,
                       "assertion": "Assertion synthétique numéro %d." % rang,
                       "citation": "citation %d" % rang, "localisation": "section %d" % rang,
                       "acteurs": [], "date": ""} for rang in range(1, 5)]
        entrees = [{"assertion_id": "assertion-%04d" % rang, "item_key": cles[rang - 1],
                    "titre": "Assertion %d" % rang, "slug": "slug-%d" % rang,
                    "chunk_keys": [],
                    "phrase_sha1": empreinte_phrase(assertions[rang - 1]["assertion"])}
                   for rang in range(1, 5)]
        chemin_registre = os.path.join(dossier, "registre.json")
        with open(chemin_registre, "w", encoding="utf-8") as fic:
            json.dump({"vague": 1, "assertions": entrees}, fic, ensure_ascii=False)
        chemin_cache = os.path.join(dossier, "cache.json")
        with open(chemin_cache, "w", encoding="utf-8") as fic:
            json.dump({"assertions": assertions}, fic, ensure_ascii=False)
        registre = lire_registre_assertions(chemin_registre)
        cache = lire_assertions_cache(chemin_cache)
        citees = set()
        for chemin in (note1, note2):
            with open(chemin, encoding="utf-8") as fic:
                citees |= cles_citees_note(fic.read())

        def sous_ensemble(ids):
            return [assertion for assertion, entree in zip(cache, entrees)
                    if entree["assertion_id"] in ids]

        cas = [
            ("a", "cache filtré sur les 3 citées",
             sous_ensemble({"assertion-0001", "assertion-0002", "assertion-0003"}), citees,
             True, None),
            ("b", "une assertion en trop", list(cache), citees, False, "en trop : 1"),
            ("c", "une citée manquante",
             sous_ensemble({"assertion-0001", "assertion-0002"}), citees, False,
             "manquantes : 1"),
            ("d", "item_key cité absent du registre",
             sous_ensemble({"assertion-0001", "assertion-0002", "assertion-0003"}),
             citees | {"ZZZZ0000"}, False, "ZZZZ0000"),
        ]
        conformes = 0
        for nom, libelle, cache_cas, cles_cas, passage_attendu, attendu in cas:
            try:
                _, cites, _, _ = controler_garde(cache_cas, registre, cles_cas)
                verdict = "passe"
                detail = "%d assertions citées, cache conforme" % len(cites)
            except RefusGarde as err:
                verdict = "refus"
                detail = str(err).splitlines()[0] if str(err) else "refus"
            conforme = (verdict == "passe") == passage_attendu and (
                attendu is None or attendu in detail)
            conformes += 1 if conforme else 0
            print("cas %s : %s — %s : %s (%s)"
                  % (nom, "conforme" if conforme else "NON CONFORME", libelle, verdict, detail))
        print("verdict : selftest %s (%d/4 conformes)"
              % ("conforme" if conformes == 4 else "ÉCHEC", conformes))
        return 0 if conformes == 4 else 1

# --------------------------------------------------------------------------- #
# Extraction (passe unique ou sections P5, gleaning P6, tolérance cache LLM)
# --------------------------------------------------------------------------- #
def extraire(args):
    """Extraction des individus depuis les assertions, puis résolution des IRI.

    Passe unique (P5) par défaut ; sections au-delà de SEUIL_SECTIONS ou
    --sections. Gleaning (P6) : relance « qu'as-tu manqué » après la passe
    unique (IGNORÉ en mode sections). Tolérance cache LLM (P4) : purge et un
    seul rappel si le JSON en cache est invalide ou tronqué.

    Garde narrative d'abord (--dry-run inclus) : avec --narratif, le cache doit
    être exactement le sous-ensemble cité par les notes des narratives, sans
    quoi RefusGarde (code 2, aucune écriture, aucun appel au modèle).
    """
    assertions = lire_assertions_cache(args.assertion_json)
    garde_narrations(args, assertions)
    registre, ordre = registre_depuis_chunks(lire_json(args.chunk_json, defaut=[]))
    texte = texte_assertions(assertions, registre)
    if not texte.strip():
        raise SystemExit("ERREUR : aucune assertion à extraire.")
    avertissements = []
    n_appels = 0
    duree = None

    # P5 : extraction par sections au-delà du seuil (ou --sections) ; la
    # longueur prise en compte est celle du lot d'assertions soumis au modèle.
    sections = None
    if args.sections or len(texte) > SEUIL_SECTIONS:
        sections = decouper_sections(texte)
        print("Mode sections (P5) : %d section(s) (lot d'assertions de %d caractères%s%s)."
              % (len(sections), len(texte),
                 ", seuil de %d dépassé" % SEUIL_SECTIONS if len(texte) > SEUIL_SECTIONS else "",
                 ", --sections" if args.sections and len(texte) <= SEUIL_SECTIONS else ""))
    else:
        print("Passe unique (P5) : lot d'assertions de %d caractères, sous le seuil de %d "
              "— une seule passe LLM." % (len(texte), SEUIL_SECTIONS))
    gleaning_actif = bool(args.gleaning)
    if args.gleaning and sections is not None:
        gleaning_actif = False
        print("AVERTISSEMENT : --gleaning IGNORÉ en mode sections (P5) — une relance "
              "de complément par section serait trop cher.")

    def appel_principal(message):
        """Une passe LLM principale (comptée au bilan)."""
        nonlocal n_appels, duree
        print("Appel %s sur %s …" % (MODELE, ENDPOINT))
        contenu_i, duree_i, usage_i = appeler_llm(message, lire_cle_api())
        n_appels += 1
        duree = duree_i
        print("LLM : %.1f s, usage=%s+%s tokens"
              % (duree_i, usage_i.get("prompt_tokens", "?"), usage_i.get("completion_tokens", "?")))
        return contenu_i

    contenu = None
    chemin_cache = chemin_cache_llm(args.ttl, args.vague)
    bruts_sections = None
    if sections is None:
        # ---- passe unique : cache P4 d'un seul JSON brut (inchangé) ----
        if args.force_llm:
            print("Cache LLM %s IGNORÉ (--force-llm) — rappel du LLM." % chemin_cache)
        else:
            contenu = lire_cache_llm(args.ttl, args.vague)
            if contenu is not None:
                print("Cache LLM réutilisé : %s (aucun appel réseau, aucune lecture de clé)."
                      % chemin_cache)
        if contenu is None:
            contenu = appel_principal(texte)
            chemin_cache = ecrire_cache_llm(args.ttl, args.vague, contenu)
            print("Cache LLM écrit : %s" % chemin_cache)
    else:
        # ---- mode sections : cache P4 = CONCATÉNATION des JSON bruts ----
        if args.force_llm:
            print("Cache LLM %s IGNORÉ (--force-llm) — rappel du LLM par section." % chemin_cache)
        else:
            cache_sections = lire_cache_llm(args.ttl, args.vague)
            if cache_sections is not None:
                bruts_sections = decouper_cache_sections(cache_sections)
                if bruts_sections is not None and len(bruts_sections) == len(sections):
                    print("Cache LLM réutilisé (mode sections) : %s (%d sections)."
                          % (chemin_cache, len(bruts_sections)))
                else:
                    bruts_sections = None
                    print("AVERTISSEMENT : cache LLM %s inadapté au découpage courant "
                          "(%d sections attendues) — purge et rappel du LLM par section."
                          % (chemin_cache, len(sections)))
                    os.remove(chemin_cache)
        if bruts_sections is None:
            bruts_sections = []
            for i, (titre, texte_section) in enumerate(sections, 1):
                print("Section %d/%d%s :" % (i, len(sections),
                                             (" « %s »" % titre) if titre else " (ouverture)"))
                bruts_sections.append(appel_principal(message_section(titre, texte_section)))
            contenu = SEPARATEUR_SECTIONS.join(bruts_sections)
            chemin_cache = ecrire_cache_llm(args.ttl, args.vague, contenu)
            print("Cache LLM écrit (concaténation de %d sections) : %s" % (len(bruts_sections), chemin_cache))

    def valider_json(brut, etiquette, git_fatal=False):
        """extraire_json + garde anti-git: ; ValueError (git_fatal=False, purge
        et rappel possibles en amont) ou SystemExit si invalide."""
        data_i, brut_i = extraire_json(brut)
        if re.search(r"\bgit:", brut_i):
            if git_fatal:
                raise SystemExit("ERREUR : le JSON LLM (%s) mentionne des classes git: (interdit)."
                                 % etiquette)
            raise ValueError("le JSON LLM (%s) mentionne des classes git: (interdit)." % etiquette)
        return data_i

    def brut_de_section(s_):
        """Une section du cache peut être un objet déjà parsé (cache relu) ou une
        chaîne brute (réponse LLM fraîche) : extraire_json attend une chaîne."""
        return s_ if isinstance(s_, str) else json.dumps(s_, ensure_ascii=False)

    if sections is None:
        try:
            data = valider_json(contenu, "passe unique")
        except (ValueError, json.JSONDecodeError) as e:
            # cache corrompu/tronqué (P4) : purge et UN SEUL rappel du LLM —
            # le cache ne doit jamais bloquer l'exécution. Le contenu frais
            # écrase le cache ; un contenu frais lui-même invalide arrête.
            if os.path.isfile(chemin_cache) and not args.force_llm and duree is None:
                os.remove(chemin_cache)
                print("AVERTISSEMENT : cache LLM %s invalide (%s) — purge et rappel du LLM."
                      % (chemin_cache, e))
                contenu = appel_principal(texte)
                chemin_cache = ecrire_cache_llm(args.ttl, args.vague, contenu)
                print("Cache LLM écrit : %s" % chemin_cache)
                data = valider_json(contenu, "passe unique", git_fatal=True)
            else:
                if os.path.isfile(chemin_cache) and args.force_llm:
                    os.remove(chemin_cache)
                    print("AVERTISSEMENT : réponse LLM fraîche invalide (%s) — cache %s purgé, "
                          "exécution arrêtée." % (e, chemin_cache))
                raise SystemExit("ERREUR : JSON LLM non parsable (%s)." % e)
        donnees_liste = [normaliser_extraction(data, avertissements)]
    else:
        # cache relu (objets déjà parsés) ou JSON bruts fraîchement reçus :
        # validation section par section, assemblage P5, PUIS la fusion P1.
        if bruts_sections is None:
            bruts_sections = decouper_cache_sections(contenu) or []
        try:
            donnees_liste = [normaliser_extraction(
                valider_json(brut_de_section(s_), "section %d" % (i + 1)),
                avertissements) for i, s_ in enumerate(bruts_sections)]
        except (ValueError, json.JSONDecodeError) as e:
            if os.path.isfile(chemin_cache) and not args.force_llm and n_appels == 0:
                os.remove(chemin_cache)
                print("AVERTISSEMENT : cache LLM %s invalide en mode sections (%s) — purge "
                      "et rappel du LLM par section." % (chemin_cache, e))
                bruts_sections = []
                for i, (titre, texte_section) in enumerate(sections, 1):
                    print("Section %d/%d%s :" % (i, len(sections),
                                                 (" « %s »" % titre) if titre else " (ouverture)"))
                    bruts_sections.append(appel_principal(message_section(titre, texte_section)))
                contenu = SEPARATEUR_SECTIONS.join(bruts_sections)
                chemin_cache = ecrire_cache_llm(args.ttl, args.vague, contenu)
                print("Cache LLM écrit (concaténation de %d sections) : %s"
                      % (len(bruts_sections), chemin_cache))
                donnees_liste = [normaliser_extraction(
                    valider_json(brut_de_section(s_), "section %d" % (i + 1), git_fatal=True),
                    avertissements) for i, s_ in enumerate(bruts_sections)]
            else:
                raise SystemExit("ERREUR : JSON LLM non parsable (%s)." % e)
    donnees = assembler_extractions(donnees_liste)

    # -- Gleaning (P6) : relance unique « qu'as-tu manqué », passe unique
    #    uniquement ; réponse CONCATÉNÉE au principal AVANT la fusion P1 ;
    #    jamais cachée (elle se repaye à chaque --gleaning).
    if gleaning_actif:
        print("Gleaning (P6) : relance « qu'as-tu manqué » …")
        contenu_g, duree_g, usage_g = appeler_gleaning(texte, lire_cle_api(), donnees,
                                                       avertissements)
        if contenu_g is not None:
            n_appels += 1
            print("Gleaning : %.1f s, usage=%s+%s tokens"
                  % (duree_g, usage_g.get("prompt_tokens", "?"),
                     usage_g.get("completion_tokens", "?")))
            data_g = valider_json(contenu_g, "gleaning")
            donnees_g = normaliser_extraction(data_g, avertissements)
            donnees = assembler_extractions([donnees, donnees_g])
            print("Gleaning : complément assemblé (%d acteurs, %d lieux, %d inscriptions, "
                  "%d événements, %d propositions) — la fusion P1 dédoublonne avec la "
                  "passe principale."
                  % (len(donnees_g["acteurs"]), len(donnees_g["lieux"]),
                     len(donnees_g["inscriptions"]), len(donnees_g["evenements"]),
                     len(donnees_g["propositions"])))

    # Fusion intra-extraction (P1) AVANT la résolution des IRI : deux entités
    # de la même vague partageant slugify(label) sont un seul individu.
    fusions, reutilisations = [], []
    fusionner_intra(donnees, avertissements, fusions)
    # Rapprochement inter-vagues (P7) : slugify(rdfs:label) -> IRI chargé
    # depuis l'ABox existant (parse rdflib, pas un regex de lignes).
    texte_ttl = lire_ttl_texte(args.ttl)
    rapprochement = charger_rapprochement(texte_ttl)
    # Suspects de quasi-doublons (P3) : balayage difflib des labels contre
    # l'ABox existant, APRÈS la fusion P1 et AVANT l'allocation.
    suspects_quasi_doublons(donnees, rapprochement[0], avertissements)
    espace = EspaceSlugs(iris_existants(texte_ttl), args.vague, avertissements)
    donnees, _ = resoudre(donnees, espace, avertissements, registre=registre,
                          ordre_registre=ordre, rapprochement=rapprochement,
                          fusions=fusions, reutilisations=reutilisations)
    return donnees, {"acteurs": len(donnees["acteurs"]), "lieux": len(donnees["lieux"]),
                     "inscriptions": len(donnees["inscriptions"]), "evenements": len(donnees["evenements"]),
                     "assertions": len(donnees["propositions"]), "fusions": len(fusions),
                     "reutilisations": len(reutilisations),
                     "sections": (len(sections) if sections is not None else None),
                     "appels_llm": n_appels,
                     "gleaning": ("ignore_mode_sections" if args.gleaning and sections is not None
                                  else ("actif" if gleaning_actif else None)),
                     "avertissements": avertissements}


def retirer_chunk_narration(bloc):
    """Retire le TextChunk « Narration source » et le lien :hasText du récit.

    Chaîne unique individu → assertion → chunk : plus aucun lien direct
    individu-chunk n'est émis ; le bloc de la narration source (trois
    commentaires, une déclaration) et la ligne :hasText disparaissent.
    """
    bloc = re.sub(r"\n    :hasText nar:[A-Za-z0-9_-]+ ;", "", bloc)
    bloc = re.sub(
        r"\n# -{10,}\n# Chunks \(nar:TextChunk\)\n# -{10,}\n"
        r"nar:[A-Za-z0-9_-]+ a :TextChunk ;\n(?:    [^\n]*\n)+?    nar:deVague[^\n]*\.\n",
        "\n", bloc)
    return bloc

def emettre(donnees, id_vague, chemin_source, date_jour, texte_ttl):
    """Bloc TTL de la vague (sans chunk de narration source) et en-tête de préfixes."""
    bloc = retirer_chunk_narration(emettre_bloc(
        donnees, id_vague, chemin_source, date_jour,
        declarer_devague=("nar:deVague a owl:AnnotationProperty" not in texte_ttl)))
    bloc = bloc.replace("Fichier markdown source de la vague :", "Assertions source de la vague :")
    entete = ""
    if "@prefix :" not in texte_ttl:
        entete = "\n@prefix : <https://dlnarratives.eu/ontology#> .   # module NOnt local\n"
    return entete, bloc


def enregistrer(args, donnees=None):
    """Append du bloc de vague dans individus.ttl (validation avant écriture)."""
    texte_ttl = lire_ttl_texte(args.ttl)
    if MARQUEUR_VAGUE % args.vague in texte_ttl:
        return {"idempotent": True, "message": "vague déjà enregistrée, aucun ajout"}
    if donnees is None:
        donnees, _ = extraire(args)
    date_jour = datetime.date.today().isoformat()
    entete, bloc = emettre(donnees, args.vague, args.assertion_json, date_jour, texte_ttl)
    rdflib = rdflib_()
    from rdflib.plugins.parsers.notation3 import BadSyntax
    g_test = rdflib.Graph()
    try:
        g_test.parse(data=texte_ttl + entete + bloc, format="turtle", publicID=NAR)
    except BadSyntax as err:
        raise SystemExit(f"ERREUR : le TTL cible {args.ttl} est invalide, "
                         f"aucun append effectué ({err}).")
    if args.dry_run:
        return {"dry_run": True, "lignes": len(bloc.splitlines()), "triplets": len(g_test)}
    if texte_ttl and not texte_ttl.endswith("\n"):
        entete = "\n" + entete
    with open(args.ttl, "a", encoding="utf-8") as fic:
        fic.write(entete + bloc)
    # Auto-vérification de la convention de vague : chaque individu porte
    # nar:deVague (un individu réutilisé garde celui de sa vague d'origine) ;
    # le verdict est rapporté dans le bilan.
    ok_vague, manquants, n_annots = verif_convention_vague(args.ttl, args.vague)
    return {"append": True, "ttl": args.ttl, "lignes": len((entete + bloc).splitlines()),
            "triplets": len(g_test),
            "convention_vague": {"ok": ok_vague, "manquants": manquants,
                                 "n_annotations": n_annots}}


# --------------------------------------------------------------------------- #
# Traçabilité (chaîne individu → assertion sourcée → chunk → corpus final)
# --------------------------------------------------------------------------- #
def assertions_sourcees(g):
    """:Proposition sourcées : :hasChunk → :TextChunk → P106i → E73/D1 → P48 → E42 (P190 uri Zotéro)."""
    rdflib = rdflib_()
    has_chunk, p106i, p48, p190 = (rdflib.URIRef(NONT + "hasChunk"), rdflib.URIRef(CRM + "P106i_forms_part_of"),
                                   rdflib.URIRef(CRM + "P48_has_preferred_identifier"),
                                   rdflib.URIRef(CRM + "P190_has_symbolic_content"))
    inscriptions = {rdflib.URIRef(CRM + "E73_Information_Object"), rdflib.URIRef(CRMDIG + "D1_Digital_Object")}
    sourcees = set()
    for prop in g.subjects(rdflib.RDF.type, rdflib.URIRef(NONT + "Proposition")):
        for chunk in g.objects(prop, has_chunk):
            for e in g.objects(chunk, p48):
                if not any(str(u).startswith("uri http://zotero.org/") for u in g.objects(e, p190)):
                    continue
                for inscription in g.objects(chunk, p106i):
                    if set(g.objects(inscription, rdflib.RDF.type)) & inscriptions:
                        sourcees.add(prop)
    return sourcees


def est_ossature(iri, types):
    """IRI d'ossature : classe d'ossature, période de vague ou rôle réifié."""
    local = str(iri)[len(NAR):] if str(iri).startswith(NAR) else ""
    return bool({str(t) for t in types} & CLASSES_OSSATURE) or local.startswith("vague") or local.startswith("role-")


def non_traceables(g):
    """(individus du terrain sans assertion sourcée, détail {iri: raisons})."""
    rdflib = rdflib_()
    prop_s, prop_o = rdflib.URIRef(NONT + "propSubject"), rdflib.URIRef(NONT + "propObject")
    has_chunk, p106i = rdflib.URIRef(NONT + "hasChunk"), rdflib.URIRef(CRM + "P106i_forms_part_of")
    sourcees = assertions_sourcees(g)
    references, inscriptions_vivantes = set(), set()
    for prop in sourcees:
        references |= set(g.objects(prop, prop_s)) | set(g.objects(prop, prop_o))
        for chunk in g.objects(prop, has_chunk):
            inscriptions_vivantes |= set(g.objects(chunk, p106i))
    sans, detail = set(), {}
    for sujet, _, classe in g.triples((None, rdflib.RDF.type, None)):
        if not str(sujet).startswith(NAR) or str(classe) not in CLASSES_TERRAIN:
            continue
        if est_ossature(sujet, set(g.objects(sujet, rdflib.RDF.type))):
            continue
        if sujet in references or sujet in inscriptions_vivantes:
            continue
        sans.add(sujet)
        detail[str(sujet)] = ("aucune assertion sourcée ne la référence (%d assertion(s) sourcée(s) dans le fichier)"
                              % len(sourcees))
    return sans, detail


def retirer_orphelins(g):
    """Retire les nœuds d'ossature devenus sans référence entrante (participations, spans, rôles)
    et les participations dont l'acteur a disparu."""
    rdflib = rdflib_()
    candidates = {NONT + "ActorWithRole", NONT + "Role", CRM + "E52_Time-Span"}
    has_subject = rdflib.URIRef(NONT + "hasSubject")
    while True:
        orphelins = set()
        for classe in candidates:
            for nœud in g.subjects(rdflib.RDF.type, rdflib.URIRef(classe)):
                sans_entree = not any(g.triples((None, None, nœud)))
                sans_acteur = classe == NONT + "ActorWithRole" and not any(g.triples((nœud, has_subject, None)))
                if sans_entree or sans_acteur:
                    orphelins.add(nœud)
        if not orphelins:
            return
        for nœud in orphelins:
            for triplet in list(g.triples((nœud, None, None))) + list(g.triples((None, None, nœud))):
                g.remove(triplet)


def retirer_individus(g, iris):
    """Retire du graphe tout triplet touchant les individus, puis les orphelins d'ossature."""
    for iri in iris:
        for triplet in list(g.triples((iri, None, None))) + list(g.triples((None, None, iri))):
            g.remove(triplet)
    retirer_orphelins(g)


def evaluation(args):
    """Contrôle de traçabilité ; suppression automatique des individus non traçables."""
    g = charger_graphe(args.ttl)
    sans, detail = non_traceables(g)
    bilan = {"individus": len({s for s in g.subjects(rdflib_().RDF.type, None) if str(s).startswith(NAR)}),
            "assertions_sourcees": len(assertions_sourcees(g)),
            "non_traceables": sorted(str(s) for s in sans), "detail": detail}
    if args.dry_run or not sans:
        bilan["supprimes"] = 0 if not sans else None
        return bilan
    retirer_individus(g, sans)
    ecrire_graphe(g, args.ttl)
    bilan["supprimes"] = len(sans)
    return bilan


# --------------------------------------------------------------------------- #
# Fusion (niveau ttl)
# --------------------------------------------------------------------------- #
def fusionner_individus(g, iri_a, iri_b):
    """Absorbe B dans A : références re-pointées, notes de B ajoutées, types de A conservés."""
    rdflib = rdflib_()
    a, b = rdflib.URIRef(iri_a if str(iri_a).startswith("http") else NAR + iri_a), \
        rdflib.URIRef(iri_b if str(iri_b).startswith("http") else NAR + iri_b)
    rapport = {"a": str(a), "b": str(b), "avertissements": [], "references": 0, "notes": 0}
    types_a, types_b = set(g.objects(a, rdflib.RDF.type)), set(g.objects(b, rdflib.RDF.type))
    if types_a and types_b and types_a != types_b:
        rapport["avertissements"].append("types divergents (%s / %s) : ceux de A sont conservés"
                                         % (sorted(types_a), sorted(types_b)))
    for _, predicat, objet in list(g.triples((b, None, None))):
        if predicat == rdflib.RDF.type:
            continue
        if (a, predicat, objet) not in g:
            g.add((a, predicat, objet))
            if predicat in (rdflib.RDFS.comment, rdflib.URIRef(CRM + "P3_has_note")):
                rapport["notes"] += 1
    for sujet, predicat, objet in list(g.triples((None, None, b))):
        g.remove((sujet, predicat, objet))
        if (sujet, predicat, a) not in g and sujet != a:
            g.add((sujet, predicat, a))
            rapport["references"] += 1
    for triplet in list(g.triples((b, None, None))):
        g.remove(triplet)
    retirer_orphelins(g)
    return g, rapport


def fusion(args):
    """Fusion de deux individus du ttl (IRI nar: ou locales)."""
    g = charger_graphe(args.ttl)
    _, rapport = fusionner_individus(g, args.a, args.b)
    if not args.dry_run:
        ecrire_graphe(g, args.ttl)
    return rapport


# --------------------------------------------------------------------------- #
# Kumu : export, import, evaluation
# --------------------------------------------------------------------------- #
def lire_xlsx(chemin):
    """Feuilles Elements et Connections d'un classeur Kumu : liste de dicts par feuille."""
    import openpyxl
    wb = openpyxl.load_workbook(chemin)
    resultat = {}
    for feuille in ("Elements", "Connections"):
        ws = wb[feuille]
        entetes = [c.value for c in ws[1]]
        resultat[feuille] = [dict(zip(entetes, [c.value for c in ligne]))
                             for ligne in ws.iter_rows(min_row=2) if any(c.value for c in ligne)]
    return resultat


def graphe_traçable(g):
    """Sous-graphe sans les individus non traçables (export Kumu)."""
    rdflib = rdflib_()
    sans, _ = non_traceables(g)
    h = rdflib.Graph()
    for triplet in g:
        s, _, o = triplet
        if s in sans or o in sans:
            continue
        h.add(triplet)
    return h, sans


def kumu_export(args):
    """Export Kumu : format existant, individus non traçables exclus."""
    g = charger_graphe(args.ttl)
    h, sans = graphe_traçable(g)
    os.makedirs(SCRATCH, exist_ok=True)
    temp = os.path.join(SCRATCH, "individus-traçables.ttl")
    ecrire_graphe(h, temp)
    n_ind, n_con = export_kumu(temp, args.kumu)
    ok, n_el, n_co = verifier_kumu(args.kumu)
    return {"xlsx": args.kumu, "elements": n_el, "connexions": n_co,
            "exclus": len(sans), "equivalent": bool(ok and n_el == n_ind and n_co == n_con)}

def iri_pour_label(g, label):
    """IRI nar: d'un individu par son rdfs:label exact (None si absent ou ambigu)."""
    rdflib = rdflib_()
    candidats = ({s for s in g.subjects(rdflib.RDFS.label, rdflib.Literal(label))}
                 | {s for s in g.subjects(rdflib.RDFS.label, rdflib.Literal(label, lang="fr"))})
    return next(iter(candidats)) if len(candidats) == 1 else None


def resoudre_predicat(nom):
    """IRI d'un prédicat depuis son nom court Kumu (crm:P7_took_place_at, :hasEntity…)."""
    if not nom:
        return None
    if nom.startswith(":"):
        return NONT + nom[1:]
    prefixe, _, local = nom.partition(":")
    return PREFIXES.get(prefixe, "") + local if prefixe in PREFIXES else None


def prefixes_manquants(texte_ttl, prefixes):
    """Déclarations @prefix absentes du fichier pour les préfixes utilisés par un bloc appendé."""
    lignes = []
    for prefixe in prefixes:
        base = PREFIXES[prefixe]
        if ("@prefix %s: <%s>" % (prefixe, base)) not in texte_ttl and ("@prefix %s:<%s>" % (prefixe, base)) not in texte_ttl:
            lignes.append("@prefix %s: <%s> ." % (prefixe, base))
    return ("\n".join(lignes) + "\n") if lignes else ""


def bloc_kumu(nouveaux, connexions, id_vague, texte_ttl=""):
    """Bloc TTL des ajouts issus du retour Kumu (append), préfixes manquants déclarés."""
    lignes = ["", prefixes_manquants(texte_ttl, ("nar", "rdfs", "crm", "xsd", "thsna")).rstrip(),
              MARQUEUR_VAGUE % id_vague + "retour Kumu)",
              "# Individus et relations saisis dans Kumu, importés par individu.py"]
    for element in nouveaux:
        iri, type_kumu = element["_iri"], element["Type"]
        lignes.append("%s a <%s> ;" % (iri, TYPE_VERS_CLASSE[type_kumu]))
        lignes.append('    rdfs:label "%s"@fr ;' % element["Label"].replace('"', '\\"'))
        if element.get("Tags"):
            for tag in str(element["Tags"]).split(","):
                if tag.strip():
                    lignes.append("    crm:P2_has_type thsna:%s ;" % tag.strip())
        if element.get("Description"):
            lignes.append('    rdfs:comment "%s"@fr ;' % str(element["Description"]).replace('"', '\\"'))
        lignes.append('    nar:deVague "%s"^^xsd:string .' % id_vague)
    for c in connexions:
        lignes.append("%s %s %s ." % (c["_from"], c["_predicat"], c["_to"]))
    return "\n".join(lignes) + "\n"


def ttl_escape(s):
    """Échappement TTL selon le style maison (profil-narragora/tools/abox_git.py) + aplatissement."""
    s = (s or "").replace("\\", "\\\\").replace('"', '\\"')
    return re.sub(r"\s+", " ", s).strip()


def remplacer_commentaire(texte_ttl, ancien, nouveau):
    """Remplace, dans le texte du ttl, le premier rdfs:comment égal à « ancien » par « nouveau ».

    Correction ciblée : le reste du fichier (commentaires de blocs compris)
    reste byte-identique. Renvoie (texte, appliqué).
    """
    motif = re.compile(r'(rdfs:comment\s+")%s(")' % re.escape(ttl_escape(ancien)))
    if not motif.search(texte_ttl or ""):
        return texte_ttl, False
    return motif.sub(lambda m: m.group(1) + ttl_escape(nouveau) + m.group(2), texte_ttl, count=1), True


def kumu_import(args):
    """Import : différences import-kumu.xlsx ↔ export-kumu.xlsx reportées dans individus.ttl.

    Ajouts appendés (bloc « retour Kumu ») ; corrections de description appliquées
    par remplacement ciblé du littéral rdfs:comment ; retraits signalés, jamais
    appliqués (le peuplement reste additif).
    """
    avant, apres = lire_xlsx(args.kumu), lire_xlsx(args.export)
    g = charger_graphe(args.ttl)
    texte_ttl = lire_ttl_texte(args.ttl)
    elements_avant = {e["Label"]: e for e in avant["Elements"]}
    elements_apres = {e["Label"]: e for e in apres["Elements"]}
    rapport = {"ajouts": [], "corrections": [], "corrections_non_appliquees": [], "retraits": [],
               "connexions": [], "ignorees": []}
    nouveaux, connexions = [], []
    for label, element in elements_apres.items():
        if label in elements_avant:
            ancien = elements_avant[label].get("Description") or ""
            if (element.get("Description") or "") != ancien:
                texte_ttl, appliquee = remplacer_commentaire(texte_ttl, ancien, element["Description"] or "")
                rapport["corrections" if appliquee else "corrections_non_appliquees"].append(label)
            continue
        if element.get("Type") not in TYPE_VERS_CLASSE:
            rapport["ignorees"].append("%s (type %s)" % (label, element.get("Type")))
            continue
        base = slugify(label) or "individu"
        iri = EspaceSlugs(iris_existants(texte_ttl), args.vague).unique(base)
        element["_iri"] = "nar:%s" % iri
        nouveaux.append(element)
        rapport["ajouts"].append(label)
    connexions_avant = {(c["From"], c["To"], c.get("Label")) for c in avant["Connections"]}
    iris_nouveaux = {e["Label"]: rdflib_().URIRef(NAR + e["_iri"][4:]) for e in nouveaux}
    for c in apres["Connections"]:
        if (c["From"], c["To"], c.get("Label")) in connexions_avant:
            continue
        source = iris_nouveaux.get(c["From"]) or iri_pour_label(g, c["From"])
        cible = iris_nouveaux.get(c["To"]) or iri_pour_label(g, c["To"])
        predicat = resoudre_predicat(c.get("Label") or c.get("Type"))
        if source is None or cible is None or predicat is None:
            rapport["ignorees"].append("connexion %s — %s (%s)" % (c["From"], c["To"], c.get("Label")))
            continue
        c.update(_from="<%s>" % source, _to="<%s>" % cible, _predicat="<%s>" % predicat)
        connexions.append(c)
        rapport["connexions"].append("%s %s %s" % (source, predicat, cible))
    for label in elements_avant:
        if label not in elements_apres:
            rapport["retraits"].append(label)
    for c in connexions_avant:
        if c not in {(x["From"], x["To"], x.get("Label")) for x in apres["Connections"]}:
            rapport["retraits"].append("connexion %s — %s" % (c[0], c[1]))
    if args.dry_run or not (nouveaux or connexions or rapport["corrections"]):
        return rapport
    bloc = bloc_kumu(nouveaux, connexions, args.vague, texte_ttl)
    if nouveaux or connexions:
        if not texte_ttl.endswith("\n"):
            bloc = "\n" + bloc
        texte_ttl += bloc
    rdflib_().Graph().parse(data=texte_ttl, format="turtle", publicID=NAR)  # validation avant écriture
    with open(args.ttl, "w", encoding="utf-8") as fic:
        fic.write(texte_ttl)
    return rapport


def kumu_evaluation(args):
    """Evaluation Kumu : équivalence ttl ↔ export, individus importés non traçables."""
    g = charger_graphe(args.ttl)
    sans, _ = non_traceables(g)
    os.makedirs(SCRATCH, exist_ok=True)
    temp = os.path.join(SCRATCH, "reexport-kumu.xlsx")
    kumu_export(argparse.Namespace(ttl=args.ttl, kumu=temp))
    refait = lire_xlsx(temp)
    reference = lire_xlsx(args.kumu) if os.path.isfile(args.kumu) else {"Elements": [], "Connections": []}
    labels_ref = {(e["Label"], e["Type"]) for e in reference["Elements"]}
    labels_refaits = {(e["Label"], e["Type"]) for e in refait["Elements"]}
    connexions_ref = {(c["From"], c["To"], c.get("Label")) for c in reference["Connections"]}
    connexions_refaites = {(c["From"], c["To"], c.get("Label")) for c in refait["Connections"]}
    return {"equivalent": bool(labels_ref == labels_refaits and connexions_ref == connexions_refaites),
            "elements_export": len(labels_refaits), "elements_import": len(labels_ref),
            "connexions_export": len(connexions_refaites), "connexions_import": len(connexions_ref),
            "non_traceables": sorted(str(s) for s in sans)}

# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #
def main(argv=None):
    """Point d'entrée : extraction, registration, kumu (export|import|evaluation), fusion, evaluation."""
    parseur = argparse.ArgumentParser(prog="individu.py", description=__doc__.split("\n")[0])
    communs = argparse.ArgumentParser(add_help=False)
    communs.add_argument("--ttl", default=chemin_ttl_defaut(), help="individus.ttl (défaut : ABox/individus.ttl du dépôt)")
    communs.add_argument("--vague", default=None, help="identifiant de la vague, ex. 'vague 2'")
    communs.add_argument("--assertion-json", default="assertion.json", help="cache des assertions")
    communs.add_argument("--chunk-json", default="chunk.json", help="cache des chunks")
    communs.add_argument("--kumu", default=None, help="xlsx Kumu d'import (défaut : <ttl>.kumu.xlsx)")
    communs.add_argument("--export", default=None, help="xlsx Kumu d'export fourni par l'enquêteur (défaut : export-kumu.xlsx à côté du ttl)")
    communs.add_argument("--force-llm", action="store_true", help="ignorer le cache LLM et rappeler le modèle")
    communs.add_argument("--dry-run", action="store_true", help="ne rien écrire")
    communs.add_argument("--json", action="store_true", help="sortie JSON pour l'agent")
    communs.add_argument("--narratif", action="append", default=[], metavar="CLE",
                         help="clé Zotero de l'item « Narration vague N - v1 » dont les notes enfants "
                              "citent les assertions (répétable ; OBLIGATOIRE pour extraction et "
                              "registration : le peuplement part des assertions que les narratives "
                              "citent ; sans elle, sortie 2)")
    communs.add_argument("--registre", default=None, metavar="CHEMIN",
                         help="registre de la vague (défaut : chemin du cache avec .json remplacé par "
                              ".registre.json)")
    sous = parseur.add_subparsers(dest="commande", required=True)
    p_e = sous.add_parser("extraction", help="individus depuis les assertions (passe unique ou sections P5, --gleaning P6)",
                          parents=[communs])
    p_e.add_argument("--sections", action="store_true",
                     help="forcer l'extraction par sections (P5) quel que soit le seuil "
                          "(défaut : automatique au-delà de %d caractères)" % SEUIL_SECTIONS)
    p_e.add_argument("--gleaning", action="store_true",
                     help="relance « qu'as-tu manqué » après la passe unique (P6) — "
                          "ignorée en mode sections (avertissement)")
    p_e.add_argument("--liste-non-citees", action="store_true",
                     help="imprimer les assertions du cache non citées par les narratives "
                          "(une ligne : assertion_id, slug, titre), sans appel au modèle, puis "
                          "sortir en 2")
    p_e.add_argument("--selftest", action="store_true",
                     help="auto-test hors réseau de la garde narrative sur fixtures synthétiques "
                          "(4 cas), sortie 0 si conformes, 1 sinon")
    sous.add_parser("registration", help="écrire individus.ttl (append du bloc de vague)", parents=[communs])
    p_k = sous.add_parser("kumu", help="export, import ou evaluation Kumu", parents=[communs])
    p_k.add_argument("action", choices=["export", "import", "evaluation"])
    p_f = sous.add_parser("fusion", help="fusionner deux individus du ttl", parents=[communs])
    p_f.add_argument("--a", required=True, help="individu conservé (IRI nar: ou locale)")
    p_f.add_argument("--b", required=True, help="individu absorbé")
    sous.add_parser("evaluation", help="traçabilité et suppression des individus sans assertion sourcée", parents=[communs])
    args = parseur.parse_args(argv)
    if getattr(args, "selftest", False):
        return selftest()
    # Les options --sections/--gleaning sont portées par extraction ; un
    # défaut False partout ailleurs (registration relance extraire en amont).
    if not hasattr(args, "sections"):
        args.sections = False
    if not hasattr(args, "gleaning"):
        args.gleaning = False
    # Options de la garde narrative, portées par extraction seule.
    for nom, defaut in (("narratif", []), ("registre", None), ("liste_non_citees", False)):
        if not hasattr(args, nom):
            setattr(args, nom, defaut)
    args.kumu = args.kumu or re.sub(r"\.ttl$", "", args.ttl) + ".kumu.xlsx"
    args.export = args.export or os.path.join(os.path.dirname(os.path.abspath(args.ttl)), "export-kumu.xlsx")
    if args.commande in ("extraction", "registration") or (args.commande == "kumu" and args.action == "import"):
        if not args.vague:
            print("--vague requis pour %s%s." % (args.commande, " " + args.action if args.commande == "kumu" else ""),
                  file=sys.stderr)
            return 2
    args.narratif = [cle.strip() for cle in (getattr(args, "narratif", None) or []) if cle.strip()]
    if args.commande in ("extraction", "registration") and not args.narratif:
        print("--narratif requis pour %s : le peuplement part des assertions que les narratives "
              "citent et d'elles seules ; nommez l'item Zotero « Narration vague N - v1 » "
              "(une clé vide ne dispense pas du contrôle)." % args.commande,
              file=sys.stderr)
        return 2
    try:
        if args.commande == "extraction":
            donnees, bilan = extraire(args)
            if args.dry_run:
                resultat = bilan
            else:
                resultat = enregistrer(args, donnees)
                resultat.update(bilan)
        elif args.commande == "registration":
            resultat = enregistrer(args)
        elif args.commande == "kumu":
            resultat = {"export": kumu_export, "import": kumu_import, "evaluation": kumu_evaluation}[args.action](args)
        elif args.commande == "fusion":
            resultat = fusion(args)
        else:
            resultat = evaluation(args)
    except RefusGarde as err:
        if str(err):
            print(str(err), file=sys.stderr)
        return 2
    except SystemExit as err:
        print(str(err), file=sys.stderr)
        return 1
    print(json.dumps(resultat, ensure_ascii=False, indent=2) if args.json else json.dumps(resultat, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
