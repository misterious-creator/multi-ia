"""Page « Vérification » : état du système et des éléments nécessaires."""

from tkinter import ttk

from modules.verification import ERREUR, verifier

from .outils import remplacer_texte, tableau, texte_defilant


class PageVerification(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, padding=12)
        self.app = app
        barre = ttk.Frame(self)
        barre.pack(fill="x", pady=(0, 8))
        ttk.Button(barre, text="Vérifier le système", style="Action.TButton",
                   command=self.lancer).pack(side="left")
        ttk.Button(barre, text="Vérifier aussi le pilote (ouvre le navigateur)",
                   command=lambda: self.lancer(True)).pack(side="left", padx=6)
        self.resume = ttk.Label(barre)
        self.resume.pack(side="left", padx=10)

        bas, self.detail = texte_defilant(self, height=5, width=40, state="disabled")
        bas.pack(side="bottom", fill="x", pady=(8, 0))
        cadre, self.liste = tableau(self, {
            "element": ("Élément", 220), "etat": ("État", 90), "detail": ("Détail", 560)},
            selectmode="browse")
        cadre.pack(fill="both", expand=True)
        self.liste.tag_configure("OK", foreground="#047857")
        self.liste.tag_configure("Attention", foreground="#b45309")
        self.liste.tag_configure("Erreur", foreground="#be123c")
        self.liste.bind("<<TreeviewSelect>>", self._detailler)
        self._details: dict[str, str] = {}

    def lancer(self, pilote: bool = False) -> None:
        self.resume.configure(text="Vérification en cours...")
        self.app.executer(
            lambda: verifier(self.app.navigateur, self.app.banque, self.app.dossier,
                             pilote),
            self.afficher, echec=lambda t: self.resume.configure(text=t))

    def afficher(self, resultats: list) -> None:
        self.liste.delete(*self.liste.get_children())
        self._details = {}
        for nom, etat, detail in resultats:
            ligne = self.liste.insert("", "end", tags=(etat,),
                                      values=(nom, etat, detail.replace("\n", "  ")))
            self._details[ligne] = f"{nom} ({etat})\n{detail}"
        erreurs = sum(etat == ERREUR for _, etat, _ in resultats)
        self.resume.configure(
            text=f"{erreurs} erreur(s) à corriger" if erreurs else "Aucune erreur bloquante")

    def _detailler(self, _evenement=None) -> None:
        selection = self.liste.selection()
        if selection:
            remplacer_texte(self.detail, self._details.get(selection[0], ""))
