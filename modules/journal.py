"""Journalisation : fichier log détaillé + avertissements dans la console."""

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

NOM_JOURNAL = "duo_ia"


def configurer_journal(chemin: str, verbeux: bool = False) -> logging.Logger:
    """Prépare le journal. Le fichier tourne à 1 Mo (3 anciennes copies)."""
    Path(chemin).parent.mkdir(parents=True, exist_ok=True)

    journal = logging.getLogger(NOM_JOURNAL)
    journal.setLevel(logging.DEBUG)
    journal.handlers.clear()  # Évite les doublons si la fonction est rappelée
    journal.propagate = False

    # Fichier : informations, avertissements et erreurs (avec les traces)
    fichier = RotatingFileHandler(
        chemin, maxBytes=1_000_000, backupCount=3, encoding="utf-8"
    )
    fichier.setLevel(logging.DEBUG if verbeux else logging.INFO)
    fichier.setFormatter(
        logging.Formatter("%(asctime)s [%(levelname)s] %(module)s : %(message)s")
    )
    journal.addHandler(fichier)

    # Console : seulement ce qui demande l'attention de l'utilisateur
    console = logging.StreamHandler()
    console.setLevel(logging.WARNING)
    console.setFormatter(logging.Formatter("⚠  %(message)s"))
    journal.addHandler(console)

    return journal
