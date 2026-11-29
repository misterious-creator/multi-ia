"""Vérification du système : tout ce qui est nécessaire est-il en place ?"""

import platform
import socket
import sys
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import getproxies

from .banque import Banque
from .chemins import fichier_logo
from .navigateurs import (GestionNavigateur, arreter_pilote, choisir, identifiant_defaut,
                          installes)

OK, ATTENTION, ERREUR = "OK", "Attention", "Erreur"


def verifier(navigateur: GestionNavigateur, banque: Banque, dossier: Path,
             tester_pilote: bool = False) -> list[tuple[str, str, str]]:
    """Liste de (élément, état, détail). Aucun test ne peut interrompre les autres."""
    resultats: list[tuple[str, str, str]] = []

    def controler(nom, fonction):
        try:
            resultats.append((nom, *fonction()))
        except Exception as erreur:
            resultats.append((nom, ERREUR, str(erreur)))

    def python():
        version = platform.python_version()
        compile_ = " (version compilée)" if getattr(sys, "frozen", False) else ""
        return (OK if sys.version_info >= (3, 10) else ERREUR), version + compile_

    def selenium():
        import selenium as module

        return OK, module.__version__

    def ecriture():
        dossier.mkdir(parents=True, exist_ok=True)
        essai = dossier / ".essai"
        essai.write_text("ok", encoding="utf-8")
        essai.unlink()
        return OK, str(dossier)

    def defaut():
        return OK, identifiant_defaut() or "non détecté"

    def compatibles():
        presents = installes()
        return (OK, ", ".join(presents)) if presents else (ATTENTION, "aucun trouvé")

    def utilise():
        choix = choisir(navigateur.reglages)
        etat = ATTENTION if "remplacement" in choix.raison else OK
        return etat, f"{choix.nom} : {choix.raison}\n{choix.chemin}"

    def port():
        infos = navigateur.interroger("/json/version")
        numero = navigateur.reglages.port
        if infos:
            return OK, f"navigateur ouvert sur le port {numero} ({infos.get('Browser')})"
        with socket.socket() as prise:
            prise.settimeout(1)
            if prise.connect_ex(("127.0.0.1", numero)) == 0:
                return ERREUR, f"le port {numero} est occupé par un autre programme"
        return OK, f"port {numero} libre (navigateur fermé)"

    def pilote():
        navigateur.lancer()
        arreter_pilote(navigateur.creer_pilote())
        if navigateur.doit_masquer:
            navigateur.masquer()
        return OK, "le pilote se connecte au navigateur"

    def logo():
        chemin = fichier_logo()
        if chemin is None:
            return ATTENTION, "logo.ico absent : placez-le à côté de main.py"
        from PIL import Image

        with Image.open(chemin) as image:
            image.load()
        return OK, str(chemin)

    controler("Logo", logo)
    controler("Système", lambda: (OK, platform.platform()))
    controler("Python", python)
    controler("Selenium", selenium)
    controler("Dossier des données", ecriture)
    controler("Navigateur par défaut", defaut)
    controler("Navigateurs compatibles", compatibles)
    controler("Navigateur utilisé", utilise)
    controler("Port de débogage", port)
    if tester_pilote:
        controler("Pilote Selenium", pilote)

    for fiche in banque.fiches:
        def site(lien=fiche.lien):
            adresse = urlparse(lien)
            if getproxies():
                return ATTENTION, "proxy détecté : accès non testé"
            port_site = adresse.port or (443 if adresse.scheme == "https" else 80)
            try:
                socket.create_connection((adresse.hostname, port_site), timeout=4).close()
            except OSError:
                return ATTENTION, f"{adresse.hostname} injoignable"
            return OK, f"{adresse.hostname} joignable (connexion au compte non testée)"

        controler(f"Site : {fiche.nom}", site)
    return resultats
