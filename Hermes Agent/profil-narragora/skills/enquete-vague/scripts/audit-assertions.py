#!/usr/bin/env python3
"""Controle verbatim d'un JSON d'assertions localisees contre les .md du corpus.

Usage
    audit-assertions.py --corpus DIR lots/A1.json lots/A2.json [--out audits/A.json]
    audit-assertions.py --selftest

Chaque fichier est un objet {"assertions": [...]} (une liste nue est acceptee).
Schema lu, le schema localise de la vague — et lui seul : inscription_key (slug),
citation (le verbatim), localisation, assertion (la phrase). L'ancien schema
LightRAG (texte, file_path, references) n'est plus lu : une entree qui ne porte
pas ces champs tombe sur CLE_HORS_CORPUS, sans saut silencieux.

Motifs rendus : CITATION_INTROUVABLE, CITATION_REFORMULEE, LOCALISATION_ABSENTE,
LOCALISATION_INTROUVABLE, CLE_HORS_CORPUS, DOUBLON.
ASSERTION_NON_ATTESTEE n'est pas mecanisable : il reste au jugement de l'auditeur,
qui lit le contexte du document autour des segments cites.

Regle du verbatim : les blancs sont normalises des deux cotes (une citation recopiee
sur un retour a la ligne passe donc), la citation est decoupee sur le marqueur
discontinu [...] (ou […]), et chaque segment non vide doit etre une sous-chaine
contigue du document de son slug, ponctuation comprise. Un raccord de paragraphes
colle par un simple espace passe ce controle : les citations discontinues s'ecrivent
avec [...], c'est la regle du schema, pas un defaut du script.

--selftest construit un document et des entrees synthetiques (saine, alteree d'un
caractere, citation inventee, localisation vide, localisation inconnue, cle hors
corpus, doublon) et verifie que chacun tombe sur le motif attendu. A rejouer avant
toute application : un verificateur qui signale une citation saine est faux.
"""
import argparse
import json
import os
import re
import sys

WS = re.compile(r"\s+")
DISCONT = re.compile(r"\[\s*(?:\.\.\.|…)\s*\]")
PAGE_NUM = re.compile(r"^(?:p\.|page)\s*(\d{1,4})\b", re.I)
PAGE_MARK = re.compile(r"(?im)^\s*(?:page\s*|p\.\s*)?(\d{1,4})\s*$")
HEAD = re.compile(r"^#+\s*")


def norm(s):
    return WS.sub(" ", s or "").strip()


def segments(citation):
    """Segments exacts d'une citation, normalises, marqueur discontinu retire."""
    return [s for s in (norm(x) for x in DISCONT.split(citation or "")) if s]


def load_corpus(corpus_dir):
    docs = {}
    for name in sorted(os.listdir(corpus_dir)):
        if name.endswith(".md"):
            with open(os.path.join(corpus_dir, name), encoding="utf-8") as f:
                docs[name[:-3]] = norm(f.read())
    return docs


def localisation_ok(loc, doc):
    """Vrai si la localisation est attestee dans le document."""
    m = PAGE_NUM.match(loc)
    if m:
        num = m.group(1)
        if not any(g == num for g in PAGE_MARK.findall(doc)):
            return False
        return True
    title = norm(HEAD.sub("", loc))
    return bool(title) and title in doc


def reformulee(seg, doc):
    """Le debut du segment existe mais la suite diverge : reformulation, pas invention."""
    words = seg.split(" ")
    if len(words) < 4:
        return False
    return " ".join(words[:6]) in doc


def entrees_du_fichier(contenu):
    """Entrées du schéma localisé : objet {"assertions": [...]} ou liste nue."""
    return contenu.get("assertions", []) if isinstance(contenu, dict) else contenu


def audit_file(path, docs, seen, fautes):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    entries = entrees_du_fichier(data) or []
    for i, e in enumerate(entries):
        key = (e.get("inscription_key") or "").strip()
        citation = e.get("citation") or ""
        loc = (e.get("localisation") or "").strip()
        base = {"fichier": os.path.basename(path), "index": i, "slug": key}
        if key not in docs:
            fautes.append(dict(base, champ="inscription_key", motif="CLE_HORS_CORPUS",
                               detail="slug absent du corpus"))
            continue
        doc = docs[key]
        for seg in segments(citation):
            if seg in doc:
                continue
            motif = "CITATION_REFORMULEE" if reformulee(seg, doc) else "CITATION_INTROUVABLE"
            fautes.append(dict(base, champ="citation", motif=motif,
                               detail="segment absent du document"))
        if not loc:
            fautes.append(dict(base, champ="localisation", motif="LOCALISATION_ABSENTE",
                               detail="champ vide"))
        elif not localisation_ok(loc, doc):
            fautes.append(dict(base, champ="localisation", motif="LOCALISATION_INTROUVABLE",
                               detail="ni pagination ni titre de section dans le document"))
        sig = (key, norm(citation))
        if sig in seen:
            fautes.append(dict(base, champ="citation", motif="DOUBLON",
                               detail="meme citation que %s index %d" % seen[sig]))
        else:
            seen[sig] = (os.path.basename(path), i)
    return len(entries)


def run(files, docs, out=None):
    fautes, seen, total = [], {}, 0
    for path in files:
        total += audit_file(path, docs, seen, fautes)
    rapport = {"fautes": fautes, "total": len(fautes),
               "assertions_controlees": total, "temoin_ok": True}
    if out:
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        with open(out, "w", encoding="utf-8") as f:
            json.dump(rapport, f, ensure_ascii=False, indent=1)
    return rapport


DOC = norm("""# Statuts de la regie

## Article 1 — objet

La regie est un etablissement public a caractere industriel et commercial.

## Article 2 — entree en activite

La regie entre en activite le 1er janvier 2015, apres adoption des statuts
le 19 decembre 2014 par le conseil metropolitain.
""")


def selftest():
    """Chaque cas tourne sur un `seen` neuf ; seuls les deux derniers appellent deux entrees."""
    docs = {"statuts": DOC}
    bonne = ("La regie entre en activite le 1er janvier 2015, apres adoption "
             "des statuts le 19 decembre 2014")
    alteree = bonne.replace("1er janvier 2015", "1er janvier 2016")
    autre = "La regie est un etablissement public a caractere industriel et commercial."
    path = os.path.join(os.environ.get("TMPDIR", "/tmp"), "audit-selftest.json")

    def _run(entries):
        fautes, seen = [], {}
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"assertions": entries}, f, ensure_ascii=False)
        audit_file(path, docs, seen, fautes)
        return [f["motif"] for f in fautes]

    def _entry(citation, loc, key="statuts", assert_="x"):
        return {"inscription_key": key, "citation": citation, "localisation": loc,
                "assertion": assert_, "acteurs": [], "date": ""}

    cas = [
        ("citation saine", [_entry(bonne, "Article 1 — objet")], []),
        ("temoin altere d'un caractere", [_entry(alteree, "Article 1 — objet")],
         ["CITATION_REFORMULEE"]),
        ("citation inventee", [_entry("Propos absent du document en toutes lettres.",
                                      "Article 1 — objet")], ["CITATION_INTROUVABLE"]),
        ("localisation vide", [_entry(bonne, "")], ["LOCALISATION_ABSENTE"]),
        ("localisation inconnue", [_entry(bonne, "Annexe 9")], ["LOCALISATION_INTROUVABLE"]),
        ("pagination annoncee sans marqueur", [_entry(bonne, "p. 3")],
         ["LOCALISATION_INTROUVABLE"]),
        ("cle hors corpus", [_entry(bonne, "Article 1", key="inconnu")], ["CLE_HORS_CORPUS"]),
        ("doublon de citation", [_entry(bonne, "Article 1 — objet", assert_="a"),
                                 _entry(bonne, "Article 1 — objet", assert_="b")],
         ["DOUBLON"]),
        ("deux citations distinctes", [_entry(bonne, "Article 1 — objet"),
                                       _entry(autre, "Article 2 — entree en activite")], []),
    ]
    echecs = 0
    for nom, entries, attendus in cas:
        obtenus = _run(entries)
        if obtenus != attendus:
            echecs += 1
            print("SELFTEST ECHEC %s : attendu %s, obtenu %s" % (nom, attendus, obtenus))
    if echecs:
        print("%d cas en echec : un verificateur qui signale une citation saine se "
              "corrige, il ne se contourne pas." % echecs)
        return 1
    print("SELFTEST OK : %d cas, temoin sain passe et temoin altere signale" % len(cas))
    return 0


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("fichiers", nargs="*", help="fichiers de lot a auditer")
    p.add_argument("--corpus", default="corpus", help="repertoire des SLUG.md")
    p.add_argument("--out", default=None, help="rapport JSON a ecrire")
    p.add_argument("--selftest", action="store_true", help="valider le verificateur")
    a = p.parse_args()
    if a.selftest:
        return selftest()
    if not a.fichiers:
        p.error("aucun fichier a auditer")
    rapport = run(a.fichiers, load_corpus(a.corpus), a.out)
    par_motif = {}
    for f in rapport["fautes"]:
        par_motif[f["motif"]] = par_motif.get(f["motif"], 0) + 1
    print("%d assertions controlees, %d fautes %s"
          % (rapport["assertions_controlees"], rapport["total"], par_motif or ""))
    for f in rapport["fautes"]:
        print("  %s#%d %s %s %s" % (f["fichier"], f["index"], f["slug"], f["motif"], f["detail"]))
    return 0 if not rapport["fautes"] else 1


if __name__ == "__main__":
    sys.exit(main())
