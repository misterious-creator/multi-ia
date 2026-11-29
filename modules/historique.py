"""Historique complet de la conversation au format JSON."""

import json
import logging
import os
import time
from datetime import datetime
from pathlib import Path

journal = logging.getLogger("duo_ia.historique")


def _maintenant() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


class Historique:
    """Conserve les messages et réécrit le fichier après chacun d'eux."""

    def __init__(self, dossier: str, participants: list[str], sujet: str):
        horodatage = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        self.chemin = Path(dossier) / f"conversation_{horodatage}.json"
        self.donnees = {
            "debut": _maintenant(),
            "fin": None,
            "motif_fin": None,
            "participants": participants,
            "sujet": sujet,
            "messages": [],
        }

    def ajouter(self, auteur: str, destinataire: str, genre: str,
                contenu: str, tour: int) -> None:
        """Ajoute un message puis sauvegarde immédiatement."""
        self.donnees["messages"].append({
            "horodatage": _maintenant(),
            "tour": tour,
            "de": auteur,
            "vers": destinataire,
            "type": genre,  # "instruction", "relais" ou "reponse"
            "contenu": contenu,
        })
        self.sauvegarder_conversation()

    def terminer(self, motif: str) -> None:
        self.donnees["fin"] = _maintenant()
        self.donnees["motif_fin"] = motif
        self.sauvegarder_conversation()

    def sauvegarder_conversation(self) -> bool:
        """Écriture sûre : fichier temporaire puis remplacement en une opération."""
        temporaire = self.chemin.with_suffix(".tmp")
        for essai in range(3):
            try:
                self.chemin.parent.mkdir(parents=True, exist_ok=True)
                with open(temporaire, "w", encoding="utf-8") as fichier:
                    json.dump(self.donnees, fichier, ensure_ascii=False, indent=2)
                os.replace(temporaire, self.chemin)
                return True
            except OSError:  # Ex. : fichier verrouillé par un antivirus
                journal.info("Sauvegarde, essai %d raté", essai + 1, exc_info=True)
                time.sleep(0.5)
        journal.error("Impossible de sauvegarder la conversation dans %s", self.chemin)
        return False
