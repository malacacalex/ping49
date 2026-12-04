"""
Serveur MCP « Données de test » - PING 49 LocalVibeCoding AI
Pôle Serveurs MCP - Dorra BELKAHLA

Il donne un outil à l'agent : créer une base SQLite remplie de fausses
données réalistes (clients et commandes), pour qu'un étudiant puisse
tester ou montrer son application dès le début du projet.

Lancer le test :  mcp dev serveur.py
"""

import random
import sqlite3
from pathlib import Path

from faker import Faker
from mcp.server import MCPServer

mcp = MCPServer("Donnees de test")

# Limites pour éviter qu'un étudiant remplisse le disque par erreur
MAX_CLIENTS = 1000
MAX_COMMANDES = 5000


@mcp.tool()
def creer_donnees_test(
    nom_fichier: str = "donnees_test.db",
    nb_clients: int = 20,
    nb_commandes: int = 50,
) -> str:
    """Crée une base SQLite avec des clients et des commandes fictifs.

    Le fichier est créé dans le dossier du projet. Tables créées :
    clients (id, nom, email, ville, date_inscription) et
    commandes (id, client_id, produit, prix, date_commande).
    """
    # Sécurité : seulement un nom de fichier simple, dans le dossier courant
    chemin = Path(nom_fichier)
    if chemin.name != nom_fichier or not nom_fichier.endswith(".db"):
        return "Erreur : donne un simple nom de fichier qui finit par .db (ex. donnees_test.db)."
    if chemin.exists():
        return f"Erreur : {nom_fichier} existe déjà. Choisis un autre nom."

    nb_clients = max(1, min(nb_clients, MAX_CLIENTS))
    nb_commandes = max(0, min(nb_commandes, MAX_COMMANDES))

    faux = Faker("fr_FR")
    produits = ["Clavier", "Souris", "Écran", "Casque", "Webcam", "Câble USB-C", "Disque SSD"]

    base = sqlite3.connect(chemin)
    curseur = base.cursor()
    curseur.execute(
        "CREATE TABLE clients (id INTEGER PRIMARY KEY, nom TEXT, email TEXT, "
        "ville TEXT, date_inscription TEXT)"
    )
    curseur.execute(
        "CREATE TABLE commandes (id INTEGER PRIMARY KEY, client_id INTEGER, produit TEXT, "
        "prix REAL, date_commande TEXT, FOREIGN KEY (client_id) REFERENCES clients(id))"
    )

    for _ in range(nb_clients):
        curseur.execute(
            "INSERT INTO clients (nom, email, ville, date_inscription) VALUES (?, ?, ?, ?)",
            (faux.name(), faux.email(), faux.city(), faux.date_this_decade().isoformat()),
        )
    for _ in range(nb_commandes):
        curseur.execute(
            "INSERT INTO commandes (client_id, produit, prix, date_commande) VALUES (?, ?, ?, ?)",
            (
                random.randint(1, nb_clients),
                random.choice(produits),
                round(random.uniform(5, 300), 2),
                faux.date_this_year().isoformat(),
            ),
        )

    base.commit()
    base.close()

    # Réponse courte, pour ne pas remplir la mémoire du modèle
    return (
        f"Base {nom_fichier} créée : {nb_clients} clients et {nb_commandes} commandes. "
        "Tables : clients(id, nom, email, ville, date_inscription), "
        "commandes(id, client_id, produit, prix, date_commande)."
    )


if __name__ == "__main__":
    mcp.run()
