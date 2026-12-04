# Serveurs MCP – PING 49 LocalVibeCoding AI

Pôle Serveurs MCP : Dorra BELKAHLA, avec Wadjoud PHILIPPE.

Trois serveurs MCP qui donnent des outils à l'agent OpenCode. Règle suivie : **le serveur calcule des faits exacts et écrit la syntaxe, le modèle choisit l'outil et rédige le texte.** Testés le 03/12 et le 04/12 avec `qwen3.6-35b-a3b` sur vLLM (Numanthia) et OpenCode 1.19.6 : le modèle a choisi le bon outil à chaque demande. Détails dans le rapport du pôle sur Teams.

## Les serveurs

| Fichier | Outils | À quoi ça sert |
| --- | --- | --- |
| `serveur.py` (Données de test) | `creer_donnees_test` | Crée une base SQLite de clients et commandes fictifs (Faker) |
| `serveur_diagramme.py` (Diagramme) | `analyser_dependances`, `diagramme_dependances`, `diagramme_base`, `diagramme_classes`, `diagramme_cas_utilisation`, `diagramme_sequence`, `enregistrer_diagramme` | Schémas Mermaid enregistrés en `.md` (affiché par GitHub) et `.html` |
| `serveur_pitch.py` (Pitch) | `faits_projet`, `duree_pitch`, `enregistrer_pitch` | Faits du projet (routes, tests, Git), durée d'un pitch à l'oral, enregistrement de README/pitch/démo |

Les outils travaillent dans le dossier où OpenCode est lancé, c'est-à-dire le projet de l'étudiant. Ils refusent d'écraser un fichier existant sans `remplacer=true` et de sortir du dossier du projet.

## Installer

Python 3.10 ou plus.

```
pip install -r requirements.txt
pip install "mcp[cli]"        # seulement pour tester avec l'inspecteur
```

## Tester un serveur sans IA

```
npx @modelcontextprotocol/inspector python serveur_diagramme.py
```

Puis Connect, Tools, choisir un outil, Execute Tool. Le dossier `exemples/` contient un petit fichier de classes pour tester `diagramme_classes` (4 classes, 4 liens).

## Brancher dans OpenCode

Ajouter une partie `"mcp"` dans `opencode.json`. Sur un PC Windows :

```json
"mcp": {
  "donnees-test": { "type": "local", "command": ["python", "C:\\chemin\\vers\\mcp\\serveur.py"], "enabled": true },
  "diagramme":    { "type": "local", "command": ["python", "C:\\chemin\\vers\\mcp\\serveur_diagramme.py"], "enabled": true },
  "pitch":        { "type": "local", "command": ["python", "C:\\chemin\\vers\\mcp\\serveur_pitch.py"], "enabled": true }
}
```

Dans l'image Docker d'OpenCode : voir `Dockerfile.extrait` et `opencode-mcp.json` (chemins `/opt/mcp/`).

## Exemples de demandes dans OpenCode

- « Crée une base de test avec 20 clients et 50 commandes. »
- « Fais le diagramme de classes de ce projet. »
- « Fais le schéma de la base donnees_test.db. »
- « Montre-moi comment les fichiers de ce projet sont reliés. »
- « Fais le diagramme de cas d'utilisation, avec les acteurs Membre et Bibliothécaire. »
- « Fais le diagramme de séquence de l'emprunt d'un livre. »
- « Rassemble les faits de ce projet, écris un pitch de 3 minutes, vérifie sa durée et enregistre-le. »

## Limites connues

- Diagramme de classes : Python seulement.
- Cas d'utilisation et séquence : syntaxe garantie, contenu écrit par le modèle.
- `faits_projet` compte les tests sans les lancer, et ne voit les bibliothèques que dans `requirements.txt` ou `package.json` (correction prévue).
- Le `.html` a besoin d'internet pour charger Mermaid ; le `.md` sur GitHub non.
