import tkinter as tk
import sqlite3

def trouver_produit(code):
    conn = sqlite3.connect("caisse_automatique.db")
    produit = conn.execute("SELECT * FROM produit WHERE codeEAN = ?", (code,)).fetchone()
    conn.close()
    return produit

def on_scan(event=None):
    code = champ.get().strip()
    if not code:
        return
    produit = trouver_produit(code)
    print(produit if produit else f"Code inconnu : {code}")
    champ.delete(0, tk.END)
    champ.focus_set()

root = tk.Tk()
champ = tk.Entry(root, width=30)
champ.pack(padx=10, pady=10)
champ.bind("<Return>", on_scan)   # le scanner envoie Entrée après chaque code
champ.focus_set()
root.mainloop()