"""Petit exemple pour tester diagramme_classes (4 classes, 4 liens attendus)."""


class Personne:
    def __init__(self, nom: str, email: str):
        self.nom = nom
        self.email = email


class Membre(Personne):
    def emprunter(self, livre: "Livre"):
        pass


class Livre:
    titre: str
    auteur: str
    disponible: bool = True

    def est_disponible(self):
        return self.disponible


class Emprunt:
    def __init__(self, membre: Membre, livre: Livre, date: str):
        self.membre = membre
        self.livre = livre
        self.date = date

    def rendre(self):
        pass
