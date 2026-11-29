"""Contrôle par l'utilisateur : pause, reprise, arrêt (clavier et Ctrl+C)."""

import os
import signal
import sys
import threading
import time

from .erreurs import ArretDemande, ErreurDuo


def _afficher(texte: str) -> None:
    """Affichage utilisable même depuis un gestionnaire de signal."""
    try:
        os.write(sys.__stderr__.fileno(), f"\n>>> {texte}\n".encode("utf-8", "replace"))
    except (OSError, AttributeError, ValueError):
        pass


class Controleur:
    """Partage entre les modules les demandes de l'utilisateur."""

    def __init__(self) -> None:
        self.arret = threading.Event()         # Arrêt immédiat (Ctrl+C)
        self.fin_demandee = threading.Event()  # Arrêt après la réponse en cours (Q)
        self.en_marche = threading.Event()     # Effacé = conversation en pause
        self.en_marche.set()
        self.clavier_actif = False
        self._fermeture = threading.Event()

    # ----- Installation ----------------------------------------------------
    def installer(self) -> None:
        """Intercepte Ctrl+C et démarre l'écoute du clavier."""
        signal.signal(signal.SIGINT, self._sur_ctrl_c)
        if hasattr(signal, "SIGBREAK"):  # Ctrl+Pause sous Windows
            signal.signal(signal.SIGBREAK, self._sur_ctrl_c)
        if sys.stdin is not None and sys.stdin.isatty():
            self.clavier_actif = True
            cible = self._ecouter_windows if os.name == "nt" else self._ecouter_posix
            threading.Thread(target=cible, daemon=True).start()

    def fermer(self) -> None:
        """Termine le fil d'écoute du clavier."""
        self._fermeture.set()

    def _sur_ctrl_c(self, _numero, _cadre) -> None:
        """1er Ctrl+C : arrêt propre. 2e Ctrl+C : arrêt forcé."""
        if self.arret.is_set():
            raise KeyboardInterrupt
        self.arret.set()
        _afficher("Arrêt demandé, sauvegarde en cours... (Ctrl+C encore pour forcer)")

    # ----- Clavier ---------------------------------------------------------
    def traiter_commande(self, touche: str) -> None:
        """Interprète une commande : p (pause/reprise) ou q (quitter)."""
        touche = touche.strip().lower()
        if touche == "p":
            if self.en_marche.is_set():
                self.en_marche.clear()
                _afficher("PAUSE : aucun nouveau message ne sera envoyé. P = reprendre.")
            else:
                self.en_marche.set()
                _afficher("REPRISE.")
        elif touche == "q":
            self.fin_demandee.set()
            _afficher("Fin demandée : arrêt après la réponse en cours.")

    def _ecouter_windows(self) -> None:
        """Windows : une seule touche suffit, sans appuyer sur Entrée."""
        import msvcrt  # Module disponible uniquement sous Windows

        while not self._fermeture.is_set():
            if msvcrt.kbhit():
                self.traiter_commande(msvcrt.getwch())
            else:
                time.sleep(0.1)

    def _ecouter_posix(self) -> None:
        """Linux / macOS : taper la lettre puis Entrée."""
        import select

        while not self._fermeture.is_set():
            pret, _, _ = select.select([sys.stdin], [], [], 0.2)
            if pret:
                ligne = sys.stdin.readline()
                if not ligne:  # Fin du flux d'entrée
                    return
                self.traiter_commande(ligne)

    # ----- Utilisé par le reste du programme --------------------------------
    def verifier_arret(self) -> None:
        """Lève ArretDemande si Ctrl+C a été utilisé."""
        if self.arret.is_set():
            raise ArretDemande

    def attendre(self, secondes: float) -> None:
        """Remplace time.sleep() : réagit immédiatement à Ctrl+C."""
        # Petites tranches : Ctrl+C reste réactif sur toutes les plateformes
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
        if not self.clavier_actif:
            # Sans clavier personne ne peut reprendre : mieux vaut s'arrêter
            raise ErreurDuo(f"Impossible de continuer sans intervention. {consigne}")
        self.en_marche.clear()
        suite = "(puis Entrée) " if os.name != "nt" else ""
        _afficher(f"PAUSE. {consigne}\n>>> P {suite}= reprendre, Q {suite}= quitter.")
        self.point_de_controle()
