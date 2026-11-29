"""Historique des conversations au format JSON : écriture et consultation."""

import json
import logging
from datetime import datetime
from pathlib import Path

from .chemins import ecrire_json

journal = logging.getLogger("multi_ia.historique")


def _maintenant() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


class Historique:
    """Conserve les messages d'une conversation et réécrit le fichier à chacun."""

    def __init__(self, dossier: Path, participants: list[str], sujet: str,
                 options: dict | None = None):
        horodatage = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        self.chemin = Path(dossier) / f"conversation_{horodatage}.json"
        self.donnees = {
            "debut": _maintenant(),
            "fin": None,
            "motif_fin": None,
            "participants": participants,
            "sujet": sujet,
            "options": options or {},
            "messages": [],
        }

    def ajouter(self, auteur: str, destinataire: str, genre: str,
                contenu: str, tour: int, veut_terminer: bool = False) -> None:
        """Ajoute un message puis sauvegarde immédiatement."""
        message = {
            "horodatage": _maintenant(),
            "tour": tour,
            "de": auteur,
            "vers": destinataire,
            "type": genre,  # "instruction", "relais" ou "reponse"
            "contenu": contenu,
        }
        if veut_terminer:
            message["fin_conversation"] = True
        self.donnees["messages"].append(message)
        self.sauvegarder_conversation()

    def terminer(self, motif: str) -> None:
        self.donnees["fin"] = _maintenant()
        self.donnees["motif_fin"] = motif
        self.sauvegarder_conversation()

    def sauvegarder_conversation(self) -> bool:
        try:
            ecrire_json(self.chemin, self.donnees)
            return True
        except OSError:
            journal.error("Impossible de sauvegarder dans %s", self.chemin, exc_info=True)
            return False


def lire(chemin: Path) -> dict | None:
    """Contenu d'un historique, ou None s'il est illisible."""
    try:
        donnees = json.loads(Path(chemin).read_text(encoding="utf-8"))
        if isinstance(donnees, dict) and isinstance(donnees.get("messages"), list):
            return donnees
    except (OSError, ValueError):
        journal.info("Historique illisible : %s", chemin, exc_info=True)
    return None


def lister(dossier: Path) -> list[Path]:
    """Fichiers d'historique, du plus récent au plus ancien."""
    return sorted(Path(dossier).glob("conversation_*.json"), reverse=True)


def importer(source: Path, destination: Path) -> int:
    """Copie les anciennes conversations d'un dossier (sans rien écraser)."""
    nombre = 0
    Path(destination).mkdir(parents=True, exist_ok=True)
    for fichier in lister(source):
        cible = Path(destination) / fichier.name
        if not cible.exists() and lire(fichier) is not None:
            cible.write_bytes(fichier.read_bytes())
            nombre += 1
    return nombre
