"""
Serveur MCP « Diagramme » - PING 49 LocalVibeCoding AI
Pôle Serveurs MCP - Dorra BELKAHLA

Idée : le serveur calcule des faits exacts et écrit lui-même la syntaxe Mermaid.
Calculés à partir du projet (exacts) :
1. analyser_dependances : trouve les vrais liens entre fichiers (imports Python et JavaScript).
2. diagramme_dependances : dessine le schéma de ces liens.
3. diagramme_base : lit une base SQLite et dessine son schéma (tables, colonnes, liens).
4. diagramme_classes : diagramme de classes UML des fichiers Python.
Contenu donné par le modèle, syntaxe écrite par le serveur (toujours valide) :
5. diagramme_cas_utilisation : acteurs et ce qu'ils peuvent faire.
6. diagramme_sequence : participants et messages échangés, dans l'ordre.
Dernier recours :
7. enregistrer_diagramme : enregistre un schéma Mermaid écrit à la main par le modèle.
Chaque schéma est enregistré en .md (affiché par GitHub) et en .html (à ouvrir dans un navigateur).

Lancer le test :  npx @modelcontextprotocol/inspector python serveur_diagramme.py
"""

import ast
import html
import re
import sqlite3
from pathlib import Path

from mcp.server import MCPServer

mcp = MCPServer("Diagramme")

DOSSIERS_IGNORES = {
    ".git", "node_modules", "__pycache__", ".venv", "venv", "env",
    ".idea", ".vscode", "dist", "build", ".pytest_cache", ".mypy_cache",
}
EXTENSIONS_JS = (".js", ".jsx", ".ts", ".tsx", ".mjs")
MAX_FICHIERS = 300   # fichiers analysés au maximum
MAX_LIENS = 150      # liens gardés au maximum, pour un schéma lisible

TYPES_MERMAID = (
    "graph", "flowchart", "sequenceDiagram", "classDiagram",
    "erDiagram", "stateDiagram", "C4Context", "mindmap",
)

PAGE_HTML = """<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<title>{titre}</title>
<script type="module">
  import mermaid from "https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs";
  mermaid.initialize({{ startOnLoad: true }});
</script>
</head>
<body style="font-family: sans-serif; margin: 40px;">
<h1>{titre}</h1>
<pre class="mermaid">
{code}
</pre>
</body>
</html>
"""


# ---------- Outils internes ----------

def _fichiers_code(racine: Path) -> list[Path]:
    """Liste les fichiers Python et JavaScript du projet, sans les dossiers inutiles."""
    trouves: list[Path] = []
    for chemin in sorted(racine.rglob("*")):
        if len(trouves) >= MAX_FICHIERS:
            break
        relatif = chemin.relative_to(racine)
        if any(p in DOSSIERS_IGNORES or p.startswith(".") for p in relatif.parts[:-1]):
            continue
        if chemin.is_file() and (chemin.suffix == ".py" or chemin.suffix in EXTENSIONS_JS):
            trouves.append(chemin)
    return trouves


def _nom_module(racine: Path, fichier: Path) -> str:
    """app/routes/clients.py -> app.routes.clients ; app/__init__.py -> app"""
    parties = list(fichier.relative_to(racine).with_suffix("").parts)
    if parties and parties[-1] == "__init__":
        parties = parties[:-1]
    return ".".join(parties)


def _liens_python(racine: Path, fichiers: list[Path]) -> set[tuple[str, str]]:
    modules = {_nom_module(racine, f): f for f in fichiers if f.suffix == ".py"}
    # Un module importé par son nom court (ex. "models"), s'il n'y en a qu'un
    par_nom_court: dict[str, list[Path]] = {}
    for nom, f in modules.items():
        par_nom_court.setdefault(nom.split(".")[-1], []).append(f)

    def trouver(nom: str) -> Path | None:
        if nom in modules:
            return modules[nom]
        candidats = par_nom_court.get(nom.split(".")[-1], [])
        return candidats[0] if len(candidats) == 1 and "." not in nom else None

    liens: set[tuple[str, str]] = set()
    for fichier in fichiers:
        if fichier.suffix != ".py":
            continue
        try:
            arbre = ast.parse(fichier.read_text(encoding="utf-8", errors="ignore"))
        except SyntaxError:
            continue
        paquet = _nom_module(racine, fichier).split(".")
        if fichier.name != "__init__.py":
            paquet = paquet[:-1]
        source = str(fichier.relative_to(racine))
        for noeud in ast.walk(arbre):
            cibles: list[Path | None] = []
            if isinstance(noeud, ast.Import):
                cibles = [trouver(a.name) for a in noeud.names]
            elif isinstance(noeud, ast.ImportFrom):
                base = noeud.module or ""
                if noeud.level:  # import relatif : from . import x / from ..y import z
                    debut = paquet[: len(paquet) - (noeud.level - 1)] if noeud.level > 1 else paquet
                    base = ".".join(debut + ([base] if base else []))
                # "from app import models" -> le module app.models ; sinon le module app lui-même
                cibles = [trouver(f"{base}.{a.name}" if base else a.name) for a in noeud.names]
                if not any(cibles) and base:
                    cibles = [trouver(base)]
            for cible in cibles:
                if cible and cible != fichier:
                    liens.add((source, str(cible.relative_to(racine))))
    return liens


IMPORT_JS = re.compile(
    r"""(?:import\s[^'"]*?from\s*|import\s*\(\s*|require\s*\(\s*|import\s+)['"](\.{1,2}/[^'"]+)['"]"""
)


def _liens_js(racine: Path, fichiers: list[Path]) -> set[tuple[str, str]]:
    liens: set[tuple[str, str]] = set()
    for fichier in fichiers:
        if fichier.suffix not in EXTENSIONS_JS:
            continue
        texte = fichier.read_text(encoding="utf-8", errors="ignore")
        for chemin_import in IMPORT_JS.findall(texte):
            base = (fichier.parent / chemin_import).resolve()
            candidats = [base] + [base.with_name(base.name + e) for e in EXTENSIONS_JS] \
                + [base / f"index{e}" for e in EXTENSIONS_JS]
            cible = next((c for c in candidats if c.is_file()), None)
            if cible and cible.is_relative_to(racine) and cible != fichier:
                liens.add((str(fichier.relative_to(racine)), str(cible.relative_to(racine))))
    return liens


def _tous_les_liens() -> tuple[list[tuple[str, str]], int]:
    racine = Path(".").resolve()
    fichiers = _fichiers_code(racine)
    liens = sorted(_liens_python(racine, fichiers) | _liens_js(racine, fichiers))
    return [(a.replace("\\", "/"), b.replace("\\", "/")) for a, b in liens], len(fichiers)


def _nom_valide(nom: str) -> bool:
    return bool(nom) and nom.replace("_", "").replace("-", "").isalnum()


def _sauver(code: str, nom: str, titre: str, remplacer: bool) -> str | None:
    """Écrit <nom>.md et <nom>.html. Renvoie un message d'erreur, ou None si tout va bien."""
    if not _nom_valide(nom):
        return "Erreur : le nom doit contenir seulement des lettres, des chiffres, - ou _ (ex. architecture)."
    fichier_md, fichier_html = Path(f"{nom}.md"), Path(f"{nom}.html")
    if not remplacer and (fichier_md.exists() or fichier_html.exists()):
        return f"Erreur : {nom}.md ou {nom}.html existe déjà. Mets remplacer=true pour le mettre à jour."
    fichier_md.write_text(f"# {titre}\n\n```mermaid\n{code}\n```\n", encoding="utf-8")
    fichier_html.write_text(PAGE_HTML.format(titre=html.escape(titre), code=html.escape(code)), encoding="utf-8")
    return None


def _mot(texte: str) -> str:
    """Nettoie un nom pour Mermaid (lettres, chiffres et _ seulement)."""
    propre = re.sub(r"\W", "_", texte or "").strip("_")
    return propre or "x"


# ---------- Outils MCP ----------

@mcp.tool()
def analyser_dependances() -> str:
    """Trouve les vrais liens entre les fichiers du projet en lisant les imports
    (Python et JavaScript/TypeScript). Le code n'est pas renvoyé, seulement les liens
    au format "fichier_a -> fichier_b" (fichier_a importe fichier_b)."""
    liens, nb_fichiers = _tous_les_liens()
    if not liens:
        return f"{nb_fichiers} fichiers de code analysés, aucun import entre eux."
    lignes = [f"{a} -> {b}" for a, b in liens[:MAX_LIENS]]
    if len(liens) > MAX_LIENS:
        lignes.append(f"... ({len(liens) - MAX_LIENS} liens de plus)")
    return f"{nb_fichiers} fichiers analysés, {len(liens)} liens :\n" + "\n".join(lignes)


@mcp.tool()
def diagramme_dependances(nom: str = "dependances", remplacer: bool = False) -> str:
    """Dessine automatiquement le schéma des liens entre les fichiers du projet
    (d'après les imports) et l'enregistre en <nom>.md et <nom>.html."""
    liens, nb_fichiers = _tous_les_liens()
    if not liens:
        return f"Rien à dessiner : {nb_fichiers} fichiers analysés, aucun import entre eux."
    liens = liens[:MAX_LIENS]
    noeuds = sorted({f for lien in liens for f in lien})
    ids = {f: f"n{i}" for i, f in enumerate(noeuds)}
    lignes = ["flowchart LR"]
    lignes += [f'  {ids[f]}["{f}"]' for f in noeuds]
    lignes += [f"  {ids[a]} --> {ids[b]}" for a, b in liens]
    erreur = _sauver("\n".join(lignes), nom, "Dépendances entre les fichiers", remplacer)
    if erreur:
        return erreur
    return f"Schéma enregistré : {nom}.md et {nom}.html ({len(noeuds)} fichiers, {len(liens)} liens)."


@mcp.tool()
def diagramme_base(fichier_db: str, nom: str = "schema_base", remplacer: bool = False) -> str:
    """Lit une base SQLite du projet et dessine automatiquement son schéma
    (tables, colonnes, clés primaires et liens entre tables), enregistré en
    <nom>.md et <nom>.html. La base est ouverte en lecture seule."""
    chemin = Path(fichier_db).resolve()
    racine = Path(".").resolve()
    if not chemin.is_relative_to(racine) or not chemin.is_file():
        return "Erreur : donne le chemin d'un fichier .db qui existe dans le projet (ex. donnees_test.db)."

    try:
        base = sqlite3.connect(chemin.as_uri() + "?mode=ro", uri=True)
        tables = [t for (t,) in base.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        lignes = ["erDiagram"]
        liens = []
        for table in tables:
            colonnes = base.execute(f'PRAGMA table_info("{table}")').fetchall()
            cles = base.execute(f'PRAGMA foreign_key_list("{table}")').fetchall()
            colonnes_fk = {c[3] for c in cles}
            lignes.append(f"  {_mot(table)} {{")
            for _, nom_col, type_col, _, _, pk in colonnes:
                marque = " PK" if pk else (" FK" if nom_col in colonnes_fk else "")
                lignes.append(f"    {_mot(type_col) if type_col else 'ANY'} {_mot(nom_col)}{marque}")
            lignes.append("  }")
            for c in cles:  # c[2] = table cible, c[3] = colonne locale
                liens.append(f'  {_mot(c[2])} ||--o{{ {_mot(table)} : "{_mot(c[3])}"')
        base.close()
    except sqlite3.Error as e:
        return f"Erreur : impossible de lire la base ({e})."

    if not tables:
        return "La base ne contient aucune table."
    erreur = _sauver("\n".join(lignes + liens), nom, f"Schéma de la base {chemin.name}", remplacer)
    if erreur:
        return erreur
    return f"Schéma enregistré : {nom}.md et {nom}.html ({len(tables)} tables : {', '.join(tables)} ; {len(liens)} liens)."


MAX_CLASSES = 40     # classes dessinées au maximum
MAX_MEMBRES = 15     # attributs ou méthodes affichés par classe


def _type_mermaid(annotation: ast.expr | None) -> str:
    """list[int] -> list~int~ (Mermaid écrit les types génériques avec ~)."""
    if annotation is None:
        return ""
    texte = ast.unparse(annotation).replace("[", "~").replace("]", "~").replace("|", "/")
    return re.sub(r"[\s'\"]", "", texte)


def _noms_dans(annotation: ast.expr | None) -> set[str]:
    """Tous les noms utilisés dans une annotation (ex. list[Commande] -> {list, Commande}).
    Gère aussi les annotations écrites entre guillemets, comme "Commande"."""
    if annotation is None:
        return set()
    noms = {n.id for n in ast.walk(annotation) if isinstance(n, ast.Name)}
    for n in ast.walk(annotation):
        if isinstance(n, ast.Constant) and isinstance(n.value, str):
            try:
                noms |= _noms_dans(ast.parse(n.value, mode="eval").body)
            except SyntaxError:
                pass
    return noms


@mcp.tool()
def diagramme_classes(nom: str = "classes", remplacer: bool = False) -> str:
    """Dessine automatiquement le diagramme de classes UML des fichiers Python du projet
    (classes, attributs, méthodes, héritage et liens entre classes) et l'enregistre en
    <nom>.md et <nom>.html. Tout est lu dans le code, rien n'est deviné."""
    racine = Path(".").resolve()
    classes: dict[str, dict] = {}

    for fichier in _fichiers_code(racine):
        if fichier.suffix != ".py":
            continue
        try:
            arbre = ast.parse(fichier.read_text(encoding="utf-8", errors="ignore"))
        except SyntaxError:
            continue
        for noeud in ast.walk(arbre):
            if not isinstance(noeud, ast.ClassDef) or noeud.name in classes:
                continue
            attributs: dict[str, str] = {}
            annotations_noms: set[str] = set()
            methodes: list[str] = []
            for element in noeud.body:
                # Attributs de classe : "nom: str" ou "nom = Column(...)"
                if isinstance(element, ast.AnnAssign) and isinstance(element.target, ast.Name):
                    attributs[element.target.id] = _type_mermaid(element.annotation)
                    annotations_noms |= _noms_dans(element.annotation)
                elif isinstance(element, ast.Assign):
                    for cible in element.targets:
                        if isinstance(cible, ast.Name) and not cible.id.startswith("__"):
                            attributs.setdefault(cible.id, "")
                elif isinstance(element, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    parametres = [a.arg for a in element.args.args if a.arg not in ("self", "cls")]
                    for a in element.args.args:
                        annotations_noms |= _noms_dans(a.annotation)
                    if element.name == "__init__":
                        # Type des paramètres, pour "self.nom = nom" quand nom est annoté
                        types_params = {a.arg: _type_mermaid(a.annotation) for a in element.args.args}
                        # Attributs d'instance : self.nom = ...
                        for sous in ast.walk(element):
                            cibles = sous.targets if isinstance(sous, ast.Assign) else \
                                [sous.target] if isinstance(sous, ast.AnnAssign) else []
                            for c in cibles:
                                if isinstance(c, ast.Attribute) and isinstance(c.value, ast.Name) \
                                        and c.value.id == "self":
                                    if isinstance(sous, ast.AnnAssign):
                                        type_c = _type_mermaid(sous.annotation)
                                    elif isinstance(sous.value, ast.Name):
                                        type_c = types_params.get(sous.value.id, "")
                                    else:
                                        type_c = ""
                                    attributs.setdefault(c.attr, type_c)
                    elif not element.name.startswith("__"):
                        visibilite = "-" if element.name.startswith("_") else "+"
                        methodes.append(f"{visibilite}{element.name}({', '.join(parametres)})")
            classes[noeud.name] = {
                "bases": [ast.unparse(b).split(".")[-1] for b in noeud.bases],
                "attributs": attributs,
                "methodes": methodes,
                "utilise": annotations_noms,
            }
            if len(classes) >= MAX_CLASSES:
                break

    if not classes:
        return "Aucune classe Python trouvée dans le projet."

    lignes = ["classDiagram"]
    liens: list[str] = []
    for nom_classe, infos in classes.items():
        c = _mot(nom_classe)
        lignes.append(f"  class {c} {{")
        externes = [b for b in infos["bases"] if b not in classes and b != "object"]
        if externes:  # classe de base venant d'une bibliothèque (ex. BaseModel)
            lignes.append(f"    <<{_mot(externes[0])}>>")
        membres = [f"    +{(t + ' ') if t else ''}{_mot(a)}" for a, t in infos["attributs"].items()]
        membres += [f"    {m}" for m in infos["methodes"]]
        lignes += membres[:MAX_MEMBRES]
        if len(membres) > MAX_MEMBRES:
            lignes.append(f"    +... {len(membres) - MAX_MEMBRES} de plus")
        lignes.append("  }")
        for base in infos["bases"]:
            if base in classes:
                liens.append(f"  {_mot(base)} <|-- {c}")
        for autre in sorted(infos["utilise"] & set(classes)):
            if autre != nom_classe and autre not in infos["bases"]:
                liens.append(f"  {c} --> {_mot(autre)}")

    erreur = _sauver("\n".join(lignes + liens), nom, "Diagramme de classes", remplacer)
    if erreur:
        return erreur
    return f"Diagramme de classes enregistré : {nom}.md et {nom}.html ({len(classes)} classes, {len(liens)} liens)."


def _texte(t: str) -> str:
    """Nettoie un texte affiché dans un schéma (guillemets, retours à la ligne, ;)."""
    t = str(t).replace('"', "'").replace(";", ",").replace("#", "n°")
    return re.sub(r"\s+", " ", t.replace("\\n", " ")).strip() or "?"


@mcp.tool()
def diagramme_cas_utilisation(
    acteurs: dict[str, list[str]],
    systeme: str = "Application",
    nom: str = "cas_utilisation",
    remplacer: bool = False,
) -> str:
    """Dessine un diagramme de cas d'utilisation. Tu donnes seulement le contenu,
    le serveur écrit lui-même un Mermaid correct (pas d'erreur de syntaxe possible).

    acteurs : pour chaque acteur, la liste de ce qu'il peut faire, par exemple
    {"Membre": ["Rechercher un livre", "Emprunter un livre"],
     "Bibliothécaire": ["Ajouter un livre", "Emprunter un livre"]}.
    Un cas partagé par deux acteurs n'est dessiné qu'une fois.
    Ne mets que des cas qui existent vraiment dans le projet.
    """
    if not acteurs or not any(acteurs.values()):
        return 'Erreur : donne au moins un acteur avec ses cas, ex. {"Membre": ["Emprunter un livre"]}.'
    cas_ids: dict[str, str] = {}
    lignes = ["flowchart LR"]
    lignes_acteurs = []
    for i, nom_acteur in enumerate(acteurs):
        lignes_acteurs.append(f'  a{i}["👤 {_texte(nom_acteur)}"]')
    lignes += lignes_acteurs
    lignes.append(f'  subgraph sys["{_texte(systeme)}"]')
    for liste in acteurs.values():
        for cas in liste:
            cle = _texte(cas)
            if cle not in cas_ids:
                cas_ids[cle] = f"c{len(cas_ids)}"
                lignes.append(f'    {cas_ids[cle]}(["{cle}"])')
    lignes.append("  end")
    nb_liens = 0
    for i, liste in enumerate(acteurs.values()):
        for cas in dict.fromkeys(_texte(c) for c in liste):
            lignes.append(f"  a{i} --- {cas_ids[cas]}")
            nb_liens += 1
    erreur = _sauver("\n".join(lignes), nom, f"Cas d'utilisation : {_texte(systeme)}", remplacer)
    if erreur:
        return erreur
    return f"Diagramme enregistré : {nom}.md et {nom}.html ({len(acteurs)} acteurs, {len(cas_ids)} cas, {nb_liens} liens)."


@mcp.tool()
def diagramme_sequence(
    participants: list[str],
    messages: list[dict[str, str]],
    titre: str = "Diagramme de séquence",
    nom: str = "sequence",
    remplacer: bool = False,
) -> str:
    """Dessine un diagramme de séquence. Tu donnes seulement le contenu,
    le serveur écrit lui-même un Mermaid correct (pas d'erreur de syntaxe possible).

    participants : dans l'ordre d'affichage, ex. ["Étudiant", "API", "Base de données"].
    messages : dans l'ordre chronologique, chacun avec "de", "vers", "message"
    et éventuellement "retour": "oui" pour une réponse (flèche en pointillés), ex.
    [{"de": "Étudiant", "vers": "API", "message": "POST /login"},
     {"de": "API", "vers": "Étudiant", "message": "jeton", "retour": "oui"}].
    """
    if not participants or not messages:
        return "Erreur : donne au moins un participant et un message."
    ids = {_texte(p): f"p{i}" for i, p in enumerate(participants)}
    lignes = ["sequenceDiagram"]
    lignes += [f"  participant {pid} as {p}" for p, pid in ids.items()]
    for n, m in enumerate(messages, 1):
        de, vers = _texte(m.get("de", "")), _texte(m.get("vers", ""))
        if de not in ids or vers not in ids:
            return f"Erreur au message {n} : « {de} » ou « {vers} » n'est pas dans les participants."
        fleche = "-->>" if str(m.get("retour", "")).lower() in ("oui", "true", "1", "yes") else "->>"
        lignes.append(f"  {ids[de]}{fleche}{ids[vers]}: {_texte(m.get('message', ''))}")
    erreur = _sauver("\n".join(lignes), nom, _texte(titre), remplacer)
    if erreur:
        return erreur
    return f"Diagramme enregistré : {nom}.md et {nom}.html ({len(ids)} participants, {len(messages)} messages)."


@mcp.tool()
def enregistrer_diagramme(
    code_mermaid: str,
    nom: str = "architecture",
    titre: str = "Architecture du projet",
    remplacer: bool = False,
) -> str:
    """Enregistre un diagramme Mermaid écrit à la main en <nom>.md et <nom>.html.
    À utiliser seulement si aucun autre outil ne convient. Préférer :
    diagramme_classes, diagramme_dependances, diagramme_base (calculés, exacts),
    diagramme_cas_utilisation et diagramme_sequence (syntaxe toujours correcte)."""
    code = code_mermaid.strip()
    if code.startswith("```"):
        code = code.strip("`").removeprefix("mermaid").strip()
    if not code.startswith(TYPES_MERMAID):
        return "Erreur : le code doit commencer par un type Mermaid (flowchart TD, graph LR, sequenceDiagram...)."
    erreur = _sauver(code, nom, titre, remplacer)
    return erreur or f"Diagramme enregistré : {nom}.md et {nom}.html."


if __name__ == "__main__":
    mcp.run()
