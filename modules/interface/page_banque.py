"""Page « Banque d'IA » : ajouter, modifier et supprimer des services."""

import tkinter as tk
from tkinter import messagebox, ttk

from modules.banque import Fiche
from modules.erreurs import ErreurMultiIA

from .outils import tableau

CHAMPS = (
    ("nom", "Nom"), ("lien", "Lien (https://...)"),
    ("saisie", "Sélecteur de la zone d'écriture"), ("envoi", "Sélecteur du bouton Envoyer"),
    ("stop", "Sélecteur du bouton Arrêter"), ("reponse", "Sélecteur des réponses"),
)


class PageBanque(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, padding=12)
        self.app = app
        self.ancien_nom: str | None = None
        self.columnconfigure(0, weight=1)
        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)

        cadre, self.liste = tableau(self, {"nom": ("Nom", 110), "lien": ("Lien", 260)},
                                    selectmode="browse")
        cadre.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        self.liste.bind("<<TreeviewSelect>>", self._choisir)

        fiche = ttk.Frame(self)
        fiche.grid(row=0, column=1, sticky="nsew")
        fiche.columnconfigure(0, weight=1)
        self.variables = {}
        ligne = 0
        for cle, libelle in CHAMPS:
            if cle == "saisie":
                ttk.Label(fiche, text="Réglages avancés (facultatifs, à remplir seulement "
                                      "si un site ne fonctionne pas)", wraplength=380,
                          style="Titre.TLabel").grid(row=ligne, column=0, sticky="w",
                                                     pady=(14, 4))
                ligne += 1
            ttk.Label(fiche, text=libelle).grid(row=ligne, column=0, sticky="w")
            self.variables[cle] = tk.StringVar()
            ttk.Entry(fiche, textvariable=self.variables[cle], width=40).grid(
                row=ligne + 1, column=0, sticky="ew", pady=(0, 6))
            ligne += 2
        barre = ttk.Frame(fiche)
        barre.grid(row=ligne, column=0, sticky="w", pady=(8, 0))
        ttk.Button(barre, text="Nouvelle IA", command=self.nouvelle).pack(side="left")
        ttk.Button(barre, text="Enregistrer", command=self.enregistrer,
                   style="Action.TButton").pack(side="left", padx=6)
        ttk.Button(barre, text="Supprimer", command=self.supprimer).pack(side="left")
        self.remplir()

    def remplir(self) -> None:
        self.liste.delete(*self.liste.get_children())
        for fiche in self.app.banque.fiches:
            self.liste.insert("", "end", iid=fiche.nom, values=(fiche.nom, fiche.lien))

    def _choisir(self, _evenement=None) -> None:
        selection = self.liste.selection()
        fiche = self.app.banque.trouver(selection[0]) if selection else None
        if fiche:
            self.ancien_nom = fiche.nom
            for cle, variable in self.variables.items():
                variable.set(getattr(fiche, cle))

    def nouvelle(self) -> None:
        self.ancien_nom = None
        self.liste.selection_set(())
        for variable in self.variables.values():
            variable.set("")

    def enregistrer(self) -> None:
        fiche = Fiche(**{cle: v.get().strip() for cle, v in self.variables.items()})
        try:
            self.app.banque.sauvegarder_fiche(fiche, self.ancien_nom)
        except (ErreurMultiIA, OSError) as erreur:
            messagebox.showerror("Fiche incomplète", str(erreur))
            return
        self.ancien_nom = fiche.nom
        self.app.banque_modifiee()
        self.liste.selection_set(fiche.nom)

    def supprimer(self) -> None:
        if self.ancien_nom and messagebox.askyesno(
                "Supprimer", f"Retirer « {self.ancien_nom} » de la banque ?"):
            try:
                self.app.banque.supprimer(self.ancien_nom)
            except OSError as erreur:
                messagebox.showerror("Suppression impossible", str(erreur))
            self.nouvelle()
            self.app.banque_modifiee()
