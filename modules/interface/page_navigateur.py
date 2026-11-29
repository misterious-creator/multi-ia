"""Page « Comptes et navigateur » : connexion aux comptes et réglages."""

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from config import Parametres
from modules.banque import construire_config
from modules.client_ia import ClientIA
from modules.controle import Controleur
from modules.erreurs import ErreurMultiIA
from modules.navigateurs import COMPATIBLES, installes

from .outils import liste_defilante, remplacer_texte, texte_defilant

AUTO = "Automatique (navigateur par défaut)"


class PageNavigateur(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, padding=12)
        self.app = app
        self.columnconfigure(0, weight=1)
        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)

        # ----- Comptes -----
        comptes = ttk.LabelFrame(self, text="1. Connexion à vos comptes", padding=10)
        comptes.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        ttk.Label(comptes, wraplength=380, justify="left", text=(
            "Choisissez des IA, ouvrez-les, connectez-vous dans le navigateur, puis "
            "cachez-le. Le logiciel utilise un profil séparé : les connexions y restent "
            "enregistrées.")).pack(anchor="w")
        cadre, self.liste = liste_defilante(comptes, selectmode="multiple", height=5)
        cadre.pack(fill="x", pady=8)
        for libelle, action in (
                ("Ouvrir le navigateur pour me connecter", self.ouvrir),
                ("J'ai terminé : cacher le navigateur", app.cacher_navigateur),
                ("Montrer le navigateur", app.montrer_navigateur),
                ("Vérifier les connexions", self.verifier),
                ("Diagnostic des sélecteurs", self.diagnostiquer),
                ("Fermer le navigateur", self.fermer)):
            ttk.Button(comptes, text=libelle, command=action).pack(fill="x", pady=1)
        cadre, self.sortie = texte_defilant(comptes, height=5, width=40, state="disabled")
        cadre.pack(fill="both", expand=True, pady=(8, 0))

        # ----- Réglages -----
        zone = ttk.LabelFrame(self, text="2. Réglages", padding=10)
        zone.grid(row=0, column=1, sticky="nsew")
        zone.columnconfigure(0, weight=1)
        r = app.reglages
        self.presents = installes()
        noms = [AUTO] + [COMPATIBLES[c][0] for c in self.presents]
        actuel = COMPATIBLES[r.navigateur][0] if r.navigateur in COMPATIBLES else AUTO
        self.navigateur = tk.StringVar(value=actuel)
        self.chemin = tk.StringVar(value=r.chemin_navigateur)
        self.pilote = tk.StringVar(value=r.chemin_pilote)
        self.port = tk.StringVar(value=str(r.port))
        self.delai_reponse = tk.StringVar(value=str(r.delai_reponse))
        self.delai_messages = tk.StringVar(value=str(r.delai_entre_messages))
        self.cases = {
            "masquer": tk.BooleanVar(value=r.masquer),
            "fermer_onglets": tk.BooleanVar(value=r.fermer_onglets),
            "fermer_navigateur": tk.BooleanVar(value=r.fermer_navigateur),
        }
        ligne = 0

        def etiquette(texte):
            nonlocal ligne
            ttk.Label(zone, text=texte).grid(row=ligne, column=0, columnspan=2,
                                             sticky="w", pady=(4, 0))
            ligne += 1

        etiquette("Navigateur")
        ttk.Combobox(zone, textvariable=self.navigateur, values=noms,
                     state="readonly").grid(row=ligne, column=0, columnspan=2, sticky="ew")
        ligne += 1
        for texte, variable in (("Chemin d'un autre navigateur (facultatif)", self.chemin),
                                ("Chemin du pilote Selenium (facultatif)", self.pilote)):
            etiquette(texte)
            ttk.Entry(zone, textvariable=variable).grid(row=ligne, column=0, sticky="ew")
            ttk.Button(zone, text="...", width=3,
                       command=lambda v=variable: self._parcourir(v)).grid(
                row=ligne, column=1, padx=(4, 0))
            ligne += 1
        for texte, variable in (("Port de débogage", self.port),
                                ("Attente maximale d'une réponse (s)", self.delai_reponse),
                                ("Pause entre deux messages (s)", self.delai_messages)):
            ttk.Label(zone, text=texte).grid(row=ligne, column=0, sticky="w", pady=2)
            ttk.Entry(zone, textvariable=variable, width=7).grid(row=ligne, column=1)
            ligne += 1
        for cle, texte in (
                ("masquer", "Cacher (réduire) le navigateur pendant les conversations"),
                ("fermer_onglets", "Fermer les fenêtres d'une conversation terminée"),
                ("fermer_navigateur", "Fermer le navigateur en quittant le logiciel")):
            ttk.Checkbutton(zone, text=texte, variable=self.cases[cle]).grid(
                row=ligne, column=0, columnspan=2, sticky="w", pady=2)
            ligne += 1
        ttk.Button(zone, text="Enregistrer les réglages", command=self.enregistrer,
                   style="Action.TButton").grid(row=ligne, column=0, columnspan=2,
                                                sticky="e", pady=(10, 0))
        self.actualiser_banque()

    # ----- Comptes ---------------------------------------------------------------
    def actualiser_banque(self) -> None:
        choisis = {self.liste.get(i) for i in self.liste.curselection()}
        premier = self.liste.size() == 0
        self.liste.delete(0, "end")
        for i, fiche in enumerate(self.app.banque.fiches):
            self.liste.insert("end", fiche.nom)
            if fiche.nom in choisis or (premier and i < 2):
                self.liste.selection_set(i)

    def _participants(self) -> list:
        fiches = [self.app.banque.trouver(self.liste.get(i))
                  for i in self.liste.curselection()]
        if not fiches:
            raise ErreurMultiIA("Sélectionnez au moins une IA dans la liste.")
        return [(construire_config(f), f.lien) for f in fiches]

    def ecrire(self, texte: str) -> None:
        remplacer_texte(self.sortie, texte)

    def _lancer(self, fonction, attente: str) -> None:
        try:
            participants = self._participants()
        except ErreurMultiIA as erreur:
            messagebox.showinfo("Comptes", str(erreur))
            return
        self.ecrire(attente)
        self.app.executer(lambda: fonction(participants), self.ecrire,
                          echec=self.ecrire)

    def ouvrir(self) -> None:
        def travail(participants):
            self.app.navigateur.ouvrir_comptes(participants)
            return ("Navigateur ouvert. Connectez-vous à chaque compte, puis cliquez sur "
                    "« J'ai terminé : cacher le navigateur ».")

        self._lancer(travail, "Ouverture du navigateur...")

    def verifier(self) -> None:
        def travail(participants):
            parametres, controle = Parametres(), Controleur()
            trouves = self.app.navigateur.examiner(
                participants, lambda onglet, config: ClientIA(
                    config, onglet, parametres, controle).saisie_disponible())
            etats = {True: "zone d'écriture disponible",
                     False: "zone d'écriture introuvable (connexion ou sélecteur ?)",
                     None: "aucune fenêtre ouverte sur ce site"}
            lignes = [f"{c.nom} : {etats[trouves.get(c.nom)]}" for c, _ in participants]
            return "\n".join(lignes) + ("\n\nRemarque : certains sites laissent écrire "
                                        "sans compte ; vérifiez que vous êtes connecté.")

        self._lancer(travail, "Vérification...")

    def diagnostiquer(self) -> None:
        def travail(participants):
            parametres, controle = Parametres(), Controleur()
            trouves = self.app.navigateur.examiner(
                participants, lambda onglet, config: ClientIA(
                    config, onglet, parametres, controle).diagnostiquer())
            return "\n\n".join(trouves.values()) or "Aucune fenêtre ouverte sur ces sites."

        self._lancer(travail, "Diagnostic...")

    def fermer(self) -> None:
        if self.app.gestionnaire.actives() and not messagebox.askyesno(
                "Fermer", "Des conversations sont en cours : les arrêter ?"):
            return

        def travail():
            self.app.gestionnaire.tout_arreter()
            self.app.navigateur.fermer()
            return "Navigateur fermé."

        self.app.executer(travail, self.ecrire, echec=self.ecrire)

    # ----- Réglages --------------------------------------------------------------
    def _parcourir(self, variable) -> None:
        chemin = filedialog.askopenfilename()
        if chemin:
            variable.set(chemin)

    def enregistrer(self) -> None:
        r = self.app.reglages
        try:
            port = int(self.port.get())
            reponse, pause = int(self.delai_reponse.get()), int(self.delai_messages.get())
            if not (1024 <= port <= 65535 and reponse >= 30 and pause >= 0):
                raise ValueError
        except ValueError:
            messagebox.showerror(
                "Réglages", "Port : 1024 à 65535. Attente : 30 s ou plus. Pause : 0 ou plus.")
            return
        cle = next((c for c in COMPATIBLES
                    if COMPATIBLES[c][0] == self.navigateur.get()), "auto")
        nouveaux = {"navigateur": cle, "chemin_navigateur": self.chemin.get().strip(),
                    "port": port}
        change = any(getattr(r, k) != v for k, v in nouveaux.items())
        if change and self.app.gestionnaire.actives():
            messagebox.showerror(
                "Réglages", "Arrêtez les conversations avant de changer de navigateur.")
            return

        # Les variables Tk sont lues ici, dans le fil de l'interface
        nouveaux_simples = {"chemin_pilote": self.pilote.get().strip(),
                            "delai_reponse": reponse, "delai_entre_messages": pause}
        nouveaux_simples.update({nom: v.get() for nom, v in self.cases.items()})

        def appliquer():
            if change:  # L'ancien navigateur est fermé avant de changer
                self.app.navigateur.fermer()
            for nom, valeur in {**nouveaux, **nouveaux_simples}.items():
                setattr(r, nom, valeur)
            r.enregistrer(self.app.fichier_reglages)
            return "Réglages enregistrés."

        self.app.executer(appliquer, self.ecrire, echec=self.ecrire)
