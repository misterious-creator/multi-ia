"""Connexion à l'instance Edge déjà ouverte et recherche des onglets."""

import json
import logging
import subprocess
import sys
import urllib.error
import urllib.request
from urllib.parse import urlparse

from selenium import webdriver
from selenium.common.exceptions import WebDriverException
from selenium.webdriver.edge.options import Options
from selenium.webdriver.edge.service import Service

from config import ConfigIA, Parametres

from .erreurs import ErreurNavigateur

journal = logging.getLogger("duo_ia.navigateur")


def url_correspond(url: str, motifs: tuple[str, ...]) -> bool:
    """Vrai si l'adresse COMMENCE par l'un des motifs (domaine + chemin).

    Une recherche Google contenant « chatgpt.com » ne sera donc pas confondue
    avec le vrai site.
    """
    morceaux = urlparse(url)
    if morceaux.scheme not in ("http", "https"):
        return False
    hote = (morceaux.hostname or "").removeprefix("www.")
    cible = f"{hote}{morceaux.path or '/'}"
    return any(cible == m or cible.startswith(m.rstrip("/") + "/") for m in motifs)


class Navigateur:
    """Enveloppe autour du pilote Selenium."""

    def __init__(self, parametres: Parametres, chemin_pilote: str | None = None):
        self.parametres = parametres
        self.chemin_pilote = chemin_pilote
        self.driver = None
        self._onglets: dict[str, str] = {}  # nom de l'IA -> identifiant d'onglet

    # ----- Connexion -------------------------------------------------------
    def _verifier_port(self) -> None:
        """Vérifie qu'Edge écoute bien sur le port de débogage."""
        url = f"http://{self.parametres.adresse_debogage}/json/version"
        # ProxyHandler({}) : ne jamais passer par un proxy pour une adresse locale
        ouvreur = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with ouvreur.open(url, timeout=5) as reponse:
                infos = json.load(reponse)
        except (urllib.error.URLError, OSError, ValueError) as erreur:
            raise ErreurNavigateur(
                f"Edge ne répond pas sur {self.parametres.adresse_debogage}.\n"
                "Lancez-le avec lancer_edge.bat ou : python main.py --lancer-edge"
            ) from erreur
        journal.info("Navigateur détecté : %s", infos.get("Browser"))

    def _creer_driver(self):
        """Attache Selenium à Edge (ne lance AUCUNE nouvelle fenêtre)."""
        options = Options()
        options.add_experimental_option(
            "debuggerAddress", self.parametres.adresse_debogage
        )
        arguments = {}
        if self.chemin_pilote:  # Sinon Selenium télécharge msedgedriver tout seul
            arguments["executable_path"] = self.chemin_pilote
        # Isole le pilote : Ctrl+C ne doit pas le tuer avant la sauvegarde
        if sys.platform == "win32":
            arguments["popen_kw"] = {"creation_flags": subprocess.CREATE_NEW_PROCESS_GROUP}
        else:
            arguments["popen_kw"] = {"start_new_session": True}
        return webdriver.Edge(options=options, service=Service(**arguments))

    def connecter(self) -> None:
        """Établit la connexion avec des messages d'erreur compréhensibles."""
        self._verifier_port()
        try:
            self.driver = self._creer_driver()
            self.driver.set_script_timeout(self.parametres.delai_chargement)
        except (WebDriverException, OSError, ValueError) as erreur:
            raise ErreurNavigateur(
                "Impossible de démarrer msedgedriver. Vérifiez votre connexion "
                "Internet, ou téléchargez la version correspondant à votre Edge et "
                f"utilisez --msedgedriver CHEMIN.\nDétail : {erreur}"
            ) from erreur

    # ----- Onglets ---------------------------------------------------------
    def trouver_onglet(self, ia: ConfigIA) -> str:
        """Parcourt les onglets et mémorise celui qui correspond à l'IA."""
        trouves = []
        try:
            for identifiant in self.driver.window_handles:
                try:
                    self.driver.switch_to.window(identifiant)
                    url = self.driver.current_url
                except WebDriverException:
                    continue  # Onglet fermé pendant le parcours
                if url_correspond(url, ia.motifs_url):
                    trouves.append((identifiant, url))
        except WebDriverException as erreur:
            raise ErreurNavigateur(f"Edge est devenu injoignable : {erreur.msg}") from erreur

        if not trouves:
            raise ErreurNavigateur(
                f"Aucun onglet {ia.nom} trouvé (adresses attendues : "
                f"{', '.join(ia.motifs_url)}). Ouvrez-le dans la fenêtre Edge "
                "du programme (python main.py --lancer-edge)."
            )
        if len(trouves) > 1:
            journal.warning(
                "%d onglets %s ouverts ; utilisation de %s", len(trouves), ia.nom, trouves[0][1]
            )
        identifiant, url = trouves[0]
        self._onglets[ia.nom] = identifiant
        journal.info("Onglet %s : %s", ia.nom, url)
        return url

    def activer(self, ia: ConfigIA) -> None:
        """Met l'onglet de l'IA au premier plan (le recherche s'il a disparu)."""
        identifiant = self._onglets.get(ia.nom)
        try:
            if identifiant in self.driver.window_handles:
                if self._courant() != identifiant:
                    self.driver.switch_to.window(identifiant)
                return
        except WebDriverException as erreur:
            raise ErreurNavigateur(f"Changement d'onglet impossible : {erreur.msg}") from erreur
        self.trouver_onglet(ia)
        self.driver.switch_to.window(self._onglets[ia.nom])

    def _courant(self) -> str | None:
        """Identifiant de l'onglet actif, ou None s'il vient d'être fermé."""
        try:
            return self.driver.current_window_handle
        except WebDriverException:
            return None

    # ----- Déconnexion -----------------------------------------------------
    def deconnecter(self) -> None:
        """Arrête seulement le pilote : Edge et vos onglets restent ouverts."""
        if self.driver is None:
            return
        try:
            self.driver.service.stop()  # Volontairement PAS driver.quit()
        except Exception:  # La fermeture ne doit jamais masquer une autre erreur
            journal.debug("Arrêt du pilote imparfait", exc_info=True)
        self.driver = None
