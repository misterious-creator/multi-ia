"""Petits éléments communs aux pages de l'interface."""

import os
import subprocess
import sys
import tkinter as tk
from tkinter import ttk

from modules.navigateurs import environnement_externe


def texte_defilant(parent, **options) -> tuple[ttk.Frame, tk.Text]:
    """Zone de texte avec barre de défilement."""
    cadre = ttk.Frame(parent)
    options.setdefault("font", "TkDefaultFont")
    texte = tk.Text(cadre, wrap="word", relief="solid", borderwidth=1,
                    padx=8, pady=6, **options)
    barre = ttk.Scrollbar(cadre, orient="vertical", command=texte.yview)
    texte.configure(yscrollcommand=barre.set)
    barre.pack(side="right", fill="y")
    texte.pack(side="left", fill="both", expand=True)
    return cadre, texte


def liste_defilante(parent, **options) -> tuple[ttk.Frame, tk.Listbox]:
    """Liste à choisir avec barre de défilement."""
    cadre = ttk.Frame(parent)
    liste = tk.Listbox(cadre, exportselection=False, activestyle="none", **options)
    barre = ttk.Scrollbar(cadre, orient="vertical", command=liste.yview)
    liste.configure(yscrollcommand=barre.set)
    barre.pack(side="right", fill="y")
    liste.pack(side="left", fill="both", expand=True)
    return cadre, liste


def remplacer_texte(texte: tk.Text, contenu: str) -> None:
    """Remplace le contenu d'une zone en lecture seule."""
    texte.configure(state="normal")
    texte.delete("1.0", "end")
    texte.insert("end", contenu)
    texte.configure(state="disabled")


def tableau(parent, colonnes: dict[str, tuple[str, int]], **options):
    """Tableau (Treeview) avec barre de défilement. colonnes = {id: (titre, largeur)}"""
    cadre = ttk.Frame(parent)
    arbre = ttk.Treeview(cadre, columns=list(colonnes), show="headings", **options)
    for cle, (titre, largeur) in colonnes.items():
        arbre.heading(cle, text=titre, anchor="w")
        arbre.column(cle, width=largeur, minwidth=50, anchor="w")
    barre = ttk.Scrollbar(cadre, orient="vertical", command=arbre.yview)
    arbre.configure(yscrollcommand=barre.set)
    barre.pack(side="right", fill="y")
    arbre.pack(side="left", fill="both", expand=True)
    return cadre, arbre


def ouvrir_dossier(chemin) -> None:
    """Ouvre un dossier dans l'explorateur de fichiers du système."""
    if sys.platform == "win32":
        os.startfile(chemin)  # type: ignore[attr-defined]
    else:
        commande = "open" if sys.platform == "darwin" else "xdg-open"
        subprocess.Popen([commande, str(chemin)], env=environnement_externe())
