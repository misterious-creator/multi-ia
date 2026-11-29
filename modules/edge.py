"""Lancement d'Edge avec le port de débogage et les liens de ia.ini."""

import json
import logging
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from urllib.parse import quote

from config import ConfigIA

from .erreurs import ErreurNavigateur
from .navigateur import url_correspond

journal = logging.getLogger("duo_ia.edge")


def _interroger(port: int, chemin: str, methode: str = "GET"):
    """Appelle le port de débogage local, sans passer par un proxy."""
    ouvreur = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    requete = urllib.request.Request(f"http://127.0.0.1:{port}{chemin}", method=methode)
    with ouvreur.open(requete, timeout=3) as reponse:
        return json.load(reponse)


def _onglets(port: int) -> list[str] | None:
    """Adresses des onglets ouverts, ou None si Edge ne répond pas."""
    try:
        return [p.get("url", "") for p in _interroger(port, "/json/list")
                if p.get("type") == "page"]
    except (OSError, ValueError):
        return None


def trouver_executable() -> str:
    """Cherche Microsoft Edge aux emplacements habituels."""
    candidats = []
    if sys.platform == "win32":
        for variable in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
            racine = os.environ.get(variable)
            if racine:
                candidats.append(Path(racine) / "Microsoft/Edge/Application/msedge.exe")
    elif sys.platform == "darwin":
        candidats.append(Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"))
    else:
        for nom in ("microsoft-edge", "microsoft-edge-stable"):
            chemin = shutil.which(nom)
            if chemin:
                candidats.append(Path(chemin))
    for candidat in candidats:
        if candidat.is_file():
            return str(candidat)
    raise ErreurNavigateur("Microsoft Edge est introuvable sur cet ordinateur.")


def _dossier_profil() -> str:
    """Profil Edge réservé au programme (vos connexions y sont conservées)."""
    if sys.platform == "win32" and os.environ.get("LOCALAPPDATA"):
        return str(Path(os.environ["LOCALAPPDATA"]) / "EdgeDuoIA")
    return str(Path.home() / "edge-duo-ia")


def lancer_edge(port: int, ias: list[tuple[ConfigIA, str]]) -> None:
    """Ouvre Edge avec les liens ; s'il est déjà ouvert, ajoute les onglets manquants."""
    ouverts = _onglets(port)
    if ouverts is not None:
        for config, lien in ias:
            if any(url_correspond(url, config.motifs_url) for url in ouverts):
                print(f"{config.nom} : onglet déjà ouvert.")
                continue
            try:
                _interroger(port, f"/json/new?{quote(lien, safe='')}", "PUT")
                print(f"{config.nom} : onglet ajouté.")
            except (OSError, ValueError) as erreur:
                raise ErreurNavigateur(
                    f"Impossible d'ouvrir {lien}. Ouvrez-le vous-même dans la fenêtre "
                    f"Edge du programme. Détail : {erreur}") from erreur
        return

    commande = [
        trouver_executable(),
        f"--remote-debugging-port={port}",
        f"--user-data-dir={_dossier_profil()}",
        "--disable-background-timer-throttling",
        "--disable-backgrounding-occluded-windows",
        "--disable-renderer-backgrounding",
        *[lien for _, lien in ias],
    ]
    options = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    if sys.platform == "win32":  # Edge reste ouvert quand la console se ferme
        options["creationflags"] = (subprocess.DETACHED_PROCESS
                                    | subprocess.CREATE_NEW_PROCESS_GROUP)
    else:
        options["start_new_session"] = True
    try:
        subprocess.Popen(commande, **options)
    except OSError as erreur:
        raise ErreurNavigateur(f"Impossible de lancer Edge : {erreur}") from erreur

    limite = time.monotonic() + 30
    while _onglets(port) is None:
        if time.monotonic() > limite:
            raise ErreurNavigateur(
                "Edge ne répond pas. Fermez la fenêtre Edge du programme et réessayez.")
        time.sleep(0.5)
    print("Edge est ouvert avec : " + ", ".join(c.nom for c, _ in ias))
