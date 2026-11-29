"""Page « Nouvelle conversation » : sujet, participants et durée."""

import tkinter as tk
from tkinter import messagebox, ttk

from modules.erreurs import ErreurMultiIA

from .outils import liste_defilante


class PageNouvelle(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, padding=12)
        self.app = app
        self.columnconfigure(0, weight=1)
        self.rowconfigure(3, weight=1)

        ttk.Label(self, text="Sujet (laisser vide pour une discussion libre)",
                  style="Titre.TLabel").grid(row=0, column=0, sticky="w")
        self.sujet = tk.Text(self, height=3, width=40, wrap="word", relief="solid",
                             borderwidth=1, padx=6, pady=4, font="TkDefaultFont")
        self.sujet.grid(row=1, column=0, sticky="ew", pady=(4, 12))

        ttk.Label(self, text="Quelles IA participent ?",
                  style="Titre.TLabel").grid(row=2, column=0, sticky="w")
        choix = ttk.Frame(self)
        choix.grid(row=3, column=0, sticky="nsew", pady=(4, 12))
        choix.columnconfigure((0, 2), weight=1)
        choix.rowconfigure(1, weight=1)
        ttk.Label(choix, text="Dans la banque").grid(row=0, column=0, sticky="w")
        ttk.Label(choix, text="Participants (dans l'ordre de parole)").grid(
            row=0, column=2, sticky="w")
        cadre, self.disponibles = liste_defilante(choix, height=6, selectmode="extended")
        cadre.grid(row=1, column=0, sticky="nsew")
        cadre, self.choisis = liste_defilante(choix, height=6)
        cadre.grid(row=1, column=2, sticky="nsew")
        milieu = ttk.Frame(choix)
        milieu.grid(row=1, column=1, padx=10)
        for libelle, action in (("Ajouter >", self.ajouter), ("< Retirer", self.retirer),
                                ("Monter", lambda: self.deplacer(-1)),
                                ("Descendre", lambda: self.deplacer(1))):
            ttk.Button(milieu, text=libelle, command=action).pack(fill="x", pady=2)
        self.disponibles.bind("<Double-Button-1>", lambda _e: self.ajouter())
        self.choisis.bind("<Double-Button-1>", lambda _e: self.retirer())

        duree = ttk.LabelFrame(self, text="Durée (1 tour = une réponse de chaque IA)",
                               padding=10)
        duree.grid(row=4, column=0, sticky="ew")
        self.minimum, self.maximum = tk.StringVar(value="0"), tk.StringVar(value="0")
        self.fin_par_ia = tk.BooleanVar(value=True)
        for colonne, (libelle, variable) in enumerate((
                ("Minimum de tours (0 = aucun)", self.minimum),
                ("Maximum de tours (0 = illimité)", self.maximum))):
            ttk.Label(duree, text=libelle).grid(row=0, column=colonne * 2, sticky="w")
            ttk.Spinbox(duree, from_=0, to=9999, width=6, textvariable=variable).grid(
                row=0, column=colonne * 2 + 1, padx=(6, 24))
        ttk.Checkbutton(
            duree, variable=self.fin_par_ia,
            text="Les IA peuvent arrêter : toutes doivent écrire <fin_conversation>"
        ).grid(row=1, column=0, columnspan=4, sticky="w", pady=(8, 0))

        ttk.Button(self, text="Démarrer la conversation", command=self.demarrer,
                   style="Action.TButton").grid(row=5, column=0, sticky="e", pady=(14, 0))
        noms = [f.nom for f in app.banque.fiches]
        proposes = [n for n in ("ChatGPT", "Gemini") if n in noms]
        for nom in proposes if len(proposes) == 2 else noms[:2]:
            self.choisis.insert("end", nom)
        self.actualiser_banque()

    def actualiser_banque(self) -> None:
        noms = [f.nom for f in self.app.banque.fiches]
        gardes = [n for n in self.choisis.get(0, "end") if n in noms]
        self.choisis.delete(0, "end")
        self.disponibles.delete(0, "end")
        for nom in gardes:
            self.choisis.insert("end", nom)
        for nom in noms:
            if nom not in gardes:
                self.disponibles.insert("end", nom)

    def ajouter(self) -> None:
        for nom in [self.disponibles.get(i) for i in self.disponibles.curselection()]:
            self.choisis.insert("end", nom)
        self.actualiser_banque()

    def retirer(self) -> None:
        for i in reversed(self.choisis.curselection()):
            self.choisis.delete(i)
        self.actualiser_banque()

    def deplacer(self, sens: int) -> None:
        selection = self.choisis.curselection()
        if not selection:
            return
        ancien = selection[0]
        nouveau = ancien + sens
        if 0 <= nouveau < self.choisis.size():
            nom = self.choisis.get(ancien)
            self.choisis.delete(ancien)
            self.choisis.insert(nouveau, nom)
            self.choisis.selection_set(nouveau)

    def demarrer(self) -> None:
        try:
            tours_min = int(self.minimum.get().strip() or 0)
            tours_max = int(self.maximum.get().strip() or 0)
        except ValueError:
            messagebox.showerror("Durée", "Les tours doivent être des nombres entiers.")
            return
        fiches = [self.app.banque.trouver(n) for n in self.choisis.get(0, "end")]
        try:
            session = self.app.gestionnaire.demarrer(
                fiches, self.sujet.get("1.0", "end").strip(), tours_min, tours_max,
                self.fin_par_ia.get())
        except (ErreurMultiIA, OSError) as erreur:
            messagebox.showerror("Impossible de démarrer", str(erreur))
            return
        self.sujet.delete("1.0", "end")
        self.app.montrer_conversation(session.historique.chemin)
