"""Page « Conversations » : en cours (en parallèle) et anciennes."""

from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from modules import historique

from .outils import ouvrir_dossier, tableau, texte_defilant

COULEURS = ("#1d4ed8", "#047857", "#b45309", "#7c3aed", "#be123c", "#0e7490")


def date_courte(iso: str) -> str:
    try:
        return datetime.fromisoformat(iso).strftime("%Y-%m-%d %H:%M")
    except (TypeError, ValueError):
        return "?"


class PageConversations(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, padding=8)
        self.app = app
        self._cache: dict[Path, tuple[float, dict]] = {}  # Évite de relire les fichiers
        self._affiche = None  # Ce qui est actuellement à l'écran

        panneaux = ttk.PanedWindow(self, orient="horizontal")
        panneaux.pack(fill="both", expand=True)

        # ----- Liste à gauche -----
        gauche = ttk.Frame(panneaux)
        panneaux.add(gauche, weight=1)
        cadre, self.liste = tableau(gauche, {
            "date": ("Date", 140), "participants": ("Participants", 140),
            "etat": ("État", 110)}, selectmode="browse")
        self.liste.column("date", minwidth=140)  # La date reste lisible en entier
        cadre.pack(fill="both", expand=True)
        self.liste.bind("<<TreeviewSelect>>", lambda _e: self.rafraichir())
        barre = ttk.Frame(gauche)
        barre.pack(fill="x", pady=(8, 0))
        ttk.Button(barre, text="Nouvelle conversation",
                   command=app.montrer_nouvelle).pack(side="left")
        ttk.Button(barre, text="Importer...", command=self.importer).pack(
            side="left", padx=6)
        ttk.Button(barre, text="Ouvrir le dossier", command=self.ouvrir).pack(side="left")

        # ----- Détail à droite -----
        droite = ttk.Frame(panneaux, padding=(8, 0, 0, 0))
        panneaux.add(droite, weight=2)
        self.titre = ttk.Label(droite, style="Titre.TLabel", wraplength=560,
                               text="Aucune conversation sélectionnée")
        self.titre.pack(anchor="w")
        self.infos = ttk.Label(droite, wraplength=560, justify="left")
        self.infos.pack(anchor="w", pady=(2, 6))

        # Les boutons sont placés avant le texte pour rester visibles
        bas = ttk.Frame(droite)
        bas.pack(side="bottom", fill="x", pady=(6, 0))
        self.consignes = ttk.Checkbutton(bas, text="Afficher les messages du programme",
                                         command=self.rafraichir)
        self.consignes.state(["!alternate"])
        self.consignes.pack(anchor="w")
        rangee1, rangee2, rangee3 = ttk.Frame(bas), ttk.Frame(bas), ttk.Frame(bas)
        for rangee in (rangee1, rangee2, rangee3):  # Tient dans la plus petite fenêtre
            rangee.pack(anchor="w", pady=(4, 0))
        self.boutons = {}
        for rangee, cle, libelle, action in (
                (rangee1, "pause", "Pause", lambda s: s.controle.pause()),
                (rangee1, "reprendre", "Reprendre", lambda s: s.controle.reprendre()),
                (rangee1, "arreter", "Arrêter", lambda s: s.controle.arreter()),
                (rangee2, "finir", "Finir après la réponse",
                 lambda s: s.controle.finir_apres_reponse())):
            bouton = ttk.Button(rangee, text=libelle,
                                command=lambda a=action: self._commander(a))
            bouton.pack(side="left", padx=(0, 6))
            self.boutons[cle] = bouton
        ttk.Button(rangee3, text="Montrer le navigateur",
                   command=app.montrer_navigateur).pack(side="left", padx=(0, 6))
        ttk.Button(rangee3, text="Cacher le navigateur",
                   command=app.cacher_navigateur).pack(side="left", padx=(0, 6))
        self.boutons["supprimer"] = ttk.Button(rangee2, text="Supprimer",
                                               command=self.supprimer)
        self.boutons["supprimer"].pack(side="left")
        self.probleme = ttk.Label(droite, style="Probleme.TLabel", wraplength=560,
                                  justify="left")
        self.probleme.pack(side="bottom", anchor="w", fill="x")

        cadre, self.texte = texte_defilant(droite, state="disabled", height=10, width=50)
        cadre.pack(fill="both", expand=True)
        self.texte.tag_configure("entete", font="TkHeadingFont", spacing1=10)
        self.texte.tag_configure("programme", foreground="#6b7280")
        for i, couleur in enumerate(COULEURS):
            self.texte.tag_configure(f"ia{i}", foreground=couleur)
        droite.bind("<Configure>", self._ajuster_largeur)

    def _ajuster_largeur(self, evenement) -> None:
        for etiquette in (self.titre, self.infos, self.probleme):
            etiquette.configure(wraplength=max(200, evenement.width - 20))

    # ----- Données ---------------------------------------------------------------
    def _donnees(self, chemin: Path) -> dict | None:
        try:
            date = chemin.stat().st_mtime_ns
        except OSError:
            return None
        if chemin not in self._cache or self._cache[chemin][0] != date:
            donnees = historique.lire(chemin)
            if donnees is None:
                return None
            self._cache[chemin] = (date, donnees)
        return self._cache[chemin][1]

    def _session(self, chemin: str):
        return next((s for s in self.app.gestionnaire.sessions
                     if str(s.historique.chemin) == chemin), None)

    def _etat(self, chemin: Path, donnees: dict) -> str:
        session = self._session(str(chemin))
        if session and session.active:
            return session.etat
        if not donnees.get("fin"):
            return "interrompue"
        motif = str(donnees.get("motif_fin", ""))
        return "erreur" if motif.startswith("erreur") else "terminée"

    def selectionner(self, chemin: Path) -> None:
        self.rafraichir()
        if self.liste.exists(str(chemin)):
            self.liste.selection_set(str(chemin))
            self.liste.see(str(chemin))

    # ----- Affichage (appelé régulièrement) -----------------------------------
    def rafraichir(self) -> None:
        presents = []
        for position, chemin in enumerate(historique.lister(self.app.dossier_historiques)):
            donnees = self._donnees(chemin)
            if donnees is None:
                continue
            identifiant = str(chemin)
            presents.append(identifiant)
            valeurs = (date_courte(donnees.get("debut")),
                       ", ".join(map(str, donnees.get("participants", []))),
                       self._etat(chemin, donnees))
            if not self.liste.exists(identifiant):
                self.liste.insert("", position, iid=identifiant, values=valeurs)
            elif tuple(self.liste.item(identifiant, "values")) != valeurs:
                self.liste.item(identifiant, values=valeurs)
        for identifiant in set(self.liste.get_children()) - set(presents):
            self.liste.delete(identifiant)
        self._afficher_detail()

    def _afficher_detail(self) -> None:
        selection = self.liste.selection()
        session = self._session(selection[0]) if selection else None
        active = bool(session and session.active)
        for cle in ("pause", "reprendre", "finir", "arreter"):
            possible = active
            if cle == "pause":
                possible = active and session.controle.en_marche.is_set()
            if cle == "reprendre":
                possible = active and not session.controle.en_marche.is_set()
            self.boutons[cle].state(["!disabled" if possible else "disabled"])
        self.boutons["supprimer"].state(
            ["!disabled" if selection and not active else "disabled"])
        if not selection:
            if self._affiche is not None:
                self._affiche = None
                self.titre.configure(text="Aucune conversation sélectionnée")
                self.infos.configure(text="")
                self.probleme.configure(text="")
                self._ecrire([], [])
            return

        donnees = self._donnees(Path(selection[0]))
        if donnees is None:
            return
        participants = list(map(str, donnees.get("participants", [])))
        options = donnees.get("options") or {}
        details = [f"Début : {date_courte(donnees.get('debut'))}"]
        if options:
            details.append(
                f"Tours : minimum {options.get('tours_min') or 'aucun'}, maximum "
                f"{options.get('tours_max') or 'illimité'}. Fin par les IA : "
                f"{'oui' if options.get('fin_par_ia') else 'non'}")
        if active:
            details.append(f"État : {session.etat}. {session.controle.activite}")
        else:
            details.append(f"Fin : {donnees.get('motif_fin') or 'conversation interrompue'}")
        self.titre.configure(text=donnees.get("sujet") or "Discussion libre")
        self.infos.configure(text=", ".join(participants) + "\n" + "\n".join(details))
        self.probleme.configure(text=session.controle.probleme if active else "")

        tout = self.consignes.instate(["selected"])
        messages = [m for m in donnees["messages"] if tout or m.get("type") == "reponse"]
        signature = (selection[0], len(messages), tout)
        if signature != self._affiche:
            nouvelle = not self._affiche or self._affiche[0] != selection[0]
            self._affiche = signature
            self._ecrire(messages, participants, nouvelle)

    def _ecrire(self, messages: list, participants: list, au_debut: bool = False) -> None:
        position = self.texte.yview()
        suivait = position[1] >= 0.999 and not au_debut
        self.texte.configure(state="normal")
        self.texte.delete("1.0", "end")
        for m in messages:
            auteur = m.get("de", "?")
            style = (f"ia{participants.index(auteur) % len(COULEURS)}"
                     if auteur in participants else "programme")
            tour = f"Tour {m['tour']}" if m.get("tour") else "Préparation"
            titre = f"{auteur}  ·  {tour}"
            if auteur not in participants:
                titre = f"{auteur} pour {m.get('vers', '?')}  ·  {tour}"
            if m.get("fin_conversation"):
                titre += "  ·  souhaite terminer"
            self.texte.insert("end", titre + "\n", ("entete", style))
            corps = ("programme",) if auteur not in participants else ()
            self.texte.insert("end", f"{m.get('contenu', '')}\n", corps)
        self.texte.configure(state="disabled")
        if au_debut:
            self.texte.yview_moveto(0)
        elif suivait:
            self.texte.see("end")
        else:
            self.texte.yview_moveto(position[0])

    # ----- Actions ---------------------------------------------------------------
    def _commander(self, action) -> None:
        selection = self.liste.selection()
        session = self._session(selection[0]) if selection else None
        if session and session.active:
            action(session)
            self.rafraichir()

    def supprimer(self) -> None:
        selection = self.liste.selection()
        if selection and messagebox.askyesno(
                "Supprimer", "Supprimer définitivement cette conversation ?"):
            try:
                Path(selection[0]).unlink()
            except OSError as erreur:
                messagebox.showerror("Suppression impossible", str(erreur))
            self.rafraichir()

    def importer(self) -> None:
        dossier = filedialog.askdirectory(
            title="Choisissez l'ancien dossier « conversations »")
        if dossier:
            try:
                nombre = historique.importer(Path(dossier), self.app.dossier_historiques)
                messagebox.showinfo("Importation", f"{nombre} conversation(s) importée(s).")
            except OSError as erreur:
                messagebox.showerror("Importation impossible", str(erreur))
            self.rafraichir()

    def ouvrir(self) -> None:
        try:
            self.app.dossier_historiques.mkdir(parents=True, exist_ok=True)
            ouvrir_dossier(self.app.dossier_historiques)
        except OSError:
            messagebox.showinfo("Dossier", str(self.app.dossier_historiques))
