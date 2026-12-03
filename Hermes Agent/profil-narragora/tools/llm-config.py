#!/usr/bin/env python3
"""llm-config.py : applique narragora-config.yaml aux consommateurs LLM du poste.

narragora-config.yaml (Hermes Agent/) est le point d'entrée unique des
fournisseurs, endpoints et modèles LLM du dispositif. Le script :

  1. lit le YAML et résout les clés des fournisseurs (environment du poste,
     puis ~/.hermes/.env), sans jamais afficher une valeur de clé ;
  2. vérifie chaque modèle contre le catalogue réel de son fournisseur
     (GET /models, GET /embeddings/models pour l'embedding OpenRouter), puis
     par un appel réel (chat : la réponse doit être un texte simple, pas des
     blocs thinking ; embedding : la dimension doit être celle du YAML) ;
  3. affiche le diff de chaque fichier visé (dry-run par défaut) ;
  4. avec --apply, réécrit uniquement les lignes gérées, puis affiche les
     gestes de suite (force-recreate, rebuild des vecteurs si l'embedding a
     changé, commit du .env.lightrag versionné, commandes hermes des profils).

Périmètre : le .env de la stack (Hindsight), les .env privés et les
.env.lightrag versionnés de toutes les instances LightRAG déclarées sous
instances_lightrag (chemin retrouvé par le nom du conteneur dans le compose de
la stack), les profils Hermes listés dans le YAML. Rien d'autre n'est lu ni
écrit.

Fichiers ciblés :
  ~/.narragora/.env                       HINDSIGHT_API_LLM_BASE_URL, HINDSIGHT_API_LLM_MODEL,
                                          HINDSIGHT_API_LLM_API_KEY, HINDSIGHT_API_LLM_REASONING_EFFORT
  <RAG>/.env (instance)                   LLM_BINDING, LLM_BINDING_HOST, LLM_MODEL,
                                          LLM_BINDING_API_KEY, OPENAI_LLM_REASONING_EFFORT,
                                          QUERY_LLM_MODEL, QUERY_OPENAI_LLM_REASONING_EFFORT,
                                          QUERY_LLM_BINDING, QUERY_LLM_BINDING_HOST,
                                          QUERY_LLM_BINDING_API_KEY (si le chat change de fournisseur),
                                          EMBEDDING_BINDING_HOST, EMBEDDING_BINDING_API_KEY
  <RAG>/env/.env.lightrag (versionné)     EMBEDDING_MODEL, EMBEDDING_DIM,
                                          EMBEDDING_USE_BASE64 (identité du corpus)
  ~/.hermes/profiles/<nom>/.env           la clé du profil listé dans profils_hermes
                                          (+ hermes config set model.*, providers.*,
                                          agent.reasoning_effort)

L'effort de raisonnement se lit dans le bloc llm de chaque app (clé
effort_raisonnement), une app qui n'en déclare pas ne voit aucune ligne
écrite : le réglage reste celui du poste.

Une instance LightRAG a deux rôles LLM distincts, deux blocs dans le YAML.
extraction construit le graphe (LLM_MODEL, OPENAI_LLM_REASONING_EFFORT),
il lui faut un modèle à réponse texte simple et un effort bas. chat répond
aux requêtes (QUERY_LLM_MODEL, QUERY_OPENAI_LLM_REASONING_EFFORT), il peut
prendre l'effort haut sans gêner l'extraction. Un bloc llm reste accepté
comme nom d'extraction pour les YAML antérieurs.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request

try:
    import yaml
except ImportError:
    raise SystemExit("ERREUR : PyYAML absent du python3 du poste (paquet python3-yaml).")

# --------------------------------------------------------------------------- #
# Chemins
# --------------------------------------------------------------------------- #
DEFAUT_YAML = os.path.normpath(os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "..", "narragora-config.yaml"))
DEFAUT_ENV_STACK = os.path.expanduser("~/.narragora/.env")
DEFAUT_COMPOSE = os.path.expanduser("~/.narragora/docker-compose.yml")
DEFAUT_ENV_HERMES = os.path.expanduser("~/.hermes/.env")
DEFAUT_PROFILS = os.path.expanduser("~/.hermes/profiles")

CLES_MASQUEES = {"HINDSIGHT_API_LLM_API_KEY", "LLM_BINDING_API_KEY", "EMBEDDING_BINDING_API_KEY"}
SEPAR = "-" * 72


def p(texte=""):
    print(texte)


def charger_yaml(chemin):
    with open(chemin, encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}
    if "providers" not in cfg or "apps" not in cfg:
        raise SystemExit("ERREUR : le YAML %s n'a pas de blocs providers/apps." % chemin)
    return cfg


# --------------------------------------------------------------------------- #
# Clés (jamais affichées)
# --------------------------------------------------------------------------- #
def lire_valeur_env(chemin, nom):
    if not os.path.isfile(chemin):
        return None
    with open(chemin, encoding="utf-8") as f:
        for ligne in f:
            m = re.match(r"^\s*(?:export\s+)?%s\s*=\s*(.+?)\s*$" % re.escape(nom), ligne)
            if m:
                return m.group(1).strip().strip("'\"")
    return None


def resoudre_cle(key_env):
    """Environment d'abord, puis ~/.hermes/.env. Renvoie la valeur ou None."""
    valeur = os.environ.get(key_env, "")
    if valeur:
        return valeur.strip()
    return lire_valeur_env(DEFAUT_ENV_HERMES, key_env)


# --------------------------------------------------------------------------- #
# Réécriture des .env (dry-run ou apply)
# --------------------------------------------------------------------------- #
def lire_lignes_env(chemin):
    if not os.path.isfile(chemin):
        raise SystemExit("ERREUR : fichier absent : %s" % chemin)
    with open(chemin, encoding="utf-8") as f:
        return f.read().splitlines()


def diff_env(chemin, mises_a_jour):
    """Liste (cle, ancien, nouveau) des lignes qui changent ; ancien None si absentes."""
    lignes = lire_lignes_env(chemin)
    courants = {}
    for ligne in lignes:
        m = re.match(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=", ligne)
        if m:
            courants[m.group(1)] = ligne.split("=", 1)[1].strip().strip("'\"")
    ecarts = []
    for cle, nouvelle in mises_a_jour.items():
        if courants.get(cle) != nouvelle:
            ecarts.append((cle, courants.get(cle), nouvelle))
    return ecarts


def afficher_ecarts(chemin, ecarts):
    p()
    p("Fichier : %s" % chemin)
    if not ecarts:
        p("  déjà conforme, rien à faire")
        return
    for cle, ancien, nouveau in ecarts:
        masque = cle in CLES_MASQUEES
        v_ancien = "***" if (masque and ancien) else ancien
        v_nouveau = "***" if masque else nouveau
        if ancien is None:
            p("  + %s = %s" % (cle, v_nouveau))
        else:
            p("  ~ %s : %s -> %s" % (cle, v_ancien, v_nouveau))


def appliquer_env(chemin, mises_a_jour):
    """Réécrit les lignes gérées en place, préserve le reste et les droits."""
    lignes = lire_lignes_env(chemin)
    ecarts = diff_env(chemin, mises_a_jour)
    if not ecarts:
        return False
    vues = set()
    sortie = []
    for ligne in lignes:
        m = re.match(r"^(\s*)(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=", ligne)
        if m and m.group(2) in mises_a_jour and m.group(2) not in vues:
            cle = m.group(2)
            vues.add(cle)
            sortie.append("%s%s=%s" % (m.group(1), cle, mises_a_jour[cle]))
        else:
            sortie.append(ligne)
    for cle, _, nouvelle in ecarts:
        if cle not in vues:
            sortie.append("%s=%s" % (cle, nouvelle))
            vues.add(cle)
    perms = os.stat(chemin).st_mode & 0o777
    with open(chemin, "w", encoding="utf-8") as f:
        f.write("\n".join(sortie) + "\n")
    os.chmod(chemin, perms)
    return True


# --------------------------------------------------------------------------- #
# Vérifications fournisseurs (catalogue + appels réels)
# --------------------------------------------------------------------------- #
def appel_http(methode, url, cle=None, corps=None, timeout=30):
    requete = urllib.request.Request(url, method=methode)
    if cle:
        requete.add_header("Authorization", "Bearer %s" % cle)
    donnees = None
    if corps is not None:
        requete.add_header("Content-Type", "application/json")
        donnees = json.dumps(corps).encode("utf-8")
    try:
        with urllib.request.urlopen(requete, donnees, timeout=timeout) as reponse:
            return reponse.status, json.loads(reponse.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        corps_erreur = e.read().decode("utf-8", "replace")[:300]
        return e.code, {"erreur": corps_erreur}
    except Exception as e:  # réseau, timeout
        return 0, {"erreur": str(e)}


def erreur_lisible(corps):
    if isinstance(corps, dict) and "erreur" in corps:
        if isinstance(corps["erreur"], dict):
            err = corps["erreur"]
            return "%s %s" % (err.get("code", ""), err.get("message", corps["erreur"]))
        return str(corps["erreur"])[:250]
    return json.dumps(corps)[:250]


def extraire_ids_catalogue(corps):
    ids = set()
    if isinstance(corps, dict):
        for entree in corps.get("data", []) or []:
            if isinstance(entree, dict) and "id" in entree:
                ids.add(entree["id"])
        for entree in corps.get("models", []) or []:
            if isinstance(entree, dict):
                ids.add(entree.get("id") or entree.get("name") or "")
    return ids


def verifier_chat(base_url, cle, modele):
    """Catalogue puis appel réel : la réponse doit être un texte simple (str)."""
    statut, corps = appel_http("GET", base_url.rstrip("/") + "/models", cle)
    if statut != 200:
        return False, "catalogue injoignable (%s) : %s" % (statut, erreur_lisible(corps))
    if modele not in extraire_ids_catalogue(corps):
        return False, "modele %s absent du catalogue %s/models" % (modele, base_url)
    statut, corps = appel_http("POST", base_url.rstrip("/") + "/chat/completions", cle,
                               {"model": modele, "messages": [{"role": "user", "content": "ping"}],
                                "max_tokens": 8})
    if statut != 200:
        return False, "appel reel %s refuse (%s) : %s" % (modele, statut, erreur_lisible(corps))
    try:
        contenu = corps["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        return False, "reponse inattendue (pas de choices[0].message.content)"
    if not isinstance(contenu, str):
        return False, ("le modele repond en blocs (liste), pas en texte simple : "
                       "interdit pour LightRAG v1.5.8, epingler un autre modele")
    return True, "ok"


def verifier_embedding(base_url, cle, modele, dim):
    """Catalogue (embeddings/models chez OpenRouter) puis appel réel, dimension exacte."""
    statut, corps = appel_http("GET", base_url.rstrip("/") + "/embeddings/models", cle)
    catalogue_ok = statut == 200 and modele in extraire_ids_catalogue(corps)
    if not catalogue_ok:
        statut2, corps2 = appel_http("GET", base_url.rstrip("/") + "/models", cle)
        catalogue_ok = statut2 == 200 and modele in extraire_ids_catalogue(corps2)
    if not catalogue_ok:
        return False, "modele %s absent des catalogues d'embedding de %s" % (modele, base_url)
    statut, corps = appel_http("POST", base_url.rstrip("/") + "/embeddings", cle,
                               {"model": modele, "input": "ping"})
    if statut != 200:
        return False, "appel reel %s refuse (%s) : %s" % (modele, statut, erreur_lisible(corps))
    try:
        vecteur = corps["data"][0]["embedding"]
        dimension = len(vecteur)
    except (KeyError, IndexError, TypeError):
        return False, "reponse inattendue (pas de data[0].embedding)"
    if dimension != dim:
        return False, ("dimension reelle %d != dimension du YAML %d : "
                       "corriger le YAML, la dimension est l'identite du corpus"
                       % (dimension, dim))
    return True, "ok (dim %d)" % dimension


# --------------------------------------------------------------------------- #
# Profils Hermes
# --------------------------------------------------------------------------- #
def commandes_profil(nom, llm, provider):
    """Commandes hermes config set du bloc modele (doctrine du profil installateur)."""
    commandes = ["hermes -p %s config set model.default %s" % (nom, llm["model"]),
                 "hermes -p %s config set model.provider %s" % (nom, provider["hermes"]["nom"])]
    hermes_bloc = provider.get("hermes") or {}
    if hermes_bloc.get("api"):
        commandes.append("hermes -p %s config set providers.%s.api %s"
                         % (nom, hermes_bloc["nom"], hermes_bloc["api"]))
    if hermes_bloc.get("default_model"):
        commandes.append("hermes -p %s config set providers.%s.default_model %s"
                         % (nom, hermes_bloc["nom"], hermes_bloc["default_model"]))
    commandes.append("hermes -p %s config set model.key_env %s" % (nom, provider["key_env"]))
    if llm.get("effort_raisonnement"):
        commandes.append("hermes -p %s config set agent.reasoning_effort %s"
                         % (nom, llm["effort_raisonnement"]))
    return commandes


def chemin_env_profil(nom):
    return os.path.join(DEFAUT_PROFILS, nom, ".env")


# --------------------------------------------------------------------------- #
# Compose de la stack : retrouver une instance par son nom de conteneur
# --------------------------------------------------------------------------- #
def charger_compose(chemin):
    if not os.path.isfile(chemin):
        raise SystemExit("ERREUR : compose de la stack absent : %s" % chemin)
    with open(chemin, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def charger_env_fichier(chemin):
    """Toutes les variables d'un .env, pour l'interpolation du compose."""
    valeurs = {}
    if not os.path.isfile(chemin):
        return valeurs
    with open(chemin, encoding="utf-8") as f:
        for ligne in f:
            if ligne.lstrip().startswith("#"):
                continue
            m = re.match(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$", ligne)
            if m:
                valeurs[m.group(1)] = m.group(2).strip().strip("'\"")
    return valeurs


def interposer(texte, valeurs):
    """Remplace ${VAR} et ${VAR:-defaut} (environment du poste, puis .env de la stack)."""
    def remplacer(m):
        nom, defaut = m.group(1), m.group(2)
        valeur = os.environ.get(nom) or valeurs.get(nom)
        return valeur if valeur else (defaut if defaut is not None else m.group(0))
    return re.sub(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?::-([^}]*))?\}", remplacer, str(texte))


def nom_conteneur(projet, service, bloc):
    """Nom du conteneur : container_name, sinon <projet>-<service>-1."""
    if (bloc or {}).get("container_name"):
        return (bloc or {})["container_name"]
    return "%s-%s-1" % (projet, service)


def resoudre_instance(chemin_compose, nom_conteneur_vise, valeurs_env):
    """(service, .env prive, .env.lightrag versionne) de l'instance nommee."""
    cfg = charger_compose(chemin_compose)
    projet = cfg.get("name") or os.path.basename(
        os.path.dirname(os.path.abspath(chemin_compose)))
    services = cfg.get("services") or {}
    trouves = [s for s, b in services.items()
               if nom_conteneur(projet, s, b) == nom_conteneur_vise]
    if not trouves:
        raise SystemExit(
            "ERREUR : aucun service du compose %s ne porte le conteneur %s "
            "(le compose nomme <projet>-<service>-1, projet %s)."
            % (chemin_compose, nom_conteneur_vise, projet))
    if len(trouves) > 1:
        raise SystemExit("ERREUR : plusieurs services portent le conteneur %s : %s."
                         % (nom_conteneur_vise, ", ".join(sorted(trouves))))
    service = trouves[0]
    bloc = services[service] or {}
    base = os.path.dirname(os.path.abspath(chemin_compose))

    def absolu(chemin):
        return chemin if os.path.isabs(chemin) else os.path.normpath(
            os.path.join(base, chemin))

    prive = None
    for volume in bloc.get("volumes") or []:
        if isinstance(volume, dict):
            source, cible = volume.get("source"), volume.get("target")
        else:
            morceaux = str(volume).split(":")
            if len(morceaux) < 2:
                continue
            source, cible = morceaux[0], morceaux[1]
        source = interposer(source, valeurs_env) if source else source
        cible = interposer(cible, valeurs_env) if cible else cible
        if cible == "/app/.env" and source:
            prive = absolu(source)
    if not prive:
        raise SystemExit("ERREUR : le service %s ne monte pas /app/.env, son .env "
                         "prive reste introuvable." % service)

    versionne = None
    for entree in bloc.get("env_file") or []:
        chemin = entree.get("path") if isinstance(entree, dict) else entree
        if chemin:
            chemin = interposer(str(chemin), valeurs_env)
        if chemin and chemin.endswith("/env/.env.lightrag"):
            versionne = absolu(chemin)
    if not versionne:
        raise SystemExit("ERREUR : le service %s ne declare pas son env_file "
                         "env/.env.lightrag, l'identite du corpus reste "
                         "introuvable." % service)
    for chemin in (prive, versionne):
        if not os.path.isfile(chemin):
            raise SystemExit("ERREUR : fichier absent pour l'instance %s : %s"
                             % (nom_conteneur_vise, chemin))
    return service, prive, versionne


# --------------------------------------------------------------------------- #
# Corps
# --------------------------------------------------------------------------- #
def main():
    analyseur = argparse.ArgumentParser(
        description="Applique narragora-config.yaml aux consommateurs LLM (dry-run par defaut).")
    analyseur.add_argument("--apply", action="store_true",
                           help="ecrit reellement les fichiers (defaut : dry-run)")
    analyseur.add_argument("--sans-verif", action="store_true",
                           help="saute les verifications fournisseurs (catalogue et appels reels)")
    analyseur.add_argument("--yaml", default=DEFAUT_YAML, help="chemin du narragora-config.yaml")
    analyseur.add_argument("--env-stack", default=DEFAUT_ENV_STACK,
                           help="chemin du .env de la stack")
    analyseur.add_argument("--compose", default=None,
                           help="chemin du compose de la stack (defaut : docker-compose.yml "
                                "a cote du .env de la stack)")
    args = analyseur.parse_args()

    cfg = charger_yaml(args.yaml)
    providers = cfg["providers"]
    actif = cfg.get("provider_actif")

    def provider_de(bloc_llm, contexte):
        nom = bloc_llm.get("provider", actif)
        if nom not in providers:
            raise SystemExit("ERREUR : fournisseur %s inconnu (bloc %s)." % (nom, contexte))
        return nom, providers[nom]

    # --- résolution des blocs ---------------------------------------------- #
    blocs = {}
    if "llm" in (cfg["apps"].get("hindsight") or {}):
        blocs["hindsight"] = provider_de(cfg["apps"]["hindsight"]["llm"], "hindsight")

    compose = args.compose or os.path.join(
        os.path.dirname(os.path.abspath(args.env_stack)), "docker-compose.yml")
    valeurs_env = charger_env_fichier(args.env_stack)
    instances = {}
    for nom_instance, bloc in (cfg.get("instances_lightrag") or {}).items():
        bloc = bloc or {}
        if "embedding" not in bloc:
            continue
        extraction = bloc.get("extraction") or bloc.get("llm")
        if not extraction:
            raise SystemExit("ERREUR : instance %s sans bloc extraction (ou llm) "
                             "dans %s." % (nom_instance, args.yaml))
        service, chemin_prive, chemin_versionne = resoudre_instance(
            compose, nom_instance, valeurs_env)
        instances[nom_instance] = {
            "bloc": bloc,
            "service": service,
            "prive": chemin_prive,
            "versionne": chemin_versionne,
            "extraction": provider_de(extraction, nom_instance + ".extraction"),
            "chat": provider_de(bloc["chat"], nom_instance + ".chat")
                    if bloc.get("chat") else None,
            "embedding": provider_de(bloc["embedding"], nom_instance + ".embedding"),
        }
    if not instances:
        raise SystemExit("ERREUR : aucune instance LightRAG sous instances_lightrag "
                         "dans %s." % args.yaml)

    profils = cfg.get("profils_hermes") or []
    for profil in profils:
        profil["_provider"] = provider_de(profil["llm"], "profil %s" % profil["nom"])

    # --- clés --------------------------------------------------------------- #
    cles = {}
    fournisseurs = {n for n, _ in blocs.values()} | {p["_provider"][0] for p in profils}
    for instance in instances.values():
        fournisseurs |= {instance["extraction"][0], instance["embedding"][0]}
        if instance["chat"]:
            fournisseurs.add(instance["chat"][0])
    for nom_provider in sorted(fournisseurs):
        provider_cfg = providers[nom_provider]
        repli = provider_cfg.get("key_env_repli") or []
        if isinstance(repli, str):
            repli = [repli]
        candidats = [provider_cfg["key_env"]] + list(repli)
        cles[nom_provider] = next(
            (valeur for valeur in (resoudre_cle(c) for c in candidats) if valeur), None)
        if not cles[nom_provider]:
            raise SystemExit("ERREUR : cle absente (%s, environnement ou %s)."
                             % (" ou ".join(candidats), DEFAUT_ENV_HERMES))

    # --- vérifications ------------------------------------------------------ #
    echecs = []
    if not args.sans_verif:
        p(SEPAR)
        p("Verifications fournisseurs (catalogue reel, puis appel reel)")
        if "hindsight" in blocs:
            nom_provider, provider = blocs["hindsight"]
            modele = cfg["apps"]["hindsight"]["llm"]["model"]
            ok, message = verifier_chat(provider["base_url"], cles[nom_provider], modele)
            p("  %-32s %-14s %s : %s" % ("hindsight", nom_provider, modele,
                                         message if ok else "ECHEC " + message))
            if not ok:
                echecs.append(("hindsight", message))
        for nom_instance, instance in sorted(instances.items()):
            roles = [(nom_instance + ".extraction", instance["extraction"],
                      (instance["bloc"].get("extraction")
                       or instance["bloc"]["llm"])["model"])]
            if instance["chat"]:
                roles.append((nom_instance + ".chat", instance["chat"],
                              instance["bloc"]["chat"]["model"]))
            for etiquette, (nom_provider, provider), modele in roles:
                ok, message = verifier_chat(provider["base_url"], cles[nom_provider], modele)
                p("  %-32s %-14s %s : %s" % (etiquette, nom_provider, modele,
                                             message if ok else "ECHEC " + message))
                if not ok:
                    echecs.append((etiquette, message))
            emb = instance["bloc"]["embedding"]
            nom_provider, provider = instance["embedding"]
            ok, message = verifier_embedding(provider["base_url"], cles[nom_provider],
                                             emb["model"], emb["dim"])
            p("  %-32s %-14s %s : %s" % (nom_instance + ".embedding", nom_provider,
                                         emb["model"],
                                         message if ok else "ECHEC " + message))
            if not ok:
                echecs.append((nom_instance + ".embedding", message))
        for profil in profils:
            nom_provider, provider = profil["_provider"]
            ok, message = verifier_chat(provider["base_url"], cles[nom_provider],
                                        profil["llm"]["model"])
            p("  %-32s %-14s %s : %s" % ("profil " + profil["nom"], nom_provider,
                                         profil["llm"]["model"],
                                         message if ok else "ECHEC " + message))
            if not ok:
                echecs.append(("profil " + profil["nom"], message))
        if echecs and args.apply:
            p()
            raise SystemExit("ERREUR : %d verification(s) en echec, --apply refuse "
                             "(corriger le YAML ou relancer avec --sans-verif en connaissance de cause)."
                             % len(echecs))

    # --- cibles ------------------------------------------------------------- #
    cibles = []  # (libelle, chemin, mises_a_jour, fichier_versionne, service)

    nom_h, prov_h = blocs["hindsight"]
    llm_h = cfg["apps"]["hindsight"]["llm"]
    majs_hindsight = {
        "HINDSIGHT_API_LLM_BASE_URL": prov_h["base_url"],
        "HINDSIGHT_API_LLM_MODEL": llm_h["model"],
        "HINDSIGHT_API_LLM_API_KEY": cles[nom_h],
    }
    if llm_h.get("effort_raisonnement"):
        majs_hindsight["HINDSIGHT_API_LLM_REASONING_EFFORT"] = llm_h["effort_raisonnement"]
    cibles.append(("Hindsight (stack)", args.env_stack, majs_hindsight, False, "hindsight"))

    for nom_instance, instance in sorted(instances.items()):
        nom_l, prov_l = instance["extraction"]
        llm_l = instance["bloc"].get("extraction") or instance["bloc"]["llm"]
        majs_instance = {
            "LLM_BINDING": "openai",
            "LLM_BINDING_HOST": prov_l["base_url"],
            "LLM_MODEL": llm_l["model"],
            "LLM_BINDING_API_KEY": cles[nom_l],
            "EMBEDDING_BINDING_HOST": providers[instance["embedding"][0]]["base_url"],
            "EMBEDDING_BINDING_API_KEY": cles[instance["embedding"][0]],
        }
        if llm_l.get("effort_raisonnement"):
            # Option de binding lue au boot par LightRAG (nomenclature OPENAI_LLM_<CHAMP>).
            majs_instance["OPENAI_LLM_REASONING_EFFORT"] = llm_l["effort_raisonnement"]
        chat = instance["bloc"].get("chat")
        if chat:
            nom_c, prov_c = instance["chat"]
            majs_instance["QUERY_LLM_MODEL"] = chat["model"]
            if chat.get("effort_raisonnement"):
                # Le prefixe de role surcharge l'option pour la seule requete.
                majs_instance["QUERY_OPENAI_LLM_REASONING_EFFORT"] = chat["effort_raisonnement"]
            if nom_c != nom_l:
                majs_instance["QUERY_LLM_BINDING"] = "openai"
                majs_instance["QUERY_LLM_BINDING_HOST"] = prov_c["base_url"]
                majs_instance["QUERY_LLM_BINDING_API_KEY"] = cles[nom_c]
        cibles.append(("LightRAG %s (prive)" % nom_instance, instance["prive"],
                       majs_instance, False, instance["service"]))

        emb = instance["bloc"]["embedding"]
        cibles.append(("LightRAG %s (versionne, identite du corpus)" % nom_instance,
                       instance["versionne"],
                       {"EMBEDDING_MODEL": emb["model"], "EMBEDDING_DIM": str(emb["dim"]),
                        "EMBEDDING_USE_BASE64": "false"}, True,  # Mistral comme OpenRouter renvoient des floats
                       instance["service"]))

    # --- dry-run / application ---------------------------------------------- #
    p(SEPAR)
    p("Mode : %s (YAML : %s)" % ("application" if args.apply else "dry-run", args.yaml))
    changes = {}
    for libelle, chemin, majs, versionne, _service in cibles:
        ecarts = diff_env(chemin, majs)
        afficher_ecarts(chemin, ecarts)
        if versionne and ecarts:
            p("  ATTENTION : fichier VERSIONNE, le commit apres application ;")
            p("  changer l'embedding invalide les vecteurs (rebuild lightrag-rebuild-vdb).")
        changes[libelle] = bool(ecarts)
        if args.apply and ecarts:
            appliquer_env(chemin, majs)

    p(SEPAR)
    p("Profils Hermes (doctrine du bloc modele, la cle atterrit dans le .env du profil)")
    for profil in profils:
        nom_provider, provider = profil["_provider"]
        commandes = commandes_profil(profil["nom"], profil["llm"], provider)
        deja = (lire_valeur_env(chemin_env_profil(profil["nom"]), provider["key_env"]) == cles[nom_provider])
        p()
        p("Profil %s : %s (modele %s)" % (profil["nom"], nom_provider, profil["llm"]["model"]))
        for commande in commandes:
            p("  $ " + commande)
        p("  .env du profil : %s -> %s" % (provider["key_env"],
                                           "deja present, rien a faire" if deja
                                           else "cle a ecrire" if not args.apply
                                           else "cle ecrite"))
        if args.apply:
            for commande in commandes:
                resultat = subprocess.run(commande, shell=True, capture_output=True, text=True)
                if resultat.returncode != 0:
                    p("  ERREUR : %s" % (resultat.stderr.strip() or resultat.stdout.strip()))
                    echecs.append(("profil " + profil["nom"], commande))
            env_profil = chemin_env_profil(profil["nom"])
            if os.path.isfile(env_profil):
                appliquer_env(env_profil, {provider["key_env"]: cles[nom_provider]})

    # --- gestes de suite ----------------------------------------------------- #
    if args.apply:
        p(SEPAR)
        p("Gestes de suite (a jouer maintenant) :")
        services, rebuilds = [], []
        for libelle, chemin, majs, versionne, service in cibles:
            if not changes.get(libelle):
                continue
            if service and service not in services:
                services.append(service)
            if versionne and chemin not in rebuilds:
                rebuilds.append(chemin)
        for service in services:
            p("  docker compose -f %s up -d %s --force-recreate" % (compose, service))
        for chemin in rebuilds:
            p("  - stopper l'instance, puis lightrag-rebuild-vdb en conteneur jetable")
            p("    (dossier %s, recette : README du dossier RAG/)"
              % os.path.dirname(os.path.dirname(chemin)))
            p("  - committer %s dans le depot qui le porte" % chemin)
        p("  - les profils Hermes rechargent leur modele a la session suivante")

    if echecs:
        p()
        raise SystemExit("BILAN : %d echec(s) de verification reste(nt) a corriger." % len(echecs))
    p()
    p("BILAN : %s" % ("ecrits appliques, suivre les gestes de suite ci-dessus." if args.apply
                      else "dry-run, rien n'a ete ecrit (--apply pour appliquer)."))


if __name__ == "__main__":
    main()
