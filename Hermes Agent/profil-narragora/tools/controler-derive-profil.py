#!/usr/bin/env python3
"""Contrôle la dérive du profil installé contre sa source versionnée.

Le profil Hermes installé (~/.hermes/profiles/<nom>/) est une copie dérivée
de la distribution versionnée du dépôt (Hermes Agent/...). Rien
ne garantit mécaniquement leur cohérence : une correction portée sur une
seule des deux copies diverge silencieusement, et un `hermes profile update`
écrase la copie installée.

Ce script fait foi : il compare octet à octet chaque fichier déclaré
`distribution_owned` (récursivement) et rend compte de la dérive. Il ne
corrige rien, il constate. La source et le périmètre se lisent dans le
`distribution.yaml` du profil installé (clés `source` et
`distribution_owned`), jamais devinés depuis le nom du profil : le profil
n'est tenu fidèle qu'à ce que la distribution déclare posséder, le reste
de la source (outillage, stack gabarit) ne s'installe pas. Le
`distribution.yaml` lui-même est exclu : le fichier installé est régénéré
par Hermes à l'installation (clés `required`, `source`, `installed_at`,
reformatage), il n'est jamais octet à octet avec sa source.

Usage :
    controler-derive-profil.py <profil> [--json] [--ignorer-missing]

    <profil>            nom du profil installé (ex. narragora, know-how-4c)
    --json              sortie machine (JSON) pour l'agent, sinon prose lisible
    --ignorer-missing   fichiers de la distribution absents du profil :
                        signalés en avertissement, pas bloquants (le profil
                        n'est pas encore rafraîchi, p. ex. source enrichie
                        depuis l'installation)

Codes de sortie :
    0 : profil fidèle à sa source
    1 : dérive détectée (détails en sortie)
    2 : erreur d'usage, source ou profil introuvable, distribution.yaml
        illisible

Le tranchage d'une dérive revient au professionnel : reversement vers la
source (doctrine portable) ou déplacement en config/mémoire (fait local).
Ce script ne tranche pas.
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

ACCUEIL = Path.home()
PROFILS_INSTALL = ACCUEIL / ".hermes" / "profiles"


def lire_source(distribution_yaml: Path) -> Path | None:
    """Extrait la clé `source` du distribution.yaml (valeur directe ou
    premier item de liste), en rejoignant les lignes repliées.

    `hermes profile update` régénère le fichier et replie les valeurs
    longues (~80 colonnes) : une valeur se poursuit sur les lignes indentées
    qui suivent la clé ou l'item de liste, chemin à espaces compris. Les
    morceaux se joignent par une espace, les guillemets d'encadrement se
    retirent.
    """
    try:
        texte = distribution_yaml.read_text(encoding="utf-8")
    except OSError:
        return None
    morceaux: list[str] = []
    dans_source = False
    en_liste = False
    retrait_tiret = -1
    for ligne in texte.splitlines():
        if not ligne.strip() or ligne.lstrip().startswith("#"):
            continue
        if not ligne.startswith((" ", "\t")):
            if dans_source and morceaux:
                break  # la valeur est close, la clé suivante commence
            dans_source = ligne.startswith("source:")
            if dans_source:
                valeur = ligne.split(":", 1)[1].strip()
                if valeur:
                    morceaux.append(valeur)
            continue
        if not dans_source:
            continue
        corps = ligne.strip()
        if corps.startswith("- ") and not en_liste:
            en_liste = True
            retrait_tiret = len(ligne) - len(ligne.lstrip())
            morceaux.append(corps[2:].strip())
        elif corps.startswith("- ") and en_liste \
                and len(ligne) - len(ligne.lstrip()) <= retrait_tiret:
            break  # second item de liste : le premier est complet
        else:
            morceaux.append(corps)  # repli de la valeur ou de l'item
    if not morceaux:
        return None
    valeur = " ".join(morceaux)
    if len(valeur) >= 2 and valeur[0] in "\"'" and valeur[-1] == valeur[0]:
        valeur = valeur[1:-1]
    return Path(valeur) if valeur else None


def lire_distribution_owned(distribution_yaml: Path) -> list[str] | None:
    """Extrait la clé `distribution_owned` (liste d'items, entrées avec ou sans slash final)."""
    try:
        texte = distribution_yaml.read_text(encoding="utf-8")
    except OSError:
        return None
    entrees: list[str] = []
    dans_owned = False
    for ligne in texte.splitlines():
        if not ligne.strip() or ligne.lstrip().startswith("#"):
            continue
        if not ligne.startswith((" ", "\t")):
            dans_owned = ligne.startswith("distribution_owned:")
            continue
        if dans_owned:
            valeur = ligne.strip().lstrip("-").strip()
            if valeur:
                entrees.append(valeur.rstrip("/"))
    return entrees or None


def empreinte(chemin: Path) -> str | None:
    try:
        return hashlib.sha256(chemin.read_bytes()).hexdigest()
    except OSError:
        return None


def fichiers_de_distribution(source: Path, owned: list[str]) -> list[Path]:
    """Fichiers à comparer : le contenu des entrées distribution_owned, sauf artefacts."""
    exclus = {"site", ".git", "distribution.yaml"}
    fichiers: list[Path] = []
    for entree in owned:
        racine = source / entree
        if racine.is_file():
            fichiers.append(racine)
        elif racine.is_dir():
            fichiers += sorted(
                p for p in racine.rglob("*")
                if p.is_file() and not (exclus & set(p.parts))
            )
    return fichiers


def controler(profil: str, ignorer_missing: bool) -> dict:
    installe = PROFILS_INSTALL / profil
    rapport = {"profil": profil, "installe": str(installe),
               "source": None, "manquants": [], "divergents": [], "fidèles": 0}

    if not installe.is_dir():
        rapport["erreur"] = f"profil installé introuvable : {installe}"
        return rapport

    distribution_yaml = installe / "distribution.yaml"
    if not distribution_yaml.is_file():
        rapport["erreur"] = f"distribution.yaml introuvable : {distribution_yaml} " \
                            "(profil hors distribution, rien à contrôler)"
        return rapport
    source = lire_source(distribution_yaml)
    if source is None:
        rapport["erreur"] = f"clé `source` illisible dans {distribution_yaml}"
        return rapport
    rapport["source"] = str(source)

    owned = lire_distribution_owned(distribution_yaml)
    if owned is None:
        rapport["erreur"] = f"clé `distribution_owned` illisible dans {distribution_yaml}"
        return rapport
    rapport["perimetre"] = owned

    if not source.is_dir():
        rapport["erreur"] = f"source introuvable : {source} " \
                            "(chemin du distribution.yaml périmé ? le prochain " \
                            "`hermes profile update` échouera aussi)"
        return rapport

    for f in fichiers_de_distribution(source, owned):
        rel = f.relative_to(source)
        cible = installe / rel
        if not cible.exists():
            rapport["manquants"].append(str(rel))
        elif empreinte(f) != empreinte(cible):
            rapport["divergents"].append(str(rel))
        else:
            rapport["fidèles"] += 1

    rapport["derive"] = bool(rapport["divergents"]) or (
        bool(rapport["manquants"]) and not ignorer_missing)
    return rapport


def en_prose(rapport: dict) -> str:
    if "erreur" in rapport:
        return f"ERREUR : {rapport['erreur']}"
    lignes = [f"Profil : {rapport['profil']}",
              f"Source : {rapport['source']}",
              f"Fidèles : {rapport['fidèles']} fichiers identiques"]
    if rapport["manquants"]:
        lignes.append(f"Manquants dans le profil installé ({len(rapport['manquants'])}) :")
        lignes += [f"  - {m}" for m in rapport["manquants"]]
    if rapport["divergents"]:
        lignes.append(f"Divergents ({len(rapport['divergents'])}) :")
        lignes += [f"  - {d}" for d in rapport["divergents"]]
    lignes.append("Verdict : " + ("DÉRIVE DÉTECTÉE" if rapport["derive"] else "PROFIL FIDÈLE"))
    return "\n".join(lignes)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Contrôle la dérive du profil installé contre sa source versionnée.")
    parser.add_argument("profil", help="nom du profil installé (ex. narragora)")
    parser.add_argument("--json", action="store_true", help="sortie JSON pour l'agent")
    parser.add_argument("--ignorer-missing", action="store_true",
                        help="fichiers manquants signalés mais non bloquants")
    args = parser.parse_args()

    rapport = controler(args.profil, args.ignorer_missing)
    if "erreur" in rapport:
        print(json.dumps(rapport, ensure_ascii=False) if args.json else en_prose(rapport),
              file=sys.stderr)
        return 2

    print(json.dumps(rapport, ensure_ascii=False) if args.json else en_prose(rapport))
    return 1 if rapport["derive"] else 0


if __name__ == "__main__":
    sys.exit(main())
