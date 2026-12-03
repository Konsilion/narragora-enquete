#!/usr/bin/env python3
"""miroir.py — le dossier Zotero « RAG » importe, le tag narragoRAG indexe.

Miroir trois-états entre le dossier « RAG » de la bibliothèque Zotero de
groupe et le corpus de l'instance LightRAG locale. Adaptation Narragora du
miroir du VPS konsilion (export 28/11/26) : le slug (nom de fichier sans
extension) identifie le document des deux côtés, le script relit l'état
réel de Zotero, du registre local et de LightRAG, puis rejoue les écarts.
IDEMPOTENT : à froid, quand l'état réel des deux côtés correspond à l'état
désiré, il ne fait rien (sortie « 0 écart »).

LES TROIS ÉTATS :

1. PRÉSENT DANS LE DOSSIER + tag « narragoRAG » SUR L'ATTACHMENT .md
   (jamais sur l'item parent — leçon VPS : 47 docs figés à cause de ça)
   → importé ET indexé (servi) dans LightRAG.
   Si absent de l'inventaire LightRAG : ingestion par
   POST /documents/texts {"texts":[...],"file_sources":["slug.md"]},
   le texte se télécharge depuis l'API Zotero /items/key/file.

2. PRÉSENT DANS LE DOSSIER, SANS tag → importé mais NON indexé :
   désindexation par DELETE /documents/delete_document
   {"doc_ids":[...],"delete_file":false,"delete_llm_cache":false}
   (cache LLM et source préservés, réactivation quasi gratuite).

3. ABSENT DU DOSSIER → désactivation : même désindexation cache
   préservé (décision du professionnel : jamais de purge totale).

MESURES RÉELLES (instance locale v1.5.8, port 9622, 30/11/2026) :
- ingestion première : ~40 s jusqu'à processed ;
- réactivation après désindexation cache-préservé : processed en 5 s.

LE REGISTRE LOCAL, RÉPONSE AU PIÈGE D'IDEMPOTENCE : après une ingestion
texte, RIEN ne persiste dans data/inputs/ — LightRAG ne conserve pas la
source des ingesta texte. « Importé non indexé » est donc INDÉTECTABLE
depuis LightRAG seul : une sync suivante re-ingérerait les non-tagués en
boucle. Le registre Bibliotheque/RAG/registre_narragoRAG.json (un par instance, dans
le dépôt à côté du corpus mutualisé, versionné en Git) mémorise les slugs
déjà importés (ingestion faite au moins une fois, avec horodatage).
- Le miroir n'ingère JAMAIS un slug déjà enregistré comme importé SAUF
  s'il est tagué et réellement absent de l'inventaire LightRAG (état 1 :
  indexation demandée).
- Un « présent sans tag » déjà importé reste importé (registre) et reste
  désindexé : LightRAG l'a purgé de l'inventaire, l'état désiré « non
  servi » est déjà atteint, rien à faire.
- Le registre s'écrit en sync (jamais en dry-run), se lit dans tous les
  cas. Geste conservateur par défaut : les slugs absents du dossier y
  restent (la trace d'un import ne se perd pas), ils sont seulement
  marqués « desactive » quand le dossier les abandonne.

MODÈLE (hérité du VPS, à conserver) :
- une pièce jointe .md = un document, la pièce jointe fait foi, jamais le
  PDF binaire (un PDF passe d'abord par la conversion MinerU) ;
- seuls des MARKDOWN sont joints dans Zotero ;
- désactivation ≠ destruction : delete_file false, delete_llm_cache
  false, la source et le cache d'extraction LLM survivent ;
- le DELETE et la (ré)ingestion LightRAG sont ASYNCHRONES : le script
  poller jusqu'à purge/réapparition réelle, ne pas couper ce polling
  sinon les écarts fantômes s'accumulent.

Usage :
  python3 miroir.py [--port N] [--rag-dir "Bases de connaissance/Bibliotheque/RAG/"] [--json]     # dry-run, rien n'est écrit
  python3 miroir.py sync [--port N] [--rag-dir "Bases de connaissance/Bibliotheque/RAG/"] [--json] # applique les écarts

Environnement :
  ZOTERO_API_KEY        clé API Zotero (lecture/écriture sur le groupe)
  ZOTERO_GROUP_ID       ID de la bibliothèque de groupe du profil
  LIGHTRAG_API_KEY      clé de l'instance (sinon lue dans Bibliotheque/RAG/.env du
                        dépôt, trouvé via --rag-dir ou le dossier courant ;
                        une instance sans auth = aucun en-tête X-API-Key)
  LIGHTRAG_PORT         port de l'instance (défaut 9621)
  RAG_COLLECTION_NAME   nom du dossier Zotero télécommande (défaut « RAG »)

Codes de sortie : 0 = accord des deux côtés ; 1 = écarts restants
après sync (ou écarts listés en dry-run) ; 2 = erreur d'usage ou d'API.
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

ZAPI = "https://api.zotero.org"
COLLECTION_NAME = os.environ.get("RAG_COLLECTION_NAME", "RAG")
TAG_INDEX = "narragoRAG"
REGISTRE_NOM = "registre_narragoRAG.json"


def usage_erreur(msg, code=2):
    print(f"ERREUR : {msg}", file=sys.stderr)
    sys.exit(code)


def env(name):
    v = os.environ.get(name)
    if not v:
        usage_erreur(f"variable d'environnement manquante : {name}")
    return v


ZKEY = env("ZOTERO_API_KEY")
ZGROUP = env("ZOTERO_GROUP_ID")
ZLIB = f"{ZAPI}/groups/{ZGROUP}"
ZH = {"Zotero-API-Key": ZKEY, "Zotero-API-Version": "3"}


# ---------------- ligne de commande ----------------


def lr_key(rag_dir):
    """Clé de l'instance : LIGHTRAG_API_KEY, sinon le .env privé du dépôt.

    Candidats : --rag-dir, le dossier courant, puis le clone officiel
    doctrine (~/.narragora/narragora/Bases de connaissance/Bibliotheque/RAG), présent sur tout poste
    installé. Une instance locale sans authentification (ni
    LIGHTRAG_API_KEY ni AUTH_ACCOUNTS dans son .env) tourne sans clé :
    None est alors légitime, aucune requête n'enverra d'en-tête X-API-Key.
    """
    v = os.environ.get("LIGHTRAG_API_KEY")
    if v:
        return v
    candidats = []
    if rag_dir:
        candidats.append(rag_dir)
    candidats.append(os.getcwd())
    candidats.append(os.path.expanduser("~/.narragora/narragora/Bases de connaissance/Bibliotheque/RAG"))
    for base in candidats:
        p = os.path.join(base, ".env") if os.path.basename(base) != ".env" else base
        if not os.path.isfile(p):
            continue
        m = re.search(r"^LIGHTRAG_API_KEY=(.+)$", open(p).read(), re.M)
        if m:
            k = m.group(1).strip().strip('"').strip("'")
            if k and not k.startswith("#"):
                return k
    return None


def main_cli():
    sync = False
    jso = False
    port = os.environ.get("LIGHTRAG_PORT", "9621")
    rag_dir = None
    args = sys.argv[1:]
    i = 0
    while i < len(args):
        a = args[i]
        if a == "sync":
            sync = True
        elif a == "--json":
            jso = True
        elif a == "--port":
            i += 1
            if i >= len(args):
                usage_erreur("--port exige une valeur")
            port = args[i]
        elif a == "--rag-dir":
            i += 1
            if i >= len(args):
                usage_erreur("--rag-dir exige une valeur")
            rag_dir = args[i]
        elif a in ("-h", "--help"):
            print(__doc__)
            sys.exit(0)
        else:
            usage_erreur(f"argument inconnu : {a}")
        i += 1
    return sync, jso, f"http://127.0.0.1:{port}", rag_dir


SYNC, JSO, LR_BASE, RAG_DIR = main_cli()
LRKEY = lr_key(RAG_DIR)


def chemin_registre():
    """Bibliotheque/RAG/registre_narragoRAG.json, à côté du .env du dépôt.

    --rag-dir (ou le dossier courant) désigne le dossier Bibliotheque/RAG/ du dépôt
    où vivent .env et le registre. Sans candidat existant, le registre
    se crée au premier sync dans le dossier courant.
    """
    base = RAG_DIR or os.getcwd()
    return os.path.join(base, REGISTRE_NOM)


def maintenant():
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


# ---------------- Zotero : lecture ----------------

def zget(url):
    req = urllib.request.Request(url, headers=ZH)
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode())


def zpaged(path, params=""):
    out, start = [], 0
    while True:
        rep = zget(f"{ZLIB}{path}?limit=100&start={start}&format=json{params}")
        if not rep:
            break
        out.extend(rep)
        if len(rep) < 100:
            break
        start += 100
    return out


def cle_collection():
    """Le dossier « RAG » de la bibliothèque, résolu par NOM.

    La clé de collection change d'une bibliothèque à l'autre (une par
    enquête), le nom est porté par la doctrine. Résolu à chaque exécution.
    """
    for c in zpaged("/collections"):
        if c["data"]["name"] == COLLECTION_NAME:
            return c["key"]
    usage_erreur(f"dossier « {COLLECTION_NAME} » introuvable dans groups/{ZGROUP}")


def etat_zotero():
    """{slug: {...}} — PRÉSENCE = IMPORTÉ, TAG narragoRAG = INDEXÉ.

    Une seule passe sur /collections/<key>/items (les attachments enfants
    y sont inclus). Seules les pièces jointes .md comptent, la pièce
    jointe fait foi — et c'est ELLE qui porte le tag narragoRAG, jamais
    l'item parent (leçon VPS : un tag sur l'item parent ne s'indexe pas).
    Un slug vu deux fois est un doublon signalé, le premier gagne.
    """
    etat = {}
    for it in zpaged(f"/collections/{cle_collection()}/items"):
        d = it["data"]
        if d.get("itemType") != "attachment" or d.get("deleted"):
            continue
        fn = d.get("filename") or ""
        if not fn.lower().endswith(".md"):
            continue
        slug = os.path.splitext(fn)[0]
        if slug in etat:
            info(f"! doublon ignoré dans « {COLLECTION_NAME} » : {fn}")
            continue
        etat[slug] = {
            "fichier": fn,
            "key": it["key"],
            "tag": TAG_INDEX in [t.get("tag") for t in d.get("tags", [])],
        }
    return etat


def ztelecharge_md(ent):
    """Télécharge la pièce jointe .md de Zotero, en retourne le texte."""
    req = urllib.request.Request(f"{ZLIB}/items/{ent['key']}/file", headers=ZH)
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read().decode("utf-8")


# ---------------- LightRAG : état + actions ----------------

def lr_req(path, payload=None, method=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(LR_BASE + path, data=data,
                                 method=method or ("POST" if data else "GET"))
    if LRKEY:
        req.add_header("X-API-Key", LRKEY)
    if data:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=300) as fp:
            return fp.status, json.loads(fp.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode() or "{}")
        except Exception:
            return e.code, {}


def etat_lightrag():
    """{slug: info} — inventaire réel de l'instance : le SERVI, rien d'autre.

    Une fois désindexé (état 2 ou 3), un document disparaît de cet
    inventaire : LightRAG seul ne peut plus dire s'il fut un jour importé,
    c'est le registre local qui le sait.
    """
    c, rep = lr_req("/documents/paginated", {"page": 1, "limit": 1000})
    if c != 200:
        usage_erreur(f"inventaire LightRAG KO {c} sur {LR_BASE} : {rep}")
    return {os.path.splitext(os.path.basename(d["file_path"]))[0]: d
            for d in rep.get("documents", [])}


def lr_desindexe(slug, doc):
    """Désindexation cache préservé — jamais de purge totale."""
    c, r = lr_req("/documents/delete_document",
                  {"doc_ids": [doc["id"]],
                   "delete_file": False, "delete_llm_cache": False},
                  method="DELETE")
    if c != 200:
        usage_erreur(f"delete KO {c}: {r}")
    info(f"DÉSINDEXÉ : {doc['file_path']} (source et cache LLM préservés)")


def lr_ingere(slug, zentree, description="INDEXÉ"):
    """(Ré)ingestion par POST texte, puis poll jusqu'à SERVI.

    Le fichier source .md, LightRAG ne le conserve pas pour les ingesta
    texte : c'est pourquoi le registre local mémorise l'import.
    """
    texte = ztelecharge_md(zentree)
    t0 = time.time()
    c, r = lr_req("/documents/texts",
                  {"texts": [texte], "file_sources": [zentree["fichier"]]})
    if c != 200:
        usage_erreur(f"ingestion KO {c}: {r}")
    track = r.get("track_id") or (r.get("data") or {}).get("track_id")
    info(f"{description} : {zentree['fichier']} — extraction en cours "
         f"(track {track})")
    for _ in range(60):  # ingestion ASYNCHRONE : poller, ne pas couper
        time.sleep(5)
        if slug in etat_lightrag():
            info(f"  servi confirmé ({time.time() - t0:.0f}s)")
            return time.time() - t0
    info(f"  ! non servi après 300s : {slug}")
    return None


# ---------------- registre local ----------------

def lire_registre():
    """{slug: {...}} — lu dans tous les cas, écrit en sync seulement."""
    p = chemin_registre()
    if not os.path.isfile(p):
        return {}
    try:
        return json.load(open(p, encoding="utf-8"))
    except (ValueError, OSError):
        return {}


def ecrire_registre(reg):
    p = chemin_registre()
    os.makedirs(os.path.dirname(os.path.abspath(p)), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(reg, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.write("\n")
    info(f"registre écrit : {p}")


def marque_importe(reg, slug, servi=True):
    reg[slug] = {
        "importe": maintenant(),
        "dernier_etat": "indexe" if servi else "desindexe",
    }


def marque_desactive(reg, slug):
    """Geste conservateur : la trace d'un import ne se perd jamais."""
    if slug in reg:
        reg[slug]["dernier_etat"] = "desactive"
        reg[slug]["desactive"] = maintenant()
    else:
        reg[slug] = {"importe": None, "dernier_etat": "desactive",
                     "desactive": maintenant()}


# ---------------- orchestration ----------------

def info(msg):
    if not JSO:
        print(msg)


def calcule_ecarts(z, lr, reg):
    """{slug: (etat_desire, geste, cible)} pour chaque slug en écart.

    état désiré selon Zotero : tag → indexé (servi) ; présent sans tag →
    importé non indexé ; absent du dossier → désactivé (cache préservé).
    L'inventaire LightRAG ne voit que le SERVI ; le registre distingue
    l'importé-puis-désindexé du jamais-importé :
    - tagué + non servi → ingérer (état 1 : indexation demandée) ;
    - sans tag + servi → désindexer (état 2 : importé non indexé) ;
    - sans tag + non servi + ABSENT du registre → ingérer (première
      importation : un document du dossier est importé, tag ou pas) ;
    - sans tag + non servi + DÉJÀ au registre → rien (importé, désindexé :
      l'état désiré « non servi » est déjà atteint — sans ce régistre,
      la sync re-ingérerait les non-tagués en boucle) ;
    - servi + absent du dossier → désindexer (état 3 : désactivation).
    """
    ecarts = {}
    for slug, ent in z.items():
        servi = slug in lr
        if ent["tag"]:
            if not servi:
                ecarts[slug] = ("indexe", "ingérer (tag narragoRAG, absent du service)", ent)
        elif servi:
            ecarts[slug] = ("importe non indexe", "désindexer (présent sans tag)", lr[slug])
        elif slug not in reg:
            ecarts[slug] = ("importe non indexe",
                            "ingérer (première importation, sans tag)", ent)
    for slug, doc in lr.items():
        if slug not in z:
            ecarts[slug] = ("desactive", "désindexer (absent du dossier)", doc)
    return ecarts


def main():
    reg = lire_registre()
    z = etat_zotero()
    lr = etat_lightrag()
    ecarts = calcule_ecarts(z, lr, reg)
    stats = {
        "instance": LR_BASE,
        "zotero": f"groups/{ZGROUP} « {COLLECTION_NAME} »",
        "pieces_md": len(z),
        "documents_servis": len(lr),
        "slugs_importes_registre": len(reg),
        "ecarts": len(ecarts),
    }
    if not JSO:
        print(f"Instance : {LR_BASE}")
        print(f"Zotero groups/{ZGROUP} « {COLLECTION_NAME} » : {len(z)} pièces jointes .md")
        print(f"LightRAG : {len(lr)} documents servis ; registre : {len(reg)} slugs importés")
        print(f"Écarts : {len(ecarts)}")
    if not SYNC:
        for s in sorted(ecarts):
            etat, geste, _ = ecarts[s]
            info(f"  {s} → état désiré « {etat} » : {geste}")
        if JSO:
            print(json.dumps({**stats,
                              "detail": {s: {"etat_desire": e, "geste": g}
                                         for s, (e, g, _) in sorted(ecarts.items())}},
                             ensure_ascii=False, indent=1))
        info("0 écrit : dry-run, rien n'est joué (le registre n'est pas touché)")
        return 1 if ecarts else 0

    durees = {}
    for s in sorted(ecarts):
        etat, geste, cible = ecarts[s]
        if geste.startswith("désindexer"):
            info(f"→ désindexation {s} ...")
            lr_desindexe(s, cible)
            for _ in range(60):  # le DELETE est ASYNCHRONE : poller jusqu'à purge réelle
                time.sleep(5)
                if s not in etat_lightrag():
                    info(f"  purge confirmée ({_ * 5 + 5}s)")
                    break
            else:
                info("  ! purge non confirmée après 300s")
            if s in z:
                marque_importe(reg, s, servi=False)
            else:
                marque_desactive(reg, s)
        else:
            info(f"→ ingestion {s} ...")
            d = lr_ingere(s, cible, description="INDEXÉ" if z[s]["tag"] else "IMPORTÉ")
            durees[s] = d
            marque_importe(reg, s, servi=bool(z[s]["tag"]))
    ecrire_registre(reg)

    z2, lr2, reg2 = etat_zotero(), etat_lightrag(), lire_registre()
    restants = calcule_ecarts(z2, lr2, reg2)
    info(f"ECARTS RESTANTS APRÈS SYNC : {len(restants)}")
    for s in sorted(restants):
        info(f"  ! {s}")
    if JSO:
        print(json.dumps({**stats, "durees": durees, "ecarts_restants": sorted(restants)},
                         ensure_ascii=False, indent=1))
    return 1 if restants else 0


if __name__ == "__main__":
    sys.exit(main())
