#!/usr/bin/env python3
"""Plan de découpe d'un corpus Markdown pour l'extraction déléguée.

Usage :
    plan-tranches.py REPERTOIRE [--seuil 120000] [--cible 80000]
                     [--assertions-json assertions_vague1.json]

Affiche, pour chaque .md du répertoire, son volume (caractères, lignes) ; pour
tout fichier dépassant le seuil, les plages de lignes de ses tranches — les
frontières se posent sur le titre markdown le plus proche de chaque fraction —
avec le volume de chacune. Les tâches des sous-agents se transmettent ensuite
en plages de lignes (read_file avec offset/limit).

--assertions-json lit le schéma localisé de la vague (objet {"assertions": […]}
ou liste nue ; une entrée porte inscription_key = slug, citation, localisation,
assertion) et ajoute, par fichier, le nombre d'assertions déjà extraites : c'est
ce compte qui équilibre les lots et les tranches, jamais une impression de
lecture. Les slugs du JSON sans .md et les .md sans assertion sont nommés à la
fin ; ce plan ne rend pas de jugement d'audit (c'est le rôle d'audit-assertions.py).
"""
import argparse
import json
import os
import re
import sys

HEAD = re.compile(r"^#{1,3} ")


def plan(path, seuil, cible):
    with open(path, encoding="utf-8") as f:
        lines = f.read().split("\n")
    sizes = [len(l) + 1 for l in lines]
    total = sum(sizes) - 1
    if total <= seuil:
        return None
    n = max(2, min(3, (total + cible - 1) // cible))
    heads = [i for i, l in enumerate(lines) if HEAD.match(l)]
    bounds = [0]
    if heads:
        cum = [0]
        for s in sizes:
            cum.append(cum[-1] + s)
        for k in range(1, n):
            target = total * k / n
            near = min(heads, key=lambda i: abs(cum[i] - target))
            if near > bounds[-1]:
                bounds.append(near)
    bounds.append(len(lines))
    segs = []
    for i in range(len(bounds) - 1):
        a, b = bounds[i], bounds[i + 1]
        segs.append((a + 1, b, max(0, sum(sizes[a:b]) - 1)))
    return total, len(lines), segs


def charger_assertions(chemin):
    """{slug: nombre d'assertions} du JSON localisé (inscription_key = slug)."""
    with open(chemin, encoding="utf-8") as f:
        contenu = json.load(f)
    entrees = contenu.get("assertions", []) if isinstance(contenu, dict) else contenu
    compte = {}
    for entree in entrees or []:
        slug = (entree.get("inscription_key") or "").strip()
        if slug:
            compte[slug] = compte.get(slug, 0) + 1
    return compte


def main():
    p = argparse.ArgumentParser()
    p.add_argument("repertoire")
    p.add_argument("--seuil", type=int, default=120000,
                   help="au-delà, le document se découpe")
    p.add_argument("--cible", type=int, default=80000,
                   help="volume visé par tranche")
    p.add_argument("--assertions-json", default=None,
                   help="JSON d'assertions localisées : compte par slug (schéma localisé)")
    a = p.parse_args()
    if not os.path.isdir(a.repertoire):
        sys.exit("répertoire introuvable : %s" % a.repertoire)
    fichiers = sorted(f for f in os.listdir(a.repertoire) if f.endswith(".md"))
    if not fichiers:
        sys.exit("aucun .md dans %s" % a.repertoire)
    compte = charger_assertions(a.assertions_json) if a.assertions_json else {}
    grand_total = 0
    total_assertions = 0
    for nom in fichiers:
        slug = nom[:-3]
        n_assertions = compte.get(slug)
        suffixe = "" if n_assertions is None else "  %4d assertions" % n_assertions
        res = plan(os.path.join(a.repertoire, nom), a.seuil, a.cible)
        if res is None:
            with open(os.path.join(a.repertoire, nom), encoding="utf-8") as f:
                t = f.read()
            print("%-26s %7d car %5d lignes  (entier)%s"
                  % (slug, len(t), t.count("\n") + 1, suffixe))
            grand_total += len(t)
            total_assertions += n_assertions or 0
            continue
        total, nlignes, segs = res
        grand_total += total
        total_assertions += n_assertions or 0
        print("%-26s %7d car %5d lignes  DECOUPER en %d%s"
              % (slug, total, nlignes, len(segs), suffixe))
        for (deb, fin, chars) in segs:
            print("    lignes %5d-%-5d  %7d car" % (deb, fin, chars))
    print("TOTAL %d fichiers, %d caractères%s"
          % (len(fichiers), grand_total,
             "" if not compte else ", %d assertions" % total_assertions))
    if compte:
        slugs = {nom[:-3] for nom in fichiers}
        sans_fichier = sorted(slug for slug in compte if slug not in slugs)
        sans_assertion = sorted(slug for slug in slugs if not compte.get(slug))
        if sans_fichier:
            print("SLUGS SANS FICHIER : %s" % ", ".join(sans_fichier))
        if sans_assertion:
            print("FICHIERS SANS ASSERTION : %s" % ", ".join(sans_assertion))


if __name__ == "__main__":
    main()
