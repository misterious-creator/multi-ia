"""Réglages modifiables dans le logiciel (enregistrés dans reglages.json)."""

import json
import logging
from dataclasses import asdict, dataclass, fields
from pathlib import Path

from .chemins import ecrire_json

journal = logging.getLogger("multi_ia.reglages")


@dataclass
class Reglages:
    navigateur: str = "auto"          # auto, edge, chrome, brave, chromium, vivaldi
    chemin_navigateur: str = ""       # Facultatif : chemin d'un exécutable précis
    chemin_pilote: str = ""           # Facultatif : chromedriver / msedgedriver
    port: int = 9222                  # Port de débogage
    masquer: bool = True              # Réduire la fenêtre pendant les conversations
    fermer_navigateur: bool = True    # Fermer le navigateur en quittant le logiciel
    fermer_onglets: bool = True       # Fermer les fenêtres d'une conversation terminée
    delai_reponse: int = 300          # Attente maximale d'une réponse (s)
    delai_entre_messages: int = 3     # Pause entre deux envois (s)

    @classmethod
    def charger(cls, chemin: Path) -> "Reglages":
        """Lit le fichier ; toute valeur absente ou invalide garde son défaut."""
        reglages = cls()
        try:
            donnees = json.loads(chemin.read_text(encoding="utf-8"))
            for champ in fields(cls):
                valeur = donnees.get(champ.name)
                if type(valeur) is type(getattr(reglages, champ.name)):
                    setattr(reglages, champ.name, valeur)
        except FileNotFoundError:
            pass
        except (OSError, ValueError, AttributeError):
            journal.warning("Réglages illisibles : valeurs par défaut utilisées",
                            exc_info=True)
        return reglages

    def enregistrer(self, chemin: Path) -> None:
        ecrire_json(chemin, asdict(self))
