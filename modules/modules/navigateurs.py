"""Navigateur : détection du défaut, lancement, fenêtres et connexion Selenium."""

import json
import logging
import os
import plistlib
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from selenium import webdriver
from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.chrome.options import Options as OptionsChrome
from selenium.webdriver.chrome.service import Service as ServiceChrome
from selenium.webdriver.edge.options import Options as OptionsEdge
from selenium.webdriver.edge.service import Service as ServiceEdge

from config import ConfigIA

from .banque import url_correspond
from .erreurs import ErreurNavigateur
from .reglages import Reglages

journal = logging.getLogger("multi_ia.navigateur")

# Seuls les navigateurs basés sur Chromium peuvent être pilotés de cette façon.
#   nom, chemins sous Windows, application macOS, commandes Linux
COMPATIBLES = {
    "edge": ("Microsoft Edge", "Microsoft/Edge/Application/msedge.exe",
             "Microsoft Edge", ("microsoft-edge", "microsoft-edge-stable")),
    "chrome": ("Google Chrome", "Google/Chrome/Application/chrome.exe",
               "Google Chrome", ("google-chrome", "google-chrome-stable")),
    "brave": ("Brave", "BraveSoftware/Brave-Browser/Application/brave.exe",
              "Brave Browser", ("brave-browser", "brave")),
    "chromium": ("Chromium", "Chromium/Application/chrome.exe",
                 "Chromium", ("chromium", "chromium-browser")),
    "vivaldi": ("Vivaldi", "Vivaldi/Application/vivaldi.exe",
                "Vivaldi", ("vivaldi", "vivaldi-stable")),
}


@dataclass(frozen=True)
class NavigateurChoisi:
    cle: str
    nom: str
    chemin: str
    raison: str  # Pourquoi celui-ci (affiché à l'utilisateur)


# ----- Détection --------------------------------------------------------------
def identifiant_defaut() -> str:
    """Identifiant système du navigateur par défaut (chaîne vide si inconnu)."""
    try:
        if sys.platform == "win32":
            import winreg

            cle = (r"Software\Microsoft\Windows\Shell\Associations"
                   r"\UrlAssociations\https\UserChoice")
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, cle) as ouverte:
                return str(winreg.QueryValueEx(ouverte, "ProgId")[0])
        if sys.platform == "darwin":
            fichier = (Path.home() / "Library/Preferences/com.apple.LaunchServices"
                       / "com.apple.launchservices.secure.plist")
            if fichier.exists():
                with open(fichier, "rb") as flux:
                    for entree in plistlib.load(flux).get("LSHandlers", []):
                        if entree.get("LSHandlerURLScheme") == "https":
                            return str(entree.get("LSHandlerRoleAll", ""))
            return "com.apple.safari"  # Aucun choix enregistré : Safari
        resultat = subprocess.run(
            ["xdg-settings", "get", "default-web-browser"],
            capture_output=True, text=True, timeout=5, env=environnement_externe())
        return resultat.stdout.strip()
    except (OSError, ValueError, subprocess.SubprocessError,
            plistlib.InvalidFileException):
        journal.info("Navigateur par défaut non détecté", exc_info=True)
        return ""


def classer(identifiant: str) -> str | None:
    """Associe un identifiant système à un navigateur compatible, sinon None."""
    texte = identifiant.lower()
    # L'ordre compte : « chromium » avant « chrome »
    for motif, cle in (("brave", "brave"), ("vivaldi", "vivaldi"),
                       ("chromium", "chromium"), ("edge", "edge"), ("chrome", "chrome")):
        if motif in texte:
            return cle
    return None


def installes() -> dict[str, str]:
    """Navigateurs compatibles présents : {clé: chemin de l'exécutable}."""
    trouves = {}
    for cle, (_, windows, mac, commandes) in COMPATIBLES.items():
        candidats = []
        if sys.platform == "win32":
            for variable in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
                racine = os.environ.get(variable)
                if racine:
                    candidats.append(Path(racine) / windows)
        elif sys.platform == "darwin":
            for racine in (Path("/Applications"), Path.home() / "Applications"):
                candidats.append(racine / f"{mac}.app/Contents/MacOS/{mac}")
        else:
            candidats += [Path(c) for c in map(shutil.which, commandes) if c]
        chemin = next((c for c in candidats if c.is_file()), None)
        if chemin:
            trouves[cle] = str(chemin)
    return trouves


def choisir(reglages: Reglages) -> NavigateurChoisi:
    """Choisit le navigateur : réglage explicite, défaut système, puis secours."""
    if reglages.chemin_navigateur:
        if not Path(reglages.chemin_navigateur).is_file():
            raise ErreurNavigateur("Le chemin du navigateur indiqué n'existe pas.")
        cle = classer(Path(reglages.chemin_navigateur).name) or "chrome"
        return NavigateurChoisi(cle, COMPATIBLES[cle][0], reglages.chemin_navigateur,
                                "chemin indiqué dans les réglages")
    presents = installes()
    if reglages.navigateur != "auto":
        if reglages.navigateur not in presents:
            raise ErreurNavigateur("Le navigateur choisi n'est pas installé.")
        cle, raison = reglages.navigateur, "choisi dans les réglages"
    else:
        defaut = identifiant_defaut()
        cle = classer(defaut)
        if cle in presents:
            raison = "navigateur par défaut du système"
        else:
            cle = next((c for c in COMPATIBLES if c in presents), None)
            if cle is None:
                raise ErreurNavigateur(
                    "Aucun navigateur compatible trouvé. Installez Edge, Chrome, Brave, "
                    "Chromium ou Vivaldi, ou indiquez son chemin.")
            raison = (f"le navigateur par défaut ({defaut or 'inconnu'}) n'est pas "
                      "compatible : remplacement automatique")
    return NavigateurChoisi(cle, COMPATIBLES[cle][0], presents[cle], raison)


def environnement_externe() -> dict:
    """Environnement pour lancer un programme externe depuis la version compilée."""
    environnement = dict(os.environ)
    if getattr(sys, "frozen", False) and sys.platform.startswith("linux"):
        # PyInstaller ajoute ses bibliothèques : elles gêneraient les autres programmes
        ancien = environnement.pop("LD_LIBRARY_PATH_ORIG", None)
        environnement.pop("LD_LIBRARY_PATH", None)
        if ancien is not None:
            environnement["LD_LIBRARY_PATH"] = ancien
    return environnement


# ----- Un onglet (une fenêtre) piloté par son propre pilote --------------------
class Onglet:
    """Chaque IA d'une conversation a sa fenêtre et son pilote : aucun partage
    entre conversations, et aucun changement d'onglet qui volerait le focus."""

    def __init__(self, driver, identifiant: str):
        self.driver = driver
        self.identifiant = identifiant

    def activer(self, config: ConfigIA) -> None:
        """Vérifie que la fenêtre existe toujours."""
        try:
            if self.identifiant not in self.driver.window_handles:
                raise ErreurNavigateur(
                    f"La fenêtre de {config.nom} a été fermée : arrêtez cette "
                    "conversation et créez-en une nouvelle.")
            if self.driver.current_window_handle != self.identifiant:
                self.driver.switch_to.window(self.identifiant)
        except WebDriverException as erreur:
            raise ErreurNavigateur(f"{config.nom} : navigateur injoignable "
                                   f"({erreur.msg})") from erreur

    def liberer(self, fermer_fenetre: bool) -> None:
        """Ferme éventuellement la fenêtre, puis arrête le pilote."""
        try:
            handles = self.driver.window_handles
            # Ne jamais fermer la dernière fenêtre : cela fermerait le navigateur
            if fermer_fenetre and self.identifiant in handles and len(handles) > 1:
                self.driver.switch_to.window(self.identifiant)
                self.driver.close()
        except Exception:
            journal.debug("Fermeture de fenêtre imparfaite", exc_info=True)
        arreter_pilote(self.driver)


def arreter_pilote(driver) -> None:
    """Arrête seulement le pilote (volontairement pas driver.quit())."""
    try:
        driver.service.stop()
    except Exception:
        journal.debug("Arrêt du pilote imparfait", exc_info=True)


class GestionNavigateur:
    """Le navigateur partagé par toutes les conversations."""

    def __init__(self, reglages: Reglages, dossier: Path):
        self.reglages = reglages
        self.dossier = dossier
        self.visible_demande = False  # L'utilisateur veut voir les fenêtres
        self._verrou = threading.RLock()  # Une seule opération de gestion à la fois

    @property
    def doit_masquer(self) -> bool:
        return self.reglages.masquer and not self.visible_demande

    # ----- Port de débogage --------------------------------------------------
    def interroger(self, chemin: str):
        """Appelle le port local (sans proxy). None si rien ne répond."""
        ouvreur = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            url = f"http://127.0.0.1:{self.reglages.port}{chemin}"
            with ouvreur.open(url, timeout=3) as reponse:
                return json.load(reponse)
        except (OSError, ValueError):
            return None

    def est_ouvert(self) -> bool:
        return self.interroger("/json/version") is not None

    # ----- Lancement ---------------------------------------------------------
    def dossier_profil(self, cle: str) -> Path:
        """Profil réservé au logiciel (les connexions aux comptes y restent)."""
        if cle == "edge":  # Réutilise le profil des versions précédentes
            if sys.platform == "win32" and os.environ.get("LOCALAPPDATA"):
                base, noms = Path(os.environ["LOCALAPPDATA"]), ("EdgeMultiIA", "EdgeDuoIA")
            else:
                base, noms = Path.home(), ("edge-multi-ia", "edge-duo-ia")
            for nom in noms:
                if (base / nom).is_dir():
                    return base / nom
        return self.dossier / f"profil-{cle}"

    def lancer(self, liens: tuple[str, ...] = ()) -> bool:
        """Ouvre le navigateur s'il ne l'est pas. Vrai s'il vient d'être lancé."""
        with self._verrou:
            if self.est_ouvert():
                return False
            choix = choisir(self.reglages)
            commande = [
                choix.chemin,
                f"--remote-debugging-port={self.reglages.port}",
                f"--user-data-dir={self.dossier_profil(choix.cle)}",
                "--no-first-run",
                "--no-default-browser-check",
                # La page doit continuer à travailler quand la fenêtre est réduite
                "--disable-background-timer-throttling",
                "--disable-backgrounding-occluded-windows",
                "--disable-renderer-backgrounding",
                "--disable-features=CalculateNativeWinOcclusion",
                *os.environ.get("MULTI_IA_ARGS_NAVIGATEUR", "").split(),
                *(liens or ("about:blank",)),
            ]
            options = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL,
                       "env": environnement_externe()}
            if sys.platform == "win32":
                options["creationflags"] = (subprocess.DETACHED_PROCESS
                                            | subprocess.CREATE_NEW_PROCESS_GROUP)
            else:
                options["start_new_session"] = True
            try:
                subprocess.Popen(commande, **options)
            except OSError as erreur:
                raise ErreurNavigateur(f"Impossible de lancer {choix.nom} : "
                                       f"{erreur}") from erreur
            limite = time.monotonic() + 30
            while not self.est_ouvert():
                if time.monotonic() > limite:
                    raise ErreurNavigateur(
                        f"{choix.nom} ne répond pas. Fermez les fenêtres ouvertes par "
                        "le logiciel et réessayez (voir l'onglet Vérification).")
                time.sleep(0.5)
            time.sleep(1.0)  # Laisse apparaître la première fenêtre
            return True

    # ----- Pilote Selenium ---------------------------------------------------
    def creer_pilote(self):
        """Attache un nouveau pilote au navigateur ouvert."""
        infos = self.interroger("/json/version")
        if infos is None:
            raise ErreurNavigateur("Le navigateur n'est pas ouvert.")
        edge = "Edg/" in infos.get("User-Agent", "")
        options = OptionsEdge() if edge else OptionsChrome()
        options.add_experimental_option("debuggerAddress",
                                        f"127.0.0.1:{self.reglages.port}")
        options.page_load_strategy = "eager"
        if not edge and not self.reglages.chemin_pilote:
            try:  # Aide Selenium à télécharger le pilote de la bonne version
                options.binary_location = choisir(self.reglages).chemin
            except ErreurNavigateur:
                pass
        arguments = {}
        if self.reglages.chemin_pilote:
            arguments["executable_path"] = self.reglages.chemin_pilote
        if sys.platform == "win32":  # Pas de console noire pour le pilote
            arguments["popen_kw"] = {"creation_flags": subprocess.CREATE_NO_WINDOW}
        try:
            with self._verrou:
                if edge:
                    pilote = webdriver.Edge(options=options,
                                            service=ServiceEdge(**arguments))
                else:
                    pilote = webdriver.Chrome(options=options,
                                              service=ServiceChrome(**arguments))
            pilote.set_script_timeout(30)
            pilote.set_page_load_timeout(60)
            return pilote
        except (WebDriverException, OSError, ValueError) as erreur:
            raise ErreurNavigateur(
                "Impossible de démarrer le pilote du navigateur. Vérifiez Internet, ou "
                f"indiquez son chemin dans les réglages.\nDétail : {erreur}") from erreur

    def ouvrir_onglet(self, lien: str) -> Onglet:
        """Nouvelle fenêtre (donc nouvelle discussion) pour une IA."""
        pilote = self.creer_pilote()
        try:
            with self._verrou:
                try:  # Sans changer de fenêtre : cela ferait réapparaître l'ancienne
                    pilote.switch_to.new_window("window")
                except WebDriverException:
                    pilote.switch_to.window(pilote.window_handles[0])
                    pilote.switch_to.new_window("window")
                onglet = Onglet(pilote, pilote.current_window_handle)
                try:  # La page se comporte comme si elle était au premier plan
                    pilote.execute_cdp_cmd("Emulation.setFocusEmulationEnabled",
                                           {"enabled": True})
                except WebDriverException:
                    journal.info("Émulation du focus indisponible", exc_info=True)
                if self.doit_masquer:
                    self._reduire(pilote)
            try:
                pilote.get(lien)
            except TimeoutException:
                journal.info("Chargement lent : %s", lien)
            return onglet
        except (WebDriverException, IndexError) as erreur:
            arreter_pilote(pilote)
            raise ErreurNavigateur(f"Impossible d'ouvrir {lien} : {erreur}") from erreur

    # ----- Gestion de toutes les fenêtres -------------------------------------
    @staticmethod
    def _reduire(pilote) -> None:
        try:
            pilote.minimize_window()
        except WebDriverException:
            journal.info("Réduction impossible", exc_info=True)

    def _sur_les_fenetres(self, action) -> int:
        """Applique action(pilote) à chaque fenêtre avec un pilote temporaire."""
        with self._verrou:
            pilote = self.creer_pilote()
            nombre = 0
            try:
                for identifiant in pilote.window_handles:
                    try:
                        pilote.switch_to.window(identifiant)
                        action(pilote)
                        nombre += 1
                    except WebDriverException:
                        journal.info("Fenêtre ignorée", exc_info=True)
            finally:
                arreter_pilote(pilote)
            return nombre

    def masquer(self) -> None:
        self.visible_demande = False
        if self.est_ouvert():
            self._sur_les_fenetres(self._reduire)

    def afficher(self) -> None:
        self.visible_demande = True
        if not self.est_ouvert():
            raise ErreurNavigateur("Le navigateur n'est pas ouvert.")
        self._sur_les_fenetres(
            lambda p: p.set_window_rect(x=60, y=60, width=1200, height=850))

    def ouvrir_comptes(self, participants: list[tuple[ConfigIA, str]]) -> None:
        """Ouvre et montre les sites choisis pour que l'utilisateur se connecte."""
        self.visible_demande = True
        vient_d_ouvrir = self.lancer(tuple(lien for _, lien in participants))
        if not vient_d_ouvrir:
            ouverts = [p.get("url", "") for p in self.interroger("/json/list") or []
                       if p.get("type") == "page"]
            for config, lien in participants:
                if not any(url_correspond(u, config.motifs_url) for u in ouverts):
                    self.ouvrir_onglet(lien).liberer(fermer_fenetre=False)
        self.afficher()

    def examiner(self, participants: list[tuple[ConfigIA, str]], action) -> dict:
        """Applique action(onglet, config) à la première fenêtre de chaque IA.

        Retourne {nom: résultat} ; les IA sans fenêtre ouverte sont absentes.
        """
        resultats: dict = {}
        if not self.est_ouvert():
            raise ErreurNavigateur("Le navigateur n'est pas ouvert.")

        def visiter(pilote):
            adresse = pilote.current_url
            for config, _ in participants:
                if config.nom not in resultats and url_correspond(adresse,
                                                                  config.motifs_url):
                    onglet = Onglet(pilote, pilote.current_window_handle)
                    resultats[config.nom] = action(onglet, config)

        self._sur_les_fenetres(visiter)
        if self.doit_masquer:
            self.masquer()
        return resultats

    def fermer(self) -> None:
        """Ferme toutes les fenêtres du navigateur du logiciel."""
        with self._verrou:
            if not self.est_ouvert():
                return
            pilote = self.creer_pilote()
            try:
                for identifiant in pilote.window_handles:
                    pilote.switch_to.window(identifiant)
                    pilote.close()
            except WebDriverException:
                journal.info("Fermeture terminée", exc_info=True)
            finally:
                arreter_pilote(pilote)
