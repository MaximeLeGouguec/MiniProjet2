import sqlite3

DB_PATH = "caisse_automatique.db"


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_db()
    cur = conn.cursor()

    # Table Produit
    cur.execute("""
        CREATE TABLE IF NOT EXISTS produit (
            id_produit INTEGER PRIMARY KEY AUTOINCREMENT,
            codeEAN TEXT UNIQUE NOT NULL,
            libelle TEXT NOT NULL,
            prix REAL NOT NULL,
            masseTheorique REAL NOT NULL
        )
    """)

    # Table Ticket
    cur.execute("""
        CREATE TABLE IF NOT EXISTS Ticket (
            id_Ticket INTEGER PRIMARY KEY AUTOINCREMENT,
            dateTicket TEXT NOT NULL,
            montantTotal REAL NOT NULL
        )
    """)

    # Table LigneTicket
    cur.execute("""
        CREATE TABLE IF NOT EXISTS LigneTicket (
            id_LigneTicket INTEGER PRIMARY KEY AUTOINCREMENT,
            quantite REAL NOT NULL,
            poidsMesure REAL NOT NULL,
            id_produit INTEGER NOT NULL,
            id_Ticket INTEGER NOT NULL,
            FOREIGN KEY (id_produit) REFERENCES produit(id_produit),
            FOREIGN KEY (id_Ticket) REFERENCES Ticket(id_Ticket)
        )
    """)

    # Table Anomalie
    cur.execute("""
        CREATE TABLE IF NOT EXISTS Anomalie (
            id_Anomalie INTEGER PRIMARY KEY AUTOINCREMENT,
            dateAnomalie TEXT NOT NULL,
            description TEXT NOT NULL,
            poidsAttendu REAL NOT NULL,
            poidsMesure REAL NOT NULL,
            id_LigneTicket INTEGER NOT NULL,
            FOREIGN KEY (id_LigneTicket) REFERENCES LigneTicket(id_LigneTicket)
        )
    """)

    conn.commit()
    conn.close()

    print("Base de données créée avec succès !")


# Exécution de l'initialisation
if __name__ == "__main__":
    init_db()
