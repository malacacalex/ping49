"""
Serveur MCP « Pitch » - PING 49 LocalVibeCoding AI
Pôle Serveurs MCP - Dorra BELKAHLA

Idée : le serveur donne des faits fiables et fait les calculs, le modèle écrit le texte.
1. faits_projet : routes de l'API, fonctions et classes documentées, nombre de tests,
   historique Git, langages et bibliothèques. Le code n'est pas renvoyé.
2. duree_pitch : calcule la durée d'un texte à l'oral et dit combien de mots couper.
3. enregistrer_pitch : enregistre README.md, pitch.md (texte du pitch) ou demo.md (script de démo).

Lancer le test :  npx @modelcontextprotocol/inspector python serveur_pitch.py
"""

import ast
import json
import re
import subprocess
from collections import Counter
from pathlib import Path

from mcp.server import MCPServer

mcp = MCPServer("Pitch")

DOSSIERS_IGNORES = {
    ".git", "node_modules", "__pycache__", ".venv", "venv", "env",
    ".idea", ".vscode", "dist", "build", ".pytest_cache", ".mypy_cache",
}
LANGAGES = {
    ".py": "Python", ".js": "JavaScript", ".jsx": "JavaScript (React)", ".ts": "TypeScript",
    ".tsx": "TypeScript (React)", ".html": "HTML", ".css": "CSS", ".java": "Java",
    ".c": "C", ".cpp": "C++", ".sql": "SQL",
}
MAX_FICHIERS = 400
MAX_ROUTES = 30
MAX_ELEMENTS = 20     # fonctions ou classes documentées
MAX_README = 800      # caractères du README envoyés au modèle
MAX_CONTENU = 20000   # taille max d'un document enregistré
MOTS_PAR_MINUTE = 130 # vitesse moyenne d'un pitch oral en français

DOCUMENTS = {"readme": "README.md", "pitch": "pitch.md", "demo": "demo.md"}

METHODES_HTTP = {"get", "post", "put", "patch", "delete"}
ROUTE_JS = re.compile(r"""\b(?:app|router)\.(get|post|put|patch|delete)\(\s*['"`]([^'"`]+)['"`]""")
TEST_JS = re.compile(r"""\b(?:it|test)\(\s*['"`]""")


def _fichiers(racine: Path) -> list[Path]:
    trouves: list[Path] = []
    for chemin in sorted(racine.rglob("*")):
        if len(trouves) >= MAX_FICHIERS:
            break
        relatif = chemin.relative_to(racine)
        if any(p in DOSSIERS_IGNORES or p.startswith(".") for p in relatif.parts[:-1]):
            continue
        if chemin.is_file() and not chemin.name.startswith("."):
            trouves.append(chemin)
    return trouves


def _routes_python(arbre: ast.AST) -> list[str]:
    """Routes FastAPI (@app.get("/x")) et Flask (@app.route("/x", methods=[...]))."""
    routes = []
    for noeud in ast.walk(arbre):
        if not isinstance(noeud, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for deco in noeud.decorator_list:
            if not (isinstance(deco, ast.Call) and isinstance(deco.func, ast.Attribute)):
                continue
            methode = deco.func.attr.lower()
            chemin = deco.args[0].value if deco.args and isinstance(deco.args[0], ast.Constant) else None
            if not isinstance(chemin, str):
                continue
            if methode in METHODES_HTTP:
                routes.append(f"{methode.upper()} {chemin}")
            elif methode == "route":
                methodes = ["GET"]
                for mot_cle in deco.keywords:
                    if mot_cle.arg == "methods" and isinstance(mot_cle.value, (ast.List, ast.Tuple)):
                        methodes = [str(e.value).upper() for e in mot_cle.value.elts if isinstance(e, ast.Constant)]
                routes.append(f"{'/'.join(methodes)} {chemin}")
    return routes


def _premiere_ligne(doc: str | None) -> str:
    return doc.strip().splitlines()[0][:100] if doc and doc.strip() else ""


def _git(racine: Path, *arguments: str) -> str:
    try:
        resultat = subprocess.run(
            ["git", *arguments], cwd=racine, capture_output=True, text=True,
            encoding="utf-8", errors="ignore", timeout=10,
        )
        return resultat.stdout.strip() if resultat.returncode == 0 else ""
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return ""


def _bibliotheques(racine: Path) -> list[str]:
    trouvees: list[str] = []
    requirements = racine / "requirements.txt"
    if requirements.exists():
        for ligne in requirements.read_text(encoding="utf-8", errors="ignore").splitlines():
            ligne = ligne.strip()
            if ligne and not ligne.startswith(("#", "-")):
                trouvees.append(re.split(r"[=<>~!\[; ]", ligne)[0])
    package = racine / "package.json"
    if package.exists():
        try:
            trouvees += list(json.loads(package.read_text(encoding="utf-8", errors="ignore"))
                             .get("dependencies", {}).keys())
        except json.JSONDecodeError:
            pass
    return trouvees[:25]


@mcp.tool()
def faits_projet() -> str:
    """Rassemble les faits fiables du projet pour écrire un README, un pitch ou une démo :
    début du README, langages, bibliothèques, routes de l'API, fonctions et classes
    documentées, nombre de tests et historique Git. Le code lui-même n'est pas renvoyé.
    À appeler avant d'écrire, pour ne rien inventer."""
    racine = Path(".").resolve()
    fichiers = _fichiers(racine)
    parties = [f"Projet : {racine.name} ({len(fichiers)} fichiers)"]

    readme = next((racine / n for n in ("README.md", "readme.md") if (racine / n).exists()), None)
    if readme:
        texte = readme.read_text(encoding="utf-8", errors="ignore").strip()
        parties.append("README (début) : " + (texte[:MAX_README] + " [...]" if len(texte) > MAX_README else texte))
    else:
        parties.append("README : aucun.")

    langages = Counter(LANGAGES[f.suffix] for f in fichiers if f.suffix in LANGAGES)
    if langages:
        parties.append("Langages : " + ", ".join(f"{l} ({n} fichiers)" for l, n in langages.most_common()))
    biblios = _bibliotheques(racine)
    parties.append("Bibliothèques : " + (", ".join(biblios) if biblios else "aucune déclarée"))

    routes: list[str] = []
    elements: list[str] = []
    nb_tests = 0
    for fichier in fichiers:
        relatif = str(fichier.relative_to(racine)).replace("\\", "/")
        if fichier.suffix == ".py":
            try:
                arbre = ast.parse(fichier.read_text(encoding="utf-8", errors="ignore"))
            except SyntaxError:
                continue
            routes += [f"{r}  ({relatif})" for r in _routes_python(arbre)]
            for noeud in ast.walk(arbre):
                if isinstance(noeud, (ast.FunctionDef, ast.AsyncFunctionDef)) and noeud.name.startswith("test"):
                    nb_tests += 1
                elif isinstance(noeud, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    doc = _premiere_ligne(ast.get_docstring(noeud))
                    if doc and not noeud.name.startswith("_"):
                        sorte = "classe" if isinstance(noeud, ast.ClassDef) else "fonction"
                        elements.append(f"{sorte} {noeud.name} ({relatif}) : {doc}")
        elif fichier.suffix in (".js", ".jsx", ".ts", ".tsx", ".mjs"):
            texte = fichier.read_text(encoding="utf-8", errors="ignore")
            routes += [f"{m.upper()} {c}  ({relatif})" for m, c in ROUTE_JS.findall(texte)]
            if ".test." in fichier.name or ".spec." in fichier.name:
                nb_tests += len(TEST_JS.findall(texte))

    if routes:
        lignes = routes[:MAX_ROUTES] + ([f"... ({len(routes) - MAX_ROUTES} de plus)"] if len(routes) > MAX_ROUTES else [])
        parties.append(f"Routes de l'API ({len(routes)}) :\n" + "\n".join("  " + r for r in lignes))
    else:
        parties.append("Routes de l'API : aucune trouvée.")
    if elements:
        parties.append("Fonctions et classes documentées :\n" + "\n".join("  " + e for e in elements[:MAX_ELEMENTS]))
    parties.append(f"Tests : {nb_tests} tests écrits (comptés dans le code, pas exécutés).")

    if (racine / ".git").exists():
        nb_commits = _git(racine, "rev-list", "--count", "HEAD") or "0"
        auteurs = _git(racine, "log", "--format=%an").splitlines()
        derniers = _git(racine, "log", "-n", "8", "--format=%ad : %s", "--date=short")
        parties.append(
            f"Git : {nb_commits} commits, {len(set(auteurs))} contributeur(s) "
            f"({', '.join(sorted(set(auteurs))[:6])}).\nDerniers commits :\n"
            + "\n".join("  " + l for l in derniers.splitlines())
        )
    else:
        parties.append("Git : pas de dépôt Git.")

    return "\n\n".join(parties)


@mcp.tool()
def duree_pitch(texte: str, duree_cible_minutes: float = 3.0) -> str:
    """Calcule combien de temps dure un texte lu à l'oral (environ 130 mots par minute)
    et dit s'il faut couper ou ajouter des mots pour tenir la durée cible."""
    nb_mots = len(re.findall(r"\w+(?:['’-]\w+)*", texte))
    if nb_mots == 0:
        return "Erreur : le texte est vide."
    secondes = round(nb_mots / MOTS_PAR_MINUTE * 60)
    cible = round(duree_cible_minutes * 60)
    duree = f"{secondes // 60} min {secondes % 60:02d} s"
    ecart_mots = nb_mots - round(duree_cible_minutes * MOTS_PAR_MINUTE)
    if abs(secondes - cible) <= 10:
        conseil = "La durée est bonne."
    elif ecart_mots > 0:
        conseil = f"Trop long de {secondes - cible} s : couper environ {ecart_mots} mots."
    else:
        conseil = f"Trop court de {cible - secondes} s : on peut ajouter environ {-ecart_mots} mots."
    return f"{nb_mots} mots, environ {duree} à l'oral (cible : {duree_cible_minutes:g} min). {conseil}"


@mcp.tool()
def enregistrer_pitch(type_document: str, contenu: str, remplacer: bool = False) -> str:
    """Enregistre un document de présentation écrit en Markdown dans le projet.

    type_document : "readme" (README.md), "pitch" (pitch.md, texte du pitch oral)
    ou "demo" (demo.md, script de la démo étape par étape).
    Un fichier existant n'est remplacé que si remplacer=true.
    """
    type_document = type_document.strip().lower()
    if type_document not in DOCUMENTS:
        return 'Erreur : type_document doit être "readme", "pitch" ou "demo".'
    if not contenu.strip():
        return "Erreur : le contenu est vide."
    if len(contenu) > MAX_CONTENU:
        return f"Erreur : le document est trop long (plus de {MAX_CONTENU} caractères)."
    fichier = Path(DOCUMENTS[type_document])
    if fichier.exists() and not remplacer:
        return f"Erreur : {fichier.name} existe déjà. Mets remplacer=true pour le mettre à jour."
    fichier.write_text(contenu.strip() + "\n", encoding="utf-8")
    return f"{fichier.name} enregistré ({len(contenu.splitlines())} lignes)."


if __name__ == "__main__":
    mcp.run()
