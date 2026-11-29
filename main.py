#!/usr/bin/env python3
"""Multi IA : fait dialoguer plusieurs IA dans un navigateur.

    python main.py                    ouvre le logiciel
    python main.py --verification     vérifie le système dans le terminal
"""

import argparse
import sys


def afficher(texte: str) -> None:
    """print() sûr : la version compilée sous Windows n'a pas de console."""
    if sys.stdout is not None:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(errors="replace")
        print(texte)


def main() -> int:
    if sys.version_info < (3, 10):
        afficher("Python 3.10 ou plus récent est nécessaire.")
        return 1
    analyseur = argparse.ArgumentParser(description="Conversations entre plusieurs IA.")
    analyseur.add_argument("--verification", action="store_true",
                           help="vérifie le système puis quitte")
    analyseur.add_argument("--pilote", action="store_true",
                           help="avec --verification : teste aussi le pilote")
    options = analyseur.parse_args()

    try:
        from modules.banque import Banque
        from modules.chemins import dossier_donnees
        from modules.journal import configurer_journal
        from modules.navigateurs import GestionNavigateur
        from modules.reglages import Reglages
        from modules.verification import ERREUR, verifier
    except ImportError as erreur:
        afficher(f"Dépendance manquante ({erreur}). Installez-la :\n"
                 "    python -m pip install -r requirements.txt")
        return 1

    dossier = dossier_donnees()
    journal = configurer_journal(str(dossier / "logs" / "multi_ia.log"))

    if options.verification:
        reglages = Reglages.charger(dossier / "reglages.json")
        resultats = verifier(GestionNavigateur(reglages, dossier),
                             Banque(dossier / "banque_ia.json"), dossier, options.pilote)
        for nom, etat, detail in resultats:
            afficher(f"[{etat:^9}] {nom} : {detail}")
        return int(any(etat == ERREUR for _, etat, _ in resultats))

    try:
        from interface.app import lancer
    except ImportError as erreur:
        afficher(f"Interface indisponible ({erreur}). Sous Linux, installez Tkinter :\n"
                 "    sudo apt install python3-tk")
        return 1
    try:
        lancer(dossier)
    except Exception as erreur:
        journal.error("Arrêt inattendu", exc_info=True)
        afficher(f"Erreur : {erreur}\nDétails : {dossier / 'logs'}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
