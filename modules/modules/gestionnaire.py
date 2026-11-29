"""Plusieurs conversations en parallèle, chacune dans son propre fil."""

import itertools
import logging
import threading
import time
from pathlib import Path

from config import Parametres

from .banque import Fiche, configurer_participants
from .client_ia import ClientIA
from .controle import Controleur
from .conversation import Conversation
from .erreurs import ArretDemande, ErreurConfiguration
from .historique import Historique
from .navigateurs import GestionNavigateur
from .reglages import Reglages

journal = logging.getLogger("multi_ia.gestionnaire")


class Session:
    """Une conversation lancée depuis le logiciel."""

    def __init__(self, numero: int, historique: Historique, controle: Controleur):
        self.numero = numero
        self.historique = historique
        self.controle = controle
        self.fil: threading.Thread | None = None
        self.motif = ""

    @property
    def active(self) -> bool:
        return self.fil is not None and self.fil.is_alive()

    @property
    def etat(self) -> str:
        if not self.active:
            return "terminée"
        if self.controle.arret.is_set():
            return "arrêt en cours"
        if not self.controle.en_marche.is_set():
            return "problème : en pause" if self.controle.probleme else "en pause"
        return "en cours"


def verifier_tours(tours_min: int, tours_max: int) -> None:
    if tours_min < 0 or tours_max < 0:
        raise ErreurConfiguration("Les nombres de tours ne peuvent pas être négatifs.")
    if tours_max and tours_min > tours_max:
        raise ErreurConfiguration("Le minimum de tours dépasse le maximum.")


class Gestionnaire:
    def __init__(self, reglages: Reglages, navigateur: GestionNavigateur, dossier: Path):
        self.reglages = reglages
        self.navigateur = navigateur
        self.dossier = Path(dossier)  # Dossier des historiques
        self.sessions: list[Session] = []
        self._numeros = itertools.count(1)

    def demarrer(self, fiches: list[Fiche], sujet: str = "", tours_min: int = 0,
                 tours_max: int = 0, fin_par_ia: bool = True,
                 **autres_parametres) -> Session:
        """Crée une conversation (la première fiche ouvre la discussion)."""
        verifier_tours(tours_min, tours_max)
        participants = configurer_participants(fiches)
        parametres = Parametres(
            delai_reponse=self.reglages.delai_reponse,
            delai_entre_messages=self.reglages.delai_entre_messages,
            tours_min=tours_min, tours_max=tours_max, fin_par_ia=fin_par_ia,
            **autres_parametres)
        historique = Historique(
            self.dossier, [config.nom for config, _ in participants], sujet.strip(),
            {"tours_min": tours_min, "tours_max": tours_max, "fin_par_ia": fin_par_ia})
        historique.sauvegarder_conversation()
        session = Session(next(self._numeros), historique, Controleur())
        session.fil = threading.Thread(
            target=self._executer, args=(session, participants, parametres), daemon=True)
        self.sessions.append(session)
        session.fil.start()
        return session

    def _executer(self, session: Session, participants, parametres: Parametres) -> None:
        """Corps du fil : ouvre les fenêtres puis déroule la conversation."""
        onglets = []
        controle = session.controle
        try:
            controle.notifier("Ouverture du navigateur")
            if self.navigateur.lancer() and self.navigateur.doit_masquer:
                self.navigateur.masquer()  # Réduit la fenêtre de démarrage
            clients = []
            for config, lien in participants:
                controle.verifier_arret()
                controle.notifier(f"Ouverture de {config.nom}")
                onglet = self.navigateur.ouvrir_onglet(lien)
                onglets.append(onglet)
                clients.append(ClientIA(config, onglet, parametres, controle))
            session.motif = Conversation(
                clients, session.historique, controle,
                parametres).boucle_principale(session.historique.donnees["sujet"])
        except ArretDemande:
            session.motif = "arrêt demandé par l'utilisateur"
            session.historique.terminer(session.motif)
        except Exception as erreur:
            journal.error("Conversation %d interrompue", session.numero, exc_info=True)
            session.motif = f"erreur : {erreur}"
            session.historique.terminer(session.motif)
        finally:
            # Après une erreur, les fenêtres restent ouvertes pour comprendre
            fermer = (self.reglages.fermer_onglets
                      and not session.motif.startswith("erreur"))
            for onglet in onglets:
                onglet.liberer(fermer)
            controle.notifier("")

    def actives(self) -> list[Session]:
        return [s for s in self.sessions if s.active]

    def tout_arreter(self, delai: float = 15.0) -> None:
        for session in self.actives():
            session.controle.arreter()
        limite = time.monotonic() + delai
        for session in self.sessions:
            if session.fil:
                session.fil.join(max(0.0, limite - time.monotonic()))
