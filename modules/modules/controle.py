"""Contrôle d'une conversation : pause, reprise, arrêt (boutons de l'interface)."""

import logging
import threading
import time

from .erreurs import ArretDemande

journal = logging.getLogger("multi_ia.controle")


class Controleur:
    """Partagé entre l'interface et le fil d'exécution d'une conversation."""

    def __init__(self) -> None:
        self.arret = threading.Event()         # Arrêt immédiat
        self.fin_demandee = threading.Event()  # Arrêt après la réponse en cours
        self.en_marche = threading.Event()     # Effacé = conversation en pause
        self.en_marche.set()
        self.activite = ""     # Dernière information à afficher
        self.probleme = ""     # Consigne à afficher quand une erreur met en pause

    # ----- Commandes de l'interface -------------------------------------------
    def pause(self) -> None:
        self.en_marche.clear()

    def reprendre(self) -> None:
        self.probleme = ""
        self.en_marche.set()

    def arreter(self) -> None:
        self.arret.set()

    def finir_apres_reponse(self) -> None:
        self.fin_demandee.set()

    # ----- Utilisé par le moteur ----------------------------------------------
    def notifier(self, texte: str) -> None:
        self.activite = texte

    def verifier_arret(self) -> None:
        if self.arret.is_set():
            raise ArretDemande

    def attendre(self, secondes: float) -> None:
        """Remplace time.sleep() : réagit immédiatement à un arrêt."""
        limite = time.monotonic() + secondes
        while True:
            self.verifier_arret()
            reste = limite - time.monotonic()
            if reste <= 0:
                return
            time.sleep(min(reste, 0.1))

    def point_de_controle(self) -> None:
        """Bloque tant que la conversation est en pause."""
        self.verifier_arret()
        while not self.en_marche.is_set():
            if self.fin_demandee.is_set():
                raise ArretDemande
            self.attendre(0.2)

    def pause_sur_erreur(self, consigne: str) -> None:
        """Met en pause après un problème et attend la décision de l'utilisateur."""
        self.probleme = consigne
        self.en_marche.clear()
        self.point_de_controle()
