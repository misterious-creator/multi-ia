"""Fenêtre principale et exécution des tâches en arrière-plan."""

import logging
import queue
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import font, messagebox, ttk

from modules.banque import Banque
from modules.chemins import fichier_logo
from modules.gestionnaire import Gestionnaire
from modules.navigateurs import GestionNavigateur
from modules.reglages import Reglages

from .logo import appliquer_logo, preparer_barre_des_taches
from .page_banque import PageBanque
from .page_conversations import PageConversations
from .page_navigateur import PageNavigateur
from .page_nouvelle import PageNouvelle
from .page_verification import PageVerification

journal = logging.getLogger("multi_ia.interface")


class Application(tk.Tk):
    def __init__(self, dossier: Path):
        super().__init__(className="MultiIA")
        self.title("Multi IA")
        self.dossier = Path(dossier)
        self.dossier_historiques = self.dossier / "conversations"
        self.fichier_reglages = self.dossier / "reglages.json"
        self.reglages = Reglages.charger(self.fichier_reglages)
        self.banque = Banque(self.dossier / "banque_ia.json")
        self.navigateur = GestionNavigateur(self.reglages, self.dossier)
        self.gestionnaire = Gestionnaire(self.reglages, self.navigateur,
                                         self.dossier_historiques)
        self._resultats: queue.Queue = queue.Queue()  # Retours des fils d'arrière-plan
        self._fermeture = False

        self._styles()
        self.logo = appliquer_logo(self, fichier_logo())
        if self.logo is not None:  # En-tête avec le logo
            entete = ttk.Frame(self, padding=(12, 6, 12, 0))
            entete.pack(fill="x")
            ttk.Label(entete, image=self.logo).pack(side="left")
            ttk.Label(entete, text="Multi IA", style="Titre.TLabel").pack(
                side="left", padx=10)
        self.onglets = ttk.Notebook(self)
        self.onglets.pack(fill="both", expand=True, padx=8, pady=8)
        self.page_conversations = PageConversations(self.onglets, self)
        self.page_nouvelle = PageNouvelle(self.onglets, self)
        self.page_banque = PageBanque(self.onglets, self)
        self.page_navigateur = PageNavigateur(self.onglets, self)
        self.page_verification = PageVerification(self.onglets, self)
        for page, titre in ((self.page_conversations, "Conversations"),
                            (self.page_nouvelle, "Nouvelle conversation"),
                            (self.page_banque, "Banque d'IA"),
                            (self.page_navigateur, "Comptes et navigateur"),
                            (self.page_verification, "Vérification")):
            self.onglets.add(page, text=f"  {titre}  ")

        largeur = min(1100, self.winfo_screenwidth() - 40)
        hauteur = min(760, self.winfo_screenheight() - 80)
        self.geometry(f"{largeur}x{hauteur}")
        self.minsize(880, 600)
        self.protocol("WM_DELETE_WINDOW", self.quitter)
        self.after(100, self._relever_resultats)
        self.after(200, self._actualiser)
        self.after(300, self.page_verification.lancer)  # Vérification au démarrage
        if self.banque.avertissement:
            self.after(400, lambda: messagebox.showwarning("Banque d'IA",
                                                           self.banque.avertissement))

    def _styles(self) -> None:
        style = ttk.Style(self)
        if sys.platform.startswith("linux"):
            style.theme_use("clam")
        gras = font.nametofont("TkDefaultFont").copy()
        gras.configure(weight="bold")
        self._police_grasse = gras  # Référence conservée
        style.configure("Titre.TLabel", font=gras)
        style.configure("Action.TButton", font=gras)
        style.configure("Probleme.TLabel", foreground="#be123c")
        hauteur = font.nametofont("TkDefaultFont").metrics("linespace") + 8
        style.configure("Treeview", rowheight=hauteur)

    # ----- Tâches en arrière-plan ---------------------------------------------
    def executer(self, travail, succes=None, echec=None) -> None:
        """Exécute travail() dans un fil ; succes(résultat) revient dans l'interface."""

        def courir():
            try:
                resultat = travail()
            except Exception as erreur:
                journal.error("Tâche en échec", exc_info=True)
                message = f"Erreur : {erreur}"
                rappel = echec or (lambda t: messagebox.showerror("Erreur", t))
                self._resultats.put((rappel, message))
            else:
                if succes:
                    self._resultats.put((succes, resultat))

        threading.Thread(target=courir, daemon=True).start()

    def _relever_resultats(self) -> None:
        try:
            while True:
                rappel, valeur = self._resultats.get_nowait()
                rappel(valeur)
                if self._fermeture:
                    return
        except queue.Empty:
            pass
        self.after(100, self._relever_resultats)

    def _actualiser(self) -> None:
        """Met à jour la liste et la conversation affichée."""
        try:
            actives = len(self.gestionnaire.actives())
            self.title(f"Multi IA ({actives} en cours)" if actives else "Multi IA")
            self.page_conversations.rafraichir()
        except Exception:
            journal.error("Actualisation impossible", exc_info=True)
        self.after(700, self._actualiser)

    # ----- Actions partagées --------------------------------------------------
    def montrer_nouvelle(self) -> None:
        self.onglets.select(self.page_nouvelle)

    def montrer_conversation(self, chemin: Path) -> None:
        self.onglets.select(self.page_conversations)
        self.page_conversations.selectionner(chemin)

    def banque_modifiee(self) -> None:
        self.page_banque.remplir()
        self.page_nouvelle.actualiser_banque()
        self.page_navigateur.actualiser_banque()

    def montrer_navigateur(self) -> None:
        self.executer(self.navigateur.afficher)

    def cacher_navigateur(self) -> None:
        self.executer(self.navigateur.masquer,
                      lambda _r: self.page_navigateur.ecrire("Navigateur caché (réduit)."))

    def quitter(self) -> None:
        if self._fermeture:
            return
        if self.gestionnaire.actives() and not messagebox.askyesno(
                "Quitter", "Des conversations sont en cours. Les arrêter et quitter ?"):
            return
        self.title("Multi IA : fermeture...")

        def travail():
            self.gestionnaire.tout_arreter()
            if self.reglages.fermer_navigateur:
                self.navigateur.fermer()

        def terminer(_valeur=None):
            self._fermeture = True
            self.destroy()

        self.executer(travail, terminer, echec=terminer)


def lancer(dossier: Path) -> None:
    if sys.platform == "win32":  # Texte net sur les écrans à forte résolution
        try:
            import ctypes

            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass
    preparer_barre_des_taches()  # Avant la création de la fenêtre
    Application(dossier).mainloop()
