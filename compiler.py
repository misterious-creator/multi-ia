#!/usr/bin/env python3
"""Compile le logiciel pour le système sur lequel ce script est exécuté.

    python -m pip install -r requirements-compilation.txt
    python compiler.py                   dossier dist/MultiIA (ou MultiIA.app)
    python compiler.py --un-seul-fichier un exécutable unique (Windows et Linux)

PyInstaller ne compile pas pour un autre système : lancez ce script sous Windows
pour Windows, sous macOS pour macOS et sous Linux pour Linux.
"""

import argparse
import os
import subprocess
import sys
from pathlib import Path


def main() -> int:
    analyseur = argparse.ArgumentParser(description="Compile Multi IA.")
    analyseur.add_argument("--un-seul-fichier", action="store_true")
    options = analyseur.parse_args()
    if options.un_seul_fichier and sys.platform == "darwin":
        analyseur.error("sous macOS, gardez le mode dossier (MultiIA.app).")
    commande = [
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
        "--windowed",                    # Pas de console
        "--name", "MultiIA",
        "--collect-all", "selenium",     # Inclut le gestionnaire de pilotes
        "--onefile" if options.un_seul_fichier else "--onedir",
    ]
    racine = Path(__file__).resolve().parent
    if (racine / "logo.ico").is_file():
        commande += [
            "--icon", str(racine / "logo.ico"),   # Icône de l'exécutable
            # Copie utilisée par la fenêtre pendant l'exécution
            "--add-data", f"{racine / 'logo.ico'}{os.pathsep}.",
        ]
    else:
        print("Attention : logo.ico absent, compilation sans logo.")
    if sys.platform.startswith("linux") and sys.base_prefix != "/usr":
        # Certains Python (uv, pyenv...) rangent Tcl/Tk là où PyInstaller ne cherche pas
        for bibliotheque in Path(sys.base_prefix, "lib").glob("libtcl*.so*"):
            commande += ["--add-binary", f"{bibliotheque}{os.pathsep}."]
    code = subprocess.call(commande + ["main.py"], cwd=racine)
    if code == 0:
        print("\nTerminé : le résultat est dans le dossier dist/")
    return code


if __name__ == "__main__":
    sys.exit(main())
