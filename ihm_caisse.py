"""IHM de la caisse autonome (prototype, matériel et BDD simulés).

Installation : pip install pyside6
Lancement    : python ihm_caisse.py
"""
import sys
from datetime import datetime

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QListWidget,
                               QPushButton, QStackedWidget, QVBoxLayout, QWidget)

# Données fictives : à remplacer par la BDD (étudiant 1)
CATALOGUE = {
    "0000000000001": ("Lait 1L", 125, 1030),
    "0000000000002": ("Pâtes 500g", 99, 510),
    "0000000000003": ("Chocolat 100g", 180, 105),
}
CODE_AGENT = "1234"  # démonstration seulement


def euros(centimes):
    return f"{centimes / 100:.2f} €"


def bouton(texte, action):
    b = QPushButton(texte)
    b.setMinimumHeight(60)
    b.clicked.connect(lambda _checked=False: action())
    return b


def titre(texte=""):
    lbl = QLabel(texte)
    lbl.setAlignment(Qt.AlignCenter)
    lbl.setWordWrap(True)
    lbl.setStyleSheet("font-size: 26px; font-weight: bold;")
    return lbl


class Caisse(QStackedWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Caisse autonome")
        self.panier = []        # articles validés par la balance
        self.en_attente = None  # article scanné, pas encore posé
        self.saisie_pin = ""

        # Délai maximal pour poser l'article
        self.delai = QTimer(self)
        self.delai.setSingleShot(True)
        self.delai.timeout.connect(
            lambda: self.alerter("Article non posé dans la zone d'emballage."))

        self.accueil = self.page(
            titre("Bienvenue"), bouton("Commencer mes achats", self.nouvelle_session))
        self.ecran_scan = self.creer_scan()
        self.ecran_depot = self.creer_depot()
        self.ecran_validation = self.creer_validation()
        self.ecran_paiement = self.creer_paiement()
        self.ecran_alerte = self.creer_alerte()
        self.ecran_ticket = self.creer_ticket()
        self.setCurrentWidget(self.accueil)

    def page(self, *elements):
        p = QWidget()
        layout = QVBoxLayout(p)
        for e in elements:
            if isinstance(e, QWidget):
                layout.addWidget(e)
            else:
                layout.addLayout(e)
        self.addWidget(p)
        return p

    # ---------- Construction des écrans ----------
    def creer_scan(self):
        self.msg_scan = titre()
        self.liste_scan = QListWidget()
        self.total_scan = titre()
        simulation = QHBoxLayout()
        for code, (libelle, _, _) in CATALOGUE.items():
            simulation.addWidget(bouton(f"Scan {libelle}", lambda c=code: self.scanner(c)))
        simulation.addWidget(bouton("Code inconnu", lambda: self.scanner("999")))
        self.btn_terminer = bouton("Terminer", self.valider_panier)
        return self.page(self.msg_scan, self.liste_scan, self.total_scan, simulation,
                         bouton("Appeler de l'aide",
                                lambda: self.alerter("Aide demandée par le client.")),
                         self.btn_terminer)

    def creer_depot(self):
        self.msg_depot = titre()
        return self.page(
            self.msg_depot,
            bouton("Simuler : bon poids", self.poids_ok),
            bouton("Simuler : mauvais poids",
                   lambda: self.alerter("Le poids ne correspond pas à l'article.")))

    def creer_validation(self):
        self.liste_validation = QListWidget()
        self.total_validation = titre()
        return self.page(titre("Vérifiez votre panier"), self.liste_validation,
                         self.total_validation,
                         bouton("Retour au scan", self.afficher_scan),
                         bouton("Payer", self.afficher_paiement))

    def creer_paiement(self):
        self.msg_paiement = titre()
        return self.page(
            self.msg_paiement,
            bouton("Simuler : carte acceptée", self.payer),
            bouton("Simuler : carte refusée",
                   lambda: self.msg_paiement.setText("Carte refusée. Réessayez avec une carte.")),
            bouton("Retour", self.valider_panier))

    def creer_alerte(self):
        self.msg_alerte = titre()
        self.msg_alerte.setStyleSheet(
            "font-size: 26px; background: #b00020; color: white; padding: 20px;")
        self.affichage_pin = titre()
        clavier = QHBoxLayout()
        for chiffre in "1234567890":
            clavier.addWidget(bouton(chiffre, lambda c=chiffre: self.taper_pin(c)))
        return self.page(self.msg_alerte, titre("Code agent"), self.affichage_pin,
                         clavier, bouton("Débloquer", self.debloquer))

    def creer_ticket(self):
        self.liste_ticket = QListWidget()
        return self.page(titre("Merci pour votre visite"), self.liste_ticket,
                         bouton("Nouveau client", lambda: self.setCurrentWidget(self.accueil)))

    # ---------- Déroulement d'une session ----------
    def total(self):
        return sum(prix for _, prix, _ in self.panier)

    def remplir(self, liste):
        liste.clear()
        for libelle, prix, _ in self.panier:
            liste.addItem(f"{libelle}    {euros(prix)}")

    def nouvelle_session(self):
        self.panier = []
        self.en_attente = None
        self.afficher_scan()

    def afficher_scan(self, message="Scannez un article"):
        self.msg_scan.setText(message)
        self.remplir(self.liste_scan)
        self.total_scan.setText(f"Total : {euros(self.total())}")
        self.btn_terminer.setEnabled(bool(self.panier))
        self.setCurrentWidget(self.ecran_scan)

    def scanner(self, code):  # appelé plus tard par le module scanner (E3)
        if self.currentWidget() is not self.ecran_scan:
            return
        article = CATALOGUE.get(code)
        if article is None:
            self.afficher_scan("Article inconnu. Réessayez ou appelez de l'aide.")
            return
        self.en_attente = article
        self.msg_depot.setText(f"Posez « {article[0]} » dans la zone d'emballage")
        self.setCurrentWidget(self.ecran_depot)
        self.delai.start(15000)

    def poids_ok(self):  # appelé plus tard par le module balance (E4)
        if self.en_attente is None or self.currentWidget() is not self.ecran_depot:
            return
        self.delai.stop()
        self.panier.append(self.en_attente)
        self.en_attente = None
        self.afficher_scan()

    def alerter(self, cause):
        self.delai.stop()
        self.saisie_pin = ""
        self.affichage_pin.setText("")
        self.msg_alerte.setText(f"ATTENTION\n{cause}\nUn agent va vous aider.")
        self.setCurrentWidget(self.ecran_alerte)

    def taper_pin(self, chiffre):
        self.saisie_pin = (self.saisie_pin + chiffre)[:4]
        self.affichage_pin.setText("●" * len(self.saisie_pin))

    def debloquer(self):
        if self.saisie_pin == CODE_AGENT:
            self.en_attente = None  # l'article en cause doit être rescanné
            self.afficher_scan("Débloqué. Retirez l'article non validé puis rescannez-le.")
        else:
            self.saisie_pin = ""
            self.affichage_pin.setText("Code incorrect")

    def valider_panier(self):
        self.remplir(self.liste_validation)
        self.total_validation.setText(f"Total : {euros(self.total())}")
        self.setCurrentWidget(self.ecran_validation)

    def afficher_paiement(self):
        self.msg_paiement.setText(f"À payer : {euros(self.total())}\nPaiement par carte uniquement : présentez votre carte")
        self.setCurrentWidget(self.ecran_paiement)

    def payer(self):
        # À l'intégration : enregistrer ici le ticket en BDD (E1)
        self.remplir(self.liste_ticket)
        self.liste_ticket.addItem(f"TOTAL    {euros(self.total())}")
        self.liste_ticket.addItem("Paiement : carte bancaire (simulé)")
        self.liste_ticket.addItem(datetime.now().strftime("%d/%m/%Y %H:%M"))
        self.setCurrentWidget(self.ecran_ticket)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    caisse = Caisse()
    caisse.resize(900, 650)  # sur la vraie caisse : caisse.showFullScreen()
    caisse.show()
    sys.exit(app.exec())
