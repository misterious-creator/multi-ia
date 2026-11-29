"""Emplacements des fichiers (identiques en script et en version compilée)."""

import json
import os
import sys
import time
from pathlib import Path

NOM_DOSSIER = "MultiIA"


def dossier_donnees() -> Path:
    """Dossier personnel où sont rangés réglages, banque, historiques et profils."""
    force = os.environ.get("MULTI_IA_DONNEES")  # Pratique pour les tests
    if force:
        return Path(force)
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData/Roaming")
    elif sys.platform == "darwin":
        base = Path.home() / "Library/Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    return base / NOM_DOSSIER


def fichier_logo() -> Path | None:
    """Cherche logo.ico : à côté de l'exécutable, puis celui inclus au programme."""
    dossiers = []
    if getattr(sys, "frozen", False):
        dossiers.append(Path(sys.executable).parent)  # Remplaçable par l'utilisateur
        dossiers.append(Path(getattr(sys, "_MEIPASS", "")))  # Inclus à la compilation
    else:
        dossiers.append(Path(__file__).resolve().parent.parent)
    return next((d / "logo.ico" for d in dossiers if (d / "logo.ico").is_file()), None)


def ecrire_json(chemin: Path, donnees) -> None:
    """Écriture sûre : fichier temporaire puis remplacement en une opération."""
    chemin.parent.mkdir(parents=True, exist_ok=True)
    temporaire = chemin.with_name(chemin.name + ".tmp")
    with open(temporaire, "w", encoding="utf-8") as fichier:
        json.dump(donnees, fichier, ensure_ascii=False, indent=2)
    for essai in range(3):
        try:
            os.replace(temporaire, chemin)
            return
        except OSError:  # Ex. : fichier momentanément verrouillé par un antivirus
            if essai == 2:
                raise
            time.sleep(0.3)
