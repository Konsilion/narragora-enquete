#!/usr/bin/env python3
"""Génère une page HTML à trois colonnes à partir d'un ou plusieurs fichiers Turtle :
[ontologie de gauche]  <->  CIDOC CRM (base, au centre)  <->  [ontologie de droite]
Deux menus déroulants permettent de changer les ontologies de gauche et de droite.
Un sélecteur simple « trois ontologies » (sous le titre, enclenché par défaut) dessine
trois colonnes ; déclenché, le graphe passe à deux colonnes (l'ontologie de gauche et
le CIDOC CRM) qui s'étalent sur toute la largeur du cadre, la colonne de droite et
son menu disparaissent.

Une "ontologie" = un espace de noms (crmsci, crminf, crmgeo, crmdig, votre vocabulaire Git...).
Arêtes extraites entre classes d'espaces de noms différents :
  - A rdfs:subClassOf B                                  (trait plein si A est hors base,
                                                          tireté si A est dans la base : sens "base -> extension")
  - A rdfs:subClassOf [owl:Restriction owl:onProperty P
                       owl:someValuesFrom B]             (pointillés, libellé = P)
Le statut d'alignement (bridge:alignmentStatus, porté par un owl:Axiom) est affiché s'il existe.
Les équivalences (owl:equivalentClass / equivalentProperty) entre namespaces sont extraites (double trait).
Les liens directs entre les deux extensions latérales sont dessinés en brun pointillé.
La signature des propriétés (rdfs:domain → rdfs:range) qui traverse deux espaces de
noms est extraite : la flèche va de la classe du domaine à la classe du range,
l'intitulé au clic est « domaine→range de X ». Catégorie « signature de propriété »
dans la légende, masquée par défaut, dessinée en pointillé long « 6 3 » (bleu quand
l'extrémité fuit le CRM, pour la distinguer du pointillé court des restrictions).
Une signature psig latérale reste inondée par « lien direct » (même règle que toute
autre catégorie masquée).
Cliquer sur une entrée de la légende (dans la page générée) masque ou réaffiche
le type de liens correspondant ; l'état survit aux changements d'ontologies.
Au départ, toutes les catégories sont affichées sauf « lien direct entre
ontologies latérales », isolé sur sa propre ligne de légende et masqué (choix
utilisateur 25/11/26).
Cliquer une classe isole ses liens ; cliquer un trait affiche l'axiome de ce lien
directement sur le trait (aucun panneau de texte sous le graphe).
Les menus déroulants gardent une largeur fixe (240 px maximum, « ... » si le nom
est trop long, nom complet en info-bulle), restent affichés et cliquables même
quand rien n'est dessiné (option « (aucune) » ou filtres tout masqués), et
s'écartent automatiquement s'ils risquent de se chevaucher. Chaque colonne garde
toujours son emplacement réservé : l'ordre menu gauche / CIDOC CRM (base) /
menu droit est immuable, quelles que soient les sélections. Quand la sélection
ne montre aucune arête (option « (aucune) » des deux côtés, ou tous les filtres
de la légende masqués), la colonne centrale est quand même dessinée avec les
classes CIDOC CRM du pont : la base reste toujours visible au milieu.

Usage :
    pip install rdflib
    python ttl_to_graph_multi.py pont.ttl -o graphe.html

Si un fichier catalog*.xml (catalog Protégé) se trouve à côté des fichiers d'entrée,
les owl:imports sont suivis récursivement et résolus par le catalog : le seul fichier
du pont charge alors toute sa clôture d'imports (les fichiers absents du catalog
ou désignant un fichier inexistant sont ignorés avec un avertissement).
Options : --catalog chemin/vers/catalog.xml (répétable, désactive la détection
automatique), --no-imports pour désactiver la résolution des imports.
"""
import argparse
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import unquote

from rdflib import BNode, Graph, Literal, OWL, RDF, RDFS, URIRef

CRM_NS = "http://www.cidoc-crm.org/cidoc-crm/"
BRIDGE_STATUS = URIRef("http://example.org/ontology/sna-onto-bridge#alignmentStatus")


def ns_of(uri):
    s = str(uri)
    return s[: max(s.rfind("#"), s.rfind("/")) + 1]


def onto_name(ns):
    return ns.rstrip("/#").rsplit("/", 1)[-1] or ns


def local_name(uri):
    return str(uri).rsplit("#", 1)[-1].rsplit("/", 1)[-1]


def label_of(graph, uri, lang):
    labels = [l for l in graph.objects(uri, RDFS.label) if isinstance(l, Literal)]
    for wanted in (lang, "en"):
        for lab in labels:
            if lab.language == wanted:
                return str(lab)
    return str(labels[0]) if labels else local_name(uri).replace("_", " ")


def ontology_labels(graph, lang):
    """Nom lisible par espace de noms, depuis le rdfs:label de l'owl:Ontology quand il existe.
    (Sans label, rien n'est enregistré : l'app retombe sur le nom du namespace.)"""
    out = {}
    for ont in graph.subjects(RDF.type, OWL.Ontology):
        if not isinstance(ont, URIRef):
            continue
        labels = [l for l in graph.objects(ont, RDFS.label) if isinstance(l, Literal)]
        if not labels:
            continue
        name = None
        for wanted in (lang, "en"):
            for lab in labels:
                if lab.language == wanted:
                    name = str(lab)
                    break
            if name:
                break
        name = name or str(labels[0])
        for ns in (ns_of(ont), str(ont) + "#", str(ont) + "/"):
            out.setdefault(ns, name)
    return out


def find_catalogs(paths):
    """catalog*.xml présents à côté des fichiers d'entrée (catalog Protégé)."""
    out = []
    for p in paths:
        for c in sorted(Path(p).resolve().parent.glob("catalog*.xml")):
            if c not in out:
                out.append(c)
    return out


def parse_catalog(path):
    """Lit un catalog Protégé -> { IRI importée : Path du fichier local }"""
    out = {}
    base = Path(path).resolve().parent
    for el in ET.parse(path).getroot().iter():
        if el.tag.rsplit("}", 1)[-1] != "uri":
            continue
        name, uri = el.get("name"), el.get("uri")
        if not name or not uri:
            continue
        name = name.removeprefix("shadowed:")
        out.setdefault(name, (base / unquote(uri)).resolve())
    return out


def resolve_import(iri, catalog_map):
    if iri in catalog_map:
        return catalog_map[iri]
    best = None
    for name, f in catalog_map.items():
        if iri.startswith(name) and (best is None or len(name) > len(best[0])):
            best = (name, f)
    return best[1] if best else None


def load_graph(inputs, catalog_map, follow_imports, warn):
    """Charge les fichiers d'entrée puis suit récursivement leurs owl:imports via le catalog."""
    graph = Graph()
    queue = [Path(p).resolve() for p in inputs]
    roots, loaded, handled_iris = set(queue), set(), set()
    while queue:
        f = queue.pop(0)
        if f in loaded:
            continue
        try:
            graph.parse(str(f))
        except Exception as e:
            if f in roots:
                raise
            warn(f"écarté {f.name} : {e}")
            continue
        loaded.add(f)
        if not follow_imports:
            continue
        for iri in sorted(str(o) for o in graph.objects(None, OWL.imports)):
            if iri in handled_iris:
                continue
            handled_iris.add(iri)
            src = resolve_import(iri, catalog_map)
            if src is None:
                warn(f"import non résolu par le catalog, ignoré : {iri}")
            elif not src.exists():
                warn(f"import {iri} : fichier introuvable ({src.name}), ignoré")
            elif src not in loaded:
                print(f"  import : {relative_to_inputs(src, inputs)}")
                queue.append(src)
    return graph, loaded


def relative_to_inputs(path, inputs):
    dirs = [Path(p).resolve().parent for p in inputs]
    for d in dirs:
        try:
            return str(path.relative_to(d))
        except ValueError:
            continue
    return str(path)


def alignment_statuses(graph):
    out = {}
    for ax in graph.subjects(RDF.type, OWL.Axiom):
        src = graph.value(ax, OWL.annotatedSource)
        tgt = graph.value(ax, OWL.annotatedTarget)
        status = graph.value(ax, BRIDGE_STATUS)
        if src is not None and tgt is not None and status is not None:
            out[(str(src), str(tgt))] = str(status)
    return out


INFRA_NS = {
    "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
    "http://www.w3.org/2000/01/rdf-schema#",
    "http://www.w3.org/2002/07/owl#",
    "http://www.w3.org/2001/XMLSchema#",
    "http://www.w3.org/2004/02/skos/core#",
}


def extract(graph, crm_ns, lang, display=None):
    display = display or {}
    statuses = alignment_statuses(graph)
    raw = set()
    for sub, obj in graph.subject_objects(RDFS.subClassOf):
        if not isinstance(sub, URIRef):
            continue
        if isinstance(obj, URIRef) and ns_of(sub) != ns_of(obj):
            raw.add((sub, obj, "rdfs:subClassOf", "sub"))
        elif isinstance(obj, BNode):
            prop = graph.value(obj, OWL.onProperty)
            target = graph.value(obj, OWL.someValuesFrom) or graph.value(obj, OWL.allValuesFrom)
            if isinstance(prop, URIRef) and isinstance(target, URIRef) and ns_of(sub) != ns_of(target):
                raw.add((sub, target, local_name(prop).replace("_", " "), "prop"))
    for pred in (OWL.equivalentClass, OWL.equivalentProperty):
        for sub, obj in graph.subject_objects(pred):
            if isinstance(sub, URIRef) and isinstance(obj, URIRef) and ns_of(sub) != ns_of(obj):
                raw.add((sub, obj, "owl:" + local_name(pred), "equiv"))
    # Signatures reelles des proprietes (rdfs:domain -> rdfs:range) : le fil
    # conducteur du graphe est l'axiome, une propriete n'y figure que portee
    # par un axiome. Une signature est un axiome de la propriete, l'equivalent
    # d'une restriction existentielle mais global (contraignant toutes les
    # utilisations). Ne dessinons que les signatures qui traversent deux
    # espaces de noms : c'est la definition meme d'un lien du pont.
    for p in set(graph.subjects(RDFS.domain)) | set(graph.subjects(RDFS.range)):
        if not isinstance(p, URIRef) or ns_of(p) in INFRA_NS:
            continue
        doms = [d for d in graph.objects(p, RDFS.domain)
                if isinstance(d, URIRef) and ns_of(d) not in INFRA_NS]
        rans = [r for r in graph.objects(p, RDFS.range)
                if isinstance(r, URIRef) and ns_of(r) not in INFRA_NS]
        for d in doms:
            for r in rans:
                if ns_of(d) != ns_of(r):
                    raw.add((d, r, "domaine→range de " + local_name(p).replace("_", " "), "psig"))
    # Hierarchie des proprietes (rdfs:subPropertyOf) : extraite pour la
    # completement (les alignements officiels des extensions, O8 ⊑ P140...),
    # mais NON DESSINEE dans le graphe de classes, car les noeuds seraient des
    # proprietes, pas des classes. Aiguillee dans D.edges sous le kind "psub",
    # le rendu l'ignore silencieusement tant qu'aucune entree de legende ne
    # la branche (aucune boite : les noeuds viennent des aretes affichees).
    for sub, sup in graph.subject_objects(RDFS.subPropertyOf):
        if (isinstance(sub, URIRef) and isinstance(sup, URIRef)
                and ns_of(sub) not in INFRA_NS and ns_of(sup) not in INFRA_NS
                and ns_of(sub) != ns_of(sup)):
            raw.add((sub, sup, "rdfs:subPropertyOf", "psub"))
    ns_ok = lambda u: ns_of(u) not in INFRA_NS
    raw = {(s, o, lab, k) for s, o, lab, k in raw if ns_ok(s) and ns_ok(o)}

    ids, nodes = {}, []

    def node_id(uri):
        if uri not in ids:
            ids[uri] = f"n{len(ids)}"
            nodes.append({"id": ids[uri], "label": label_of(graph, uri, lang), "o": ns_of(uri)})
        return ids[uri]

    edges = []
    for s, t, label, kind in sorted(raw, key=lambda e: (str(e[0]), str(e[1]), e[2])):
        edges.append({"s": node_id(s), "t": node_id(t), "kind": kind, "label": label,
                      "status": statuses.get((str(s), str(t)), "")})

    by_id = {n["id"]: n for n in nodes}
    direct, seen = {}, {}
    # Les entrees des menus ne recensent que les aretes DESSINABLES : psub
    # (hierarchie des proprietes) cree des noeuds-propriétés jamais affiches,
    # les compter ici ferait apparaitre dans les menus des ontologies sans
    # rien a dessiner (entrees parasites, repli CRM vide).
    drawable = [e for e in edges if e["kind"] != "psub"]
    for e in drawable:
        a, b = by_id[e["s"]]["o"], by_id[e["t"]]["o"]
        if a == crm_ns and b != crm_ns:
            direct.setdefault(b, set()).update([e["s"], e["t"]])
        elif b == crm_ns and a != crm_ns:
            direct.setdefault(a, set()).update([e["s"], e["t"]])
        seen.setdefault(a, set()).add(e["s"])
        seen.setdefault(b, set()).add(e["t"])
    ontologies = []
    for ns, ids_ in seen.items():
        if ns == crm_ns:
            continue
        ontologies.append({"id": ns, "name": display.get(ns, onto_name(ns)),
                           "count": sum(1 for i in ids_ if by_id[i]["o"] == ns),
                           "indirect": ns not in direct})
    ontologies.sort(key=lambda o: (o["indirect"], -o["count"]))
    return {"center": {"id": crm_ns, "name": "CIDOC CRM (base)"},
            "ontologies": ontologies, "nodes": nodes, "edges": edges}


TEMPLATE = """<!doctype html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<style>
  :root { --bg:#ffffff; --fg:#1f1f1e; --muted:#73726c; --line:#9c9a92; color-scheme: light; }
  @media (prefers-color-scheme: dark) {
    :root { --bg:#1f1f1e; --fg:#e8e6df; --muted:#a3a198; --line:#73726c; color-scheme: dark; }
  }
  /* Fond du corps transparent : l'application est intégrée en iframe dans la
     page Narragora, la carte hôte fournit le fond et la palette clair/sombre
     arrive par color-scheme. --bg reste la surface pleine des menus et de la
     pastille de clic (lisibilité au-dessus des traits et du fond de page). */
  body { font:14px system-ui,sans-serif; background:transparent; color:var(--fg); margin:0; padding:16px; }
  h1 { font-size:16px; font-weight:500; margin:0 0 10px; text-align:center; }
  .controls { position:relative; width:100%; min-height:36px; margin-bottom:28px; }
  .controls > label, .controls > span { position:absolute; top:0; white-space:nowrap; }
  .switch { display:flex; justify-content:center; align-items:center; gap:7px;
            font-size:12px; color:var(--muted); user-select:none; cursor:pointer; margin:0 0 10px; }
  .switch:hover { color:var(--fg); }
  .switch input { accent-color:#378ADD; width:13px; height:13px; margin:0; cursor:pointer; }
  select { background:var(--bg); color:var(--fg); border:1px solid var(--line); border-radius:6px; padding:5px 8px; font-size:13px; max-width:min(240px, 40vw);
           white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
  .legend { display:flex; flex-direction:column; gap:6px; align-items:center; font-size:12px; color:var(--muted); padding:2px 0 26px; }
  .legend > .grp { display:flex; gap:14px; flex-wrap:wrap; justify-content:center; }
  .legend .sep { color:var(--line); align-self:center; }
  .legend .lgi { cursor:pointer; user-select:none; }
  .legend .lgi:hover { color:var(--fg); }
  .legend .lgi.off { opacity:.45; }
  .legend .lgi.off .txt { text-decoration:line-through; }
  .legend .lgi .box { display:inline-flex; align-items:center; justify-content:center; width:12px; height:12px; margin:0 2px; border:1.4px solid var(--muted); border-radius:3px; vertical-align:-2px; }
  .legend .lgi .box::after { content:'✓'; font-size:11px; font-weight:700; line-height:1; color:#378ADD; }
  .legend .lgi.off .box::after { content:none; }
  #wrap { overflow-x:auto; }
  #g { display:block; width:100%; height:auto; margin:0 auto; }
</style>
</head>
<body>
<h1>__TITLE__</h1>
<label class="switch" title="Enclenché : trois ontologies (ontologie de gauche, CIDOC CRM au centre, ontologie de droite). Déclenché : deux ontologies (ontologie de gauche et CIDOC CRM), les deux colonnes s'étalent sur toute la largeur, la colonne de droite et son menu disparaissent"><input type="checkbox" id="tri" checked><span>trois ontologies</span></label>
<div class="legend">
  <span class="grp">
    <span class="lgi" data-kind="sub" title="Cliquer pour afficher ou masquer ce type de liens"><span class="box"></span><svg width="26" height="10"><line x1="0" y1="5" x2="26" y2="5" stroke="var(--muted)" stroke-width="1.6"/></svg> <span class="txt">sous-classe de (rdfs:subClassOf)</span></span>
    <span class="lgi" data-kind="equiv" title="Cliquer pour afficher ou masquer ce type de liens"><span class="box"></span><svg width="26" height="10"><line x1="0" y1="3" x2="26" y2="3" stroke="var(--muted)" stroke-width="1.3"/><line x1="0" y1="6.5" x2="26" y2="6.5" stroke="var(--muted)" stroke-width="1.3"/></svg> <span class="txt">équivalence (owl:equivalentClass)</span></span>
  </span>
  <span class="grp">
    <span class="lgi" data-kind="prop" title="Cliquer pour afficher ou masquer ce type de liens"><span class="box"></span><svg width="26" height="10"><line x1="0" y1="5" x2="26" y2="5" stroke="var(--muted)" stroke-width="1.4" stroke-dasharray="2 3"/></svg> <span class="txt">restriction existentielle (∃ P. B)</span></span>
    <span class="lgi" data-kind="psig" title="Axiome rdfs:domain / rdfs:range d'une propriété traverseant deux ontologies : la flèche va de la classe du domaine à la classe du range (ex. S4 --O16--> E1). Cliquer pour afficher ou masquer."><span class="box"></span><svg width="26" height="10"><line x1="0" y1="5" x2="26" y2="5" stroke="var(--muted)" stroke-width="1.4" stroke-dasharray="6 3"/></svg> <span class="txt">signature de propriété (rdfs:domain → rdfs:range)</span></span>
  </span>
  <span class="grp">
    <span class="lgi" data-kind="cross" title="Axiome rdfs:subClassOf ou owl:equivalentClass reliant deux ontologies latérales, sans classe du CIDOC CRM (dessiné en brun). Cliquer pour afficher ou masquer."><span class="box"></span><svg width="26" height="10"><line x1="0" y1="5" x2="26" y2="5" stroke="#B08968" stroke-width="1.4" stroke-dasharray="3 4"/></svg> <span class="txt">lien direct entre ontologies latérales (hors CIDOC CRM)</span></span>
  </span>
</div>
<div class="controls">
  <label><select id="selL"></select></label>
  <span id="center"></span>
  <label><select id="selR"></select></label>
</div>
<div id="wrap"><svg id="g" role="img" aria-label="Graphe entre ontologies et CIDOC CRM"></svg></div>
<script src="https://cdnjs.cloudflare.com/ajax/libs/d3/7.8.5/d3.min.js"></script>
<script>
const D = __DATA__;
const C = D.center.id, NS = 'http://www.w3.org/2000/svg';
const COLORS = ['#D85A30', '#7F77DD', '#1D9E75'];
const nodeById = Object.fromEntries(D.nodes.map(n => [n.id, n]));
// Noeuds-propriétés (extremites d'axiomes rdfs:subPropertyOf, jamais dessines) :
// ce ne sont pas des classes, ils ne doivent jamais apparaitre comme boites,
// ni dans le repli CRM ni dans le bouton « (tout afficher) ».
const PNODES = new Set(D.edges.filter(e => e.kind === 'psub').flatMap(e => [e.s, e.t]));
// Ontologies deployees par le bouton « (tout afficher) » (Persiste entre rendus).
const expandedNS = new Set();
// Sélecteur « trois ontologies » (arbitrage 25/11/26) : sous le titre, enclenché
// par défaut, trois colonnes (l'affichage de départ reste celui d'aujourd'hui).
// Déclenché, deux ontologies seulement : l'ontologie de gauche et le CIDOC CRM
// s'étalent sur toute la largeur du cadre, la colonne de droite et son menu
// disparaissent. La colonne centrale reste toujours dessinée (principe du graphe).
const tri = document.getElementById('tri');
const selL = document.getElementById('selL'), selR = document.getElementById('selR');
const svg = document.getElementById('g');
const wrap = document.getElementById('wrap');
wrap.addEventListener('scroll', () => wrap._place && wrap._place());
window.addEventListener('resize', () => wrap._place && wrap._place());
document.getElementById('center').textContent = '⟷ ' + D.center.name + ' ⟷';
const ctx = document.createElement('canvas').getContext ? document.createElement('canvas').getContext('2d') : null;
if (ctx) ctx.font = '12px system-ui, sans-serif';
const textWidth = s => ctx ? ctx.measureText(s).width : s.length * 6.6;
const mk = (tag, attrs, parent) => {
  const e = document.createElementNS(NS, tag);
  for (const k in attrs) e.setAttribute(k, attrs[k]);
  if (parent) parent.appendChild(e);
  return e;
};

function fill(sel, def) {
  const none = document.createElement('option'); none.value = ''; none.textContent = '(aucune)'; sel.appendChild(none);
  D.ontologies.forEach(o => {
    const op = document.createElement('option'); op.value = o.id;
    op.textContent = o.name + ' (' + o.count + (o.indirect ? ' classes, ancrage indirect' : ' classes') + ')'; sel.appendChild(op);
  });
  sel.value = def;
}
// Couple par defaut (arbitrage 25/11/26) : DL Narrative a gauche, Vocabulaire
// Git a droite, le CRM au centre. Repli sur les deux premieres ontologies si
// l'une manque dans les donnees.
const preferred = [
  D.ontologies.find(o => /DL Narratives/i.test(o.name)),
  D.ontologies.find(o => /Vocabulaire Git/i.test(o.name))
];
fill(selL, (preferred[0] || D.ontologies[0] || {}).id || '');
fill(selR, (preferred[1] || D.ontologies[1] || {}).id || '');
function syncTitle() {   // le nom se tronque dans le menu ferme, le nom complet reste en info-bulle
  [selL, selR].forEach(s => {
    const o = s.selectedIndex >= 0 ? s.options[s.selectedIndex] : null;
    s.title = (s.value && o) ? o.textContent : '';
  });
}
syncTitle();
selL.onchange = () => { if (selL.value && selL.value === selR.value) selR.value = ''; syncTitle(); render(); };
selR.onchange = () => { if (selR.value && selR.value === selL.value) selL.value = ''; syncTitle(); render(); };
// Bascule « trois ontologies » : déclenché, la colonne de droite disparaît
// (son choix est conservé dans le menu, rétabli tel quel au ré-enclenchement).
// Le déploiement « (tout afficher) » de l'ontologie de droite se rétracte pour
// ne pas déborder du nouvel affichage.
tri.onchange = () => {
  if (!tri.checked) { expandedNS.delete(selR.value); }
  render();
};

// Legend : clic = show/hide the corresponding link category (state persists across render()).
// Defaults : quatre categories affichees au depart, le lien direct entre ontologies
// laterales reste masque (choix utilisateur 25/11/26, entree isolee sur sa propre ligne).
const onKind = {sub: true, equiv: true, prop: true, psig: true, cross: false};
document.querySelectorAll('.legend .lgi').forEach(el => {
  el.classList.toggle('off', !onKind[el.dataset.kind]);   // etat initial coherent avec onKind
  el.addEventListener('click', ev => { ev.stopPropagation();
    const k = el.dataset.kind;
    onKind[k] = !onKind[k];
    el.classList.toggle('off', !onKind[k]);
    render();
  });
});

function render() {
  const L = selL.value, R = tri.checked ? selR.value : '';
  const colOf = o => o === C ? 1 : (o === L ? 0 : (o === R ? 2 : -1));
  const vis = D.edges.filter(e => {
    const a = colOf(nodeById[e.s].o), b = colOf(nodeById[e.t].o);
    return onKind[e.kind] && a >= 0 && b >= 0 && (a === 1) !== (b === 1);
  });
  const cross = D.edges.filter(e => {
    const a = colOf(nodeById[e.s].o), b = colOf(nodeById[e.t].o);
    // bord a bord : soit l'entree « lien direct » (toute categorie dessinable),
    // soit l'entree « signature » pour une psig laterale, sinon elle serait invisible.
    // psub (sous-proprietes) reste exclus : ses noeuds sont des proprietes, jamais dessinees.
    return e.kind !== 'psub' && (onKind.cross || (e.kind === 'psig' && onKind.psig)) && a >= 0 && b >= 0 && a !== 1 && b !== 1 && a !== b;
  });
  const ids = new Set(); vis.forEach(e => { ids.add(e.s); ids.add(e.t); });
  cross.forEach(e => { ids.add(e.s); ids.add(e.t); });
  // Bouton « (tout afficher) » (arbitrage 25/11/26) : sous la derniere boite de
  // chaque colonne laterale dont l'ontologie selectionnee a des classes cachees
  // (sans arete visible, elles ne seraient jamais dessinees). Le bouton deploie
  // TOUTES les classes cachees de cette ontologie ; cliquer n'importe laquelle
  // des boites deploiees reetablit l'affichage filtre (retraction du deploiement).
  const selNS = {0: L, 2: R};
  [0, 2].forEach(c => {
    const ns = selNS[c];
    if (!ns || !expandedNS.has(ns)) return;
    D.nodes.forEach(n => {
      if (n.o === ns && !PNODES.has(n.id)) ids.add(n.id);
    });
  });
  // Arbitrage 25/11/26 : les classes CIDOC CRM (base) restent TOUJOURS au milieu,
  // quelle que soit la selection ou les filtres de la legende (option « (aucune) »
  // d'un cote ou des deux, filtres tous masques, vue « lien direct » seule...) :
  // si aucune classe CRM ne ressort des aretes visibles, la colonne centrale est
  // quand meme dessinee avec toutes les classes CRM presentes dans les donnees.
  if (![...ids].some(id => nodeById[id].o === C))
    D.nodes.forEach(n => { if (n.o === C && !PNODES.has(n.id)) ids.add(n.id); });
  // Ensemble des extremites d'aretes affichees : sert a marquer les boites
  // deployees par « (tout afficher) » (elles n'ont aucun trait a elles)
  const edgeIds = new Set(); vis.forEach(e => { edgeIds.add(e.s); edgeIds.add(e.t); });
  cross.forEach(e => { edgeIds.add(e.s); edgeIds.add(e.t); });
  const nodes = [...ids].map(id => {
    const base = nodeById[id];
    // marque les boites issues du deploiement « (tout afficher) » : leur clic retracte
    return {...base, col: colOf(base.o),
            exp: (base.o === L || base.o === R) && !edgeIds.has(id) && expandedNS.has(base.o)};
  });
  const present = [0, 1, 2].filter(c => nodes.some(n => n.col === c));
  const width = {}, count = {};
  present.forEach(c => {
    const ns = nodes.filter(n => n.col === c);
    width[c] = Math.max(...ns.map(n => textWidth(n.label))) + 24; count[c] = ns.length;
  });
  // Slots réservés (arbitrage 25/11/26) : en trois colonnes, chaque colonne garde
  // toujours un emplacement, meme absente a l'ecran (une colonne absente recoit
  // la largeur de son menu, le canevas garde les trois zones). En deux colonnes
  // (sélecteur déclenché), le troisième slot disparait : l'excédent de largeur
  // visible passe dans les écarts, les colonnes présentes s'écartent sur toute
  // la largeur du cadre (boîtes à leur largeur naturelle, traits plus longs).
  // Jamais de rétrécissement : si les largeurs naturelles dépassent déjà le
  // cadre, le défilement horizontal reprend.
  const NOM = {0: selL.parentElement.offsetWidth, 1: document.getElementById('center').offsetWidth,
              2: selR.parentElement.offsetWidth};
  const cols = tri.checked ? [0, 1, 2] : [0, 1];
  const wd = {};
  cols.forEach(c => { wd[c] = present.includes(c) ? width[c] : Math.max(60, NOM[c] || 0); });
  let gap = 120;
  if (!tri.checked) {
    const avail = wrap.clientWidth;
    const natW = 16 + cols.reduce((s, c) => s + wd[c], 0) + gap * (cols.length - 1);
    gap += Math.max(0, avail - natW);
  }
  let x = 8; const xl = {}, xr = {};
  cols.forEach(c => { xl[c] = x; xr[c] = x + wd[c]; x += wd[c] + gap; });
  const W = Math.max(nodes.length ? 160 : 360, x - gap + 8);   // plancher : canvas d'accueil quand rien n'est affiche
  const ROW = 32;   // ecart vertical entre centres : boite 24px + 8px d'air, compact et aéré
  // Bouton « (tout afficher) » : reserve la place sous la colonne la plus haute
  // quand au moins un bouton sera pose (colonnes laterales avec classes cachees)
  const btnSpace = [0, 2].some(c => present.includes(c) && selNS[c] && D.nodes.some(n => n.o === selNS[c] && !PNODES.has(n.id))) ? 44 : 0;
  const H = 20 + Math.max(0, ...present.map(c => count[c] - 1)) * ROW + 20 + btnSpace;
  nodes.forEach((n, i) => { n.w = width[n.col]; n.x = (xl[n.col] + xr[n.col]) / 2; n.y = 20 + (i % 50) * 32; });
  const byId = Object.fromEntries(nodes.map(n => [n.id, n]));
  const links = vis.map(e => ({source: e.s, target: e.t, e}));

  const sim = d3.forceSimulation(nodes)
    .force('link', d3.forceLink(links).id(d => d.id).distance(80).strength(0.15))
    .force('x', d3.forceX(d => (xl[d.col] + xr[d.col]) / 2).strength(1))
    .force('y', d3.forceY(H / 2).strength(0.02))
    .force('col', d3.forceCollide(15)).stop();
  for (let i = 0; i < 400; i++) sim.tick();
  // Compacite maximale : chaque colonne garde l'ordre vertical trouve par la
  // simulation (les classes liees restent voisines), puis les boites sont
  // recollees a pas fixe. Ni etirement, ni chevauchement, ecart uniforme.
  present.forEach(c => {
    const ns = nodes.filter(n => n.col === c).sort((a, b) => a.y - b.y);
    ns.forEach((n, j) => { n.y = 20 + j * ROW; });
  });
  nodes.forEach(n => { n.x = (xl[n.col] + xr[n.col]) / 2; });

  svg.replaceChildren();
  svg.setAttribute('viewBox', `0 0 ${W} ${H}`); svg.setAttribute('width', W); svg.setAttribute('height', H);
  svg.style.maxWidth = W + 'px';   // jamais agrandi au-dela du 1:1, sinon ajuste a la largeur
  // Place chaque menu deroulant au-dessus de sa colonne (centre du menu = centre de colonne).
  // Le quadrillage des cas (arbitrage 25/11/26) : chaque colonne garde TOUJOURS son
  // slot reserve (slots ci-dessus), qu'elle soit affichee ou absente. Un element
  // flanc sans colonne se centre donc exactement sur son slot, a sa place
  // habituelle d'ecran normal. Ordre gauche / centre / droite immuable, c'est
  // le slot qui le garantit. Les menus restent TOUJOURS affiches et cliquables,
  // meme si leur colonne n'existe pas a l'ecran (option « (aucune) » ou filtres
  // tout masques). Le libelle central reste affiche en permanence. Largeur fixe
  // (CSS) ; si deux elements risquent de se chevaucher ils s'ecartent de 12 px
  // minimum en poussant vers la droite, sans jamais sortir de la zone.
  // Sélecteur « trois ontologies » (arbitrage 25/11/26) : sous le titre, coché
  // par défaut, trois colonnes (l'affichage de départ reste celui d'aujourd'hui).
  // Décoché, deux ontologies seulement : l'ontologie de gauche et le CIDOC CRM
  // s'étalent sur toute la largeur du cadre, la colonne de droite et son menu
  // disparaissent (la colonne centrale reste toujours dessinée, principe du
  // graphe). Le choix du menu droit est conservé, rétabli tel quel au
  // ré-enclenchement.
  function place() {
    selR.parentElement.style.display = tri.checked ? '' : 'none';
    // disposition d'une rangée d'elements centres sur leur slot (algorithme
    // historique : tri gauche puis poussee a droite, ecart minimum 12 px)
    const placeRow = (els) => {
      const wr = wrap.getBoundingClientRect(), sr = svg.getBoundingClientRect();
      const scale = W ? sr.width / W : 1;   // le viewBox peut etre reduit pour tenir dans la largeur
      const wrW = wr.right - wr.left;
      const want = els.map(([c, el]) => {
        el.style.display = '';
        const w = el.offsetWidth;
        const left = sr.left - wr.left + scale * (xl[c] + xr[c]) / 2 - w / 2;
        return {el, w, left};
      }).sort((a, b) => a.left - b.left);
      let prev = null;
      want.forEach(p => {
        let left = Math.max(p.left, prev ? prev.left + prev.w + 12 : 0);
        left = Math.max(0, Math.min(left, wrW - p.w));
        p.el.style.left = Math.round(left) + 'px';
        prev = {left, w: p.w};
      });
    };
    // rangée unique : menu gauche, libellé central, menu droit si trois ontologies
    placeRow(tri.checked
      ? [[0, selL.parentElement], [1, document.getElementById('center')], [2, selR.parentElement]]
      : [[0, selL.parentElement], [1, document.getElementById('center')]]);
  }
  wrap._place = place; place();
  const defs = mk('defs', {}, svg);
  [['a', 'var(--line)'], ['ah', '#378ADD']].forEach(([id, color]) => {
    const m = mk('marker', {id, viewBox: '0 0 10 10', refX: 9, refY: 5, markerWidth: 7, markerHeight: 7, orient: 'auto'}, defs);
    mk('path', {d: 'M0,0 L10,5 L0,10 z'}, m).style.fill = color;
  });
  // Arbitrage 25/11/26 : plus de rappel du nom d'ontologie dans le SVG, les menus
  // déroulants au-dessus de chaque colonne portent déjà l'information. La bande de
  // tête (44 px) qu'elle réservait est récupérée, la première classe démarre en haut.
  if (!nodes.length) {
    // rien a l'ecran (option « (aucune) » des deux cotes ou filtres tout masques) :
    // un message discret, les menus restent disponibles pour relancer l'affichage
    const th = mk('text', {x: W / 2, y: 36, 'text-anchor': 'middle'}, svg);
    th.textContent = 'rien à afficher pour ces filtres ou cette sélection';
    th.style.fill = 'var(--muted)'; th.style.fontSize = '12px';
  }
  const lines = links.map(l => {
    const a = byId[l.e.s], b = byId[l.e.t];
    const x1 = a.col < b.col ? xr[a.col] : xl[a.col], x2 = a.col < b.col ? xl[b.col] : xr[b.col];
    // Rendu selon le type officiel : equivalence = double trait, subClassOf simple
    // (la fleche porte le sens, ext vers base ou l'inverse), restriction = pointille.
    const el = mk('line', {x1: x1 + (l.e.kind === 'equiv' ? 3 : 0), y1: a.y - (l.e.kind === 'equiv' ? 1.6 : 0),
      x2: x2 - (l.e.kind === 'equiv' ? 3 : 0), y2: b.y - (l.e.kind === 'equiv' ? 1.6 : 0),
      'stroke-width': l.e.kind === 'equiv' ? 1.3 : (l.e.kind === 'sub' ? 1.5 : 1.2),
      'stroke-dasharray': l.e.kind === 'psig' ? '6 3' : (l.e.kind === 'prop' ? '2 3' : '')}, svg);
    if (l.e.kind === 'equiv') {
      // deuxieme trait du double trait, meme style que le premier
      const el2 = mk('line', {x1: x1 + 3, y1: a.y + 1.6, x2: x2 - 3, y2: b.y + 1.6, 'stroke-width': 1.3}, svg);
      el2.style.stroke = 'var(--line)'; el2.style.opacity = 0.75;
      el._el2 = el2;   // reference pour dimmer/surligner les deux traits ensemble
    }
    if (l.e.kind !== 'equiv') el.setAttribute('marker-end', 'url(#a)');
    el.style.stroke = 'var(--line)'; el.style.opacity = 0.75;
    return {el, e: l.e, a, b, base: 'var(--line)', dim: 0.75};
  });
  const crossLines = cross.map(e => {
    const a = byId[e.s], b = byId[e.t];
    const x1 = a.col < b.col ? xr[a.col] : xl[a.col], x2 = a.col < b.col ? xl[b.col] : xr[b.col];
    const el = mk('line', {x1, y1: a.y, x2, y2: b.y,
      'stroke-width': e.kind === 'prop' ? 1.2 : 1.5,
      'stroke-dasharray': e.kind === 'psig' ? '6 3' : (e.kind === 'prop' ? '2 3' : '3 4')}, svg);
    el.style.stroke = e.kind === 'psig' ? '#3E7CB1' : '#B08968'; el.style.opacity = 0.5;
    el.setAttribute('marker-end', 'url(#a)');
    return {el, e, a, b, base: e.kind === 'psig' ? '#3E7CB1' : '#B08968', dim: 0.5};
  });
  const all = lines.concat(crossLines);
  // Zone de clic invisible au-dessus de chaque lien : le trait dessine reste fin,
  // la bande de 12 px transparente rend le lien facile a cliquer. Pour l'equivalence
  // (double trait), une bande unique centree entre les deux segments.
  const hit = all.map(o => {
    const a = o.a, b = o.b;
    const hx1 = (a.col < b.col ? xr[a.col] : xl[a.col]) + (o.e.kind === 'equiv' ? 3 : 0);
    const hx2 = (a.col < b.col ? xl[b.col] : xr[b.col]) - (o.e.kind === 'equiv' ? 3 : 0);
    const el = mk('line', {x1: hx1, y1: a.y, x2: hx2, y2: b.y, 'stroke-width': 12,
      'pointer-events': 'stroke', class: 'hit'}, svg);
    el.style.stroke = 'transparent'; el.style.cursor = 'pointer';
    const ti = mk('title', {}, el);
    ti.textContent = a.label + '  —  ' + o.e.label + '  →  ' + b.label;
    el.addEventListener('click', ev => { ev.stopPropagation(); pickEdge(o); });
    return el;
  });
  const groups = nodes.map(n => {
    const g = mk('g', {}, svg); g.style.cursor = 'pointer';
    const r = mk('rect', {x: n.x - n.w / 2, y: n.y - 12, width: n.w, height: 24, rx: 5,
      fill: COLORS[n.col], 'fill-opacity': 0.16, stroke: COLORS[n.col], 'stroke-width': 1}, g);
    const t = mk('text', {x: n.x, y: n.y, 'text-anchor': 'middle', 'dominant-baseline': 'central'}, g);
    t.textContent = n.label; t.style.fill = 'var(--fg)'; t.style.fontSize = '12px';
    if (n.exp) {   // boite deployee par « (tout afficher) » : contour pointille, la teinte marque le deploiement
      r.setAttribute('stroke-dasharray', '4 2');
      r.setAttribute('fill-opacity', '0.10');
    }
    g.addEventListener('click', ev => { ev.stopPropagation();
      if (n.exp) { expandedNS.delete(n.o); render(); return; }   // retraction par le clic
      pick(n.id);
    });
    return {g, n};
  });
  // Bouton « (tout afficher) » sous la derniere boite de chaque colonne laterale
  // qui cache des classes de l'ontologie selectionnee, ou deja deployee (le
  // bouton devient alors « (réduire) », seul moyen visible de retracter :
  // apres un deploiement complet hidden tombe a 0, sans cette clause le bouton
  // disparaitrait et l'affichage resterait bloque en mode deploye). La teinte
  // coloree + le contour pointille, comme les boites deployees. Un clic deploie
  // ou retracte, le rendu suit. Sous le CRM central, jamais de bouton : la
  // colonne est de principe non filtree.
  present.forEach(c => {
    if (c === 1) return;
    const ns = selNS[c];
    if (!ns) return;
    const inCol = nodes.filter(n => n.col === c);
    if (!inCol.length) return;
    const hidden = D.nodes.filter(n => n.o === ns && !PNODES.has(n.id)
      && !inCol.some(m => m.id === n.id)).length;
    const isExp = expandedNS.has(ns);
    if (!hidden && !isExp) return;   // rien a deplouer ni retracter
    const lastY = Math.max(...inCol.map(n => n.y));
    const cw = Math.max(100, textWidth(isExp ? '(réduire)' : '(tout afficher)') + 10);
    const rect = mk('rect', {x: (xl[c] + xr[c]) / 2 - cw / 2, y: lastY + 20, width: cw, height: 18, rx: 5,
      fill: COLORS[c], 'fill-opacity': 0.10, stroke: COLORS[c], 'stroke-width': 1,
      'stroke-dasharray': '4 2'}, svg);
    rect.style.cursor = 'pointer';
    const bt = mk('text', {x: (xl[c] + xr[c]) / 2, y: lastY + 29, 'text-anchor': 'middle',
      'dominant-baseline': 'central'}, svg);
    bt.textContent = isExp ? '(réduire)' : '(tout afficher)';
    bt.style.fill = 'var(--muted)'; bt.style.fontSize = '11px'; bt.style.cursor = 'pointer';
    [rect, bt].forEach(el => el.addEventListener('click', ev => { ev.stopPropagation();
      if (expandedNS.has(ns)) expandedNS.delete(ns); else expandedNS.add(ns);
      render();
    }));
  });
  let tag = null;   // pastille d'intitule posee sur le trait clique (une seule a la fois)
  function clearTag() { if (tag) { tag.remove(); tag = null; } }
  function pickEdge(o) {
    clearTag();
    all.forEach(p => {
      const hot = p === o;
      p.el.style.opacity = hot ? 1 : 0.06;
      p.el.style.stroke = hot ? '#378ADD' : p.base;
      if (p.el._el2) { p.el._el2.style.opacity = hot ? 1 : 0.06; p.el._el2.style.stroke = hot ? '#378ADD' : p.base; }
      if (p.e.kind !== 'equiv') p.el.setAttribute('marker-end', hot ? 'url(#ah)' : 'url(#a)');
    });
    const on = new Set([o.a.id, o.b.id]);
    groups.forEach(g => g.g.style.opacity = on.has(g.n.id) ? 1 : 0.22);
    // intitule officiel de la relation, directement sur le trait, au milieu
    const mx = (parseFloat(o.el.getAttribute('x1')) + parseFloat(o.el.getAttribute('x2'))) / 2;
    const my = (parseFloat(o.el.getAttribute('y1')) + parseFloat(o.el.getAttribute('y2'))) / 2;
    const tw = Math.max(64, textWidth(o.e.label) + 14);
    tag = mk('g', {}, svg);
    mk('rect', {x: mx - tw / 2, y: my - 9, width: tw, height: 18, rx: 5,
      fill: 'var(--bg)', 'fill-opacity': 0.95, stroke: '#378ADD', 'stroke-width': 1}, tag);
    const t = mk('text', {x: mx, y: my, 'text-anchor': 'middle', 'dominant-baseline': 'central'}, tag);
    t.textContent = o.e.label; t.style.fill = 'var(--fg)'; t.style.fontSize = '11px';
  }
  function reset() {
    clearTag();
    all.forEach(o => { o.el.style.opacity = o.dim; o.el.style.stroke = o.base;
      if (o.el._el2) { o.el._el2.style.opacity = o.dim; o.el._el2.style.stroke = o.base; }
      if (o.e.kind !== 'equiv') o.el.setAttribute('marker-end', 'url(#a)'); });
    groups.forEach(o => o.g.style.opacity = 1);
  }
  function pick(id) {
    clearTag();
    const on = new Set([id]);
    all.forEach(o => {
      const hit = o.e.s === id || o.e.t === id;
      if (hit) { on.add(o.e.s); on.add(o.e.t); }
      o.el.style.opacity = hit ? 1 : 0.06;
      o.el.style.stroke = hit ? '#378ADD' : o.base;
      if (o.el._el2) {
        o.el._el2.style.opacity = hit ? 1 : 0.06;
        o.el._el2.style.stroke = hit ? '#378ADD' : o.base;
      }
      if (o.e.kind !== 'equiv') o.el.setAttribute('marker-end', hit ? 'url(#ah)' : 'url(#a)');
    });
    groups.forEach(o => o.g.style.opacity = on.has(o.n.id) ? 1 : 0.22);
  }
  svg.onclick = reset;
  reset();
}
render();
</script>
</body>
</html>
"""


def build_html(data, title):
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    return TEMPLATE.replace("__TITLE__", title).replace("__DATA__", payload)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("ttl", nargs="+", help="un ou plusieurs fichiers Turtle (le pont suffit)")
    p.add_argument("-o", "--output", default="graphe_ontologies.html")
    p.add_argument("--crm-ns", default=CRM_NS, help="espace de noms du centre (défaut : CIDOC CRM base)")
    p.add_argument("--lang", default="en", help="langue préférée des libellés (repli : en)")
    p.add_argument("--title", default="Ontologies alignées sur CIDOC CRM")
    p.add_argument("--catalog", action="append", default=None, metavar="XML",
                   help="catalog Protégé à utiliser (répétable ; sans cette option, "
                        "catalog*.xml est cherché à côté des fichiers d'entrée)")
    p.add_argument("--no-imports", action="store_true",
                   help="ne pas suivre les owl:imports (charge seulement les fichiers donnés)")
    args = p.parse_args()

    catalog_files = ([Path(c).resolve() for c in args.catalog]
                     if args.catalog else find_catalogs(args.ttl))
    catalog_map = {}
    for c in catalog_files:
        print(f"catalog : {c.name}")
        for k, v in parse_catalog(c).items():
            catalog_map.setdefault(k, v)

    warnings = []
    graph, loaded = load_graph(args.ttl, catalog_map, not args.no_imports,
                               lambda m: warnings.append(m) or print("  avertissement :", m))
    data = extract(graph, args.crm_ns, args.lang, ontology_labels(graph, args.lang))
    if not data["ontologies"]:
        sys.exit("Aucun lien vers l'espace de noms central : vérifiez --crm-ns.")
    Path(args.output).write_text(build_html(data, args.title), encoding="utf-8")
    names = ", ".join("%s (%d)" % (o["name"], o["count"]) for o in data["ontologies"])
    print("%d fichiers chargés, %d classes, %d arêtes" % (len(loaded), len(data["nodes"]), len(data["edges"])))
    print("ontologies : %s" % names)
    print("-> %s" % args.output)


if __name__ == "__main__":
    main()
