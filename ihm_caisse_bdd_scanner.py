"""IHM de la caisse autonome, branchée sur la base SQLite (caisse_automatique.py).

Installation : pip install pyside6
Lancement    : python ihm_caisse_bdd.py
(caisse_automatique.py doit être dans le même dossier)

Matériel (scanner, balance, terminal de paiement) toujours simulé par des boutons.
"""
import sqlite3
import sys
from datetime import datetime

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QListWidget,
                               QPushButton, QStackedWidget, QVBoxLayout, QWidget, QLineEdit)

from caisse_automatique import get_db, init_db

CODE_AGENT = "1234"  # démonstration seulement

# Produits insérés au 1er lancement si absents (prix en euros, masse en grammes)
PRODUITS_DEMO = [
    ("0000000000001", "Lait 1L", 1.25, 1030),
    ("0000000000002", "Pâtes 500g", 0.99, 510),
    ("0000000000003", "Chocolat 100g", 1.80, 105),
    ("6935364098117", "Routeur", 29.99, 500),
]


# ---------- Accès BDD (utilise get_db() de ton équipier) ----------
def peupler_demo():
    conn = get_db()
    with conn:
        conn.executemany(
            "INSERT OR IGNORE INTO produit (codeEAN, libelle, prix, masseTheorique) "
            "VALUES (?, ?, ?, ?)", PRODUITS_DEMO)
    conn.close()


def lister_produits():
    conn = get_db()
    lignes = conn.execute("SELECT * FROM produit ORDER BY id_produit").fetchall()
    conn.close()
    return [dict(r) for r in lignes]


def chercher_produit(code_ean):
    conn = get_db()
    ligne = conn.execute("SELECT * FROM produit WHERE codeEAN = ?", (code_ean,)).fetchone()
    conn.close()
    return dict(ligne) if ligne else None


def enregistrer_ticket(panier, anomalies):
    """Écrit Ticket + LigneTicket + Anomalie dans une seule transaction.

    Une Anomalie doit être rattachée à une LigneTicket (id_LigneTicket NOT NULL) :
    elle est donc liée à la ligne du même produit. Une anomalie sur un produit
    finalement jamais validé n'est pas enregistrée (voir remarque à l'équipier BDD).
    """
    conn = get_db()
    try:
        with conn:
            total = round(sum(a["prix"] for a in panier), 2)
            cur = conn.execute(
                "INSERT INTO Ticket (dateTicket, montantTotal) VALUES (?, ?)",
                (datetime.now().isoformat(timespec="seconds"), total))
            id_ticket = cur.lastrowid
            ligne_par_produit = {}
            for a in panier:
                cur = conn.execute(
                    "INSERT INTO LigneTicket (quantite, poidsMesure, id_produit, id_Ticket) "
                    "VALUES (1, ?, ?, ?)", (a["poids_mesure"], a["id_produit"], id_ticket))
                ligne_par_produit.setdefault(a["id_produit"], cur.lastrowid)
            for an in anomalies:
                id_ligne = ligne_par_produit.get(an["id_produit"])
                if id_ligne is not None:
                    conn.execute(
                        "INSERT INTO Anomalie (dateAnomalie, description, poidsAttendu, "
                        "poidsMesure, id_LigneTicket) VALUES (?, ?, ?, ?, ?)",
                        (an["date"], an["description"], an["attendu"], an["mesure"], id_ligne))
        return id_ticket
    finally:
        conn.close()


# ---------- Helpers d'interface ----------
def euros(montant):
    return f"{montant:.2f} €"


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
        self.panier = []        # articles validés par la balance (dicts)
        self.en_attente = None  # produit scanné, pas encore posé
        self.anomalies = []     # anomalies de la session, écrites au paiement
        self.saisie_pin = ""

        # Délai maximal pour poser l'article
        self.delai = QTimer(self)
        self.delai.setSingleShot(True)
        self.delai.timeout.connect(self.article_non_pose)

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

        self.saisie_scan = QLineEdit()
        self.saisie_scan.setPlaceholderText("Scanner ou saisir un code EAN + Entrée")
        self.saisie_scan.returnPressed.connect(self.valider_scan_saisi)

        simulation = QHBoxLayout()
        # Boutons de simulation générés depuis la BDD
        for produit in lister_produits():
            simulation.addWidget(bouton(
                f"Scan {produit['libelle']}",
                lambda c=produit["codeEAN"]: self.scanner(c)))
        simulation.addWidget(bouton("Code inconnu", lambda: self.scanner("999")))
        self.btn_terminer = bouton("Terminer", self.valider_panier)
        return self.page(self.msg_scan, self.liste_scan, self.total_scan,
                         self.saisie_scan, simulation,
                         bouton("Appeler de l'aide",
                                lambda: self.alerter("Aide demandée par le client.")),
                         self.btn_terminer)

    def creer_depot(self):
        self.msg_depot = titre()
        return self.page(
            self.msg_depot,
            bouton("Simuler : bon poids", self.poids_ok),
            bouton("Simuler : mauvais poids", self.mauvais_poids))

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
        return round(sum(a["prix"] for a in self.panier), 2)

    def remplir(self, liste):
        liste.clear()
        for a in self.panier:
            liste.addItem(f"{a['libelle']}    {euros(a['prix'])}")

    def nouvelle_session(self):
        self.panier = []
        self.en_attente = None
        self.anomalies = []
        self.afficher_scan()

    def valider_scan_saisi(self):
        code = self.saisie_scan.text().strip()
        self.saisie_scan.clear()
        if code:
            self.scanner(code)

    def afficher_scan(self, message="Scannez un article"):
        self.msg_scan.setText(message)
        self.remplir(self.liste_scan)
        self.total_scan.setText(f"Total : {euros(self.total())}")
        self.btn_terminer.setEnabled(bool(self.panier))
        self.setCurrentWidget(self.ecran_scan)
        self.saisie_scan.setFocus()

    def scanner(self, code):  # appelé plus tard par le module scanner (E3)
        if self.currentWidget() is not self.ecran_scan:
            return
        produit = chercher_produit(code)
        if produit is None:
            self.afficher_scan("Article inconnu. Réessayez ou appelez de l'aide.")
            return
        self.en_attente = produit
        self.msg_depot.setText(f"Posez « {produit['libelle']} » dans la zone d'emballage")
        self.setCurrentWidget(self.ecran_depot)
        self.delai.start(15000)

    def poids_ok(self):  # à remplacer par le module balance (E4) : poids réel en paramètre
        if self.en_attente is None or self.currentWidget() is not self.ecran_depot:
            return
        self.delai.stop()
        produit = self.en_attente
        self.panier.append({
            "id_produit": produit["id_produit"],
            "libelle": produit["libelle"],
            "prix": produit["prix"],
            "poids_mesure": produit["masseTheorique"],  # simulé = poids attendu
        })
        self.en_attente = None
        self.afficher_scan()

    def mauvais_poids(self):
        if self.en_attente is None or self.currentWidget() is not self.ecran_depot:
            return
        produit = self.en_attente
        self.noter_anomalie(produit, "Poids mesuré différent du poids attendu",
                            round(produit["masseTheorique"] * 1.5, 1))
        self.alerter("Le poids ne correspond pas à l'article.")

    def article_non_pose(self):
        if self.en_attente is not None:
            self.noter_anomalie(self.en_attente, "Article non posé dans le délai imparti", 0.0)
        self.alerter("Article non posé dans la zone d'emballage.")

    def noter_anomalie(self, produit, description, mesure):
        self.anomalies.append({
            "id_produit": produit["id_produit"],
            "date": datetime.now().isoformat(timespec="seconds"),
            "description": description,
            "attendu": produit["masseTheorique"],
            "mesure": mesure,
        })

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
        self.msg_paiement.setText(
            f"À payer : {euros(self.total())}\n"
            "Paiement par carte uniquement : présentez votre carte")
        self.setCurrentWidget(self.ecran_paiement)

    def payer(self):
        try:
            id_ticket = enregistrer_ticket(self.panier, self.anomalies)
        except sqlite3.Error as erreur:
            self.msg_paiement.setText(f"Erreur d'enregistrement : {erreur}\nAppelez un agent.")
            return
        self.remplir(self.liste_ticket)
        self.liste_ticket.addItem(f"TOTAL    {euros(self.total())}")
        self.liste_ticket.addItem("Paiement : carte bancaire (simulé)")
        self.liste_ticket.addItem(f"Ticket n° {id_ticket}")
        self.liste_ticket.addItem(datetime.now().strftime("%d/%m/%Y %H:%M"))
        self.setCurrentWidget(self.ecran_ticket)


if __name__ == "__main__":
    init_db()
    peupler_demo()
    app = QApplication(sys.argv)
    caisse = Caisse()
    caisse.resize(900, 650)  # sur la vraie caisse : caisse.showFullScreen()
    caisse.show()
    sys.exit(app.exec())
