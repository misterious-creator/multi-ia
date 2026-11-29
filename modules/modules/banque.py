"""Banque d'IA : la liste des services, modifiable dans le logiciel."""

import json
import logging
import re
import unicodedata
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from urllib.parse import urlparse

from config import IA_DISPONIBLES, ConfigIA

from .chemins import ecrire_json
from .erreurs import ErreurConfiguration

journal = logging.getLogger("multi_ia.banque")

BALISE_FIN_CONVERSATION = "fin_conversation"

# Sélecteurs essayés pour un site absent de config.py. Les réponses sont alors
# repérées grâce à la balise de fin (aucun sélecteur nécessaire).
SAISIE_GENERIQUE = (
    "textarea:not([readonly])",
    "div[contenteditable='true']",
    "[role='textbox']",
)
ENVOI_GENERIQUE = (  # S'il n'y en a aucun, la touche Entrée est utilisée
    "button[aria-label='Send']",
    "button[aria-label='Send message']",
    "button[aria-label='Send Message']",
    "button[aria-label='Submit']",
    "button[aria-label='Envoyer']",
    "button[aria-label='Envoyer le message']",
)
STOP_GENERIQUE = ("button[aria-label*='Stop']", "button[aria-label*='Arrêter']")


@dataclass
class Fiche:
    """Une IA de la banque. Les sélecteurs sont facultatifs."""

    nom: str
    lien: str
    saisie: str = ""
    envoi: str = ""
    stop: str = ""
    reponse: str = ""


FICHES_PAR_DEFAUT = (
    Fiche("Copilot", "https://copilot.com/"),
    Fiche("ChatGPT", "https://chatgpt.com/"),
    Fiche("Gemini", "https://gemini.google.com/app"),
    Fiche("Claude", "https://claude.ai/new"),
    Fiche("Z.ai", "https://chat.z.ai/"),
    Fiche("Perplexity", "https://www.perplexity.ai/"),
    Fiche("Meta AI", "https://www.meta.ai/"),
    Fiche("Grok", "https://grok.com/"),
    Fiche("Duck.ai", "https://duck.ai/"),
    Fiche("DeepSeek", "https://chat.deepseek.com/"),
    Fiche("Le Chat", "https://chat.mistral.ai/chat"),
)

# Sites qui peuvent renvoyer vers une autre adresse : leurs fenêtres restent reconnues.
DOMAINES_LIES = (
    ("copilot.com", "copilot.microsoft.com"),
    ("duck.ai", "duckduckgo.com"),
)


def url_correspond(url: str, motifs: tuple[str, ...]) -> bool:
    """Vrai si l'adresse COMMENCE par l'un des motifs (domaine + chemin)."""
    try:
        morceaux = urlparse(url)
        hote = (morceaux.hostname or "").removeprefix("www.")
    except ValueError:
        return False
    if morceaux.scheme not in ("http", "https"):
        return False
    cible = f"{hote}{morceaux.path or '/'}"
    return any(cible == m or cible.startswith(m.rstrip("/") + "/") for m in motifs)


def nom_de_balise(nom: str) -> str:
    """Transforme un nom en balise : « Le Chat » -> fin_le_chat."""
    simple = unicodedata.normalize("NFKD", nom).encode("ascii", "ignore").decode()
    simple = re.sub(r"[^a-z0-9]+", "_", simple.lower()).strip("_")
    return f"fin_{simple or 'ia'}"


def verifier_fiche(fiche: Fiche) -> None:
    """Refuse une fiche incomplète, avec un message compréhensible."""
    if not fiche.nom.strip():
        raise ErreurConfiguration("Donnez un nom à cette IA.")
    try:
        adresse = urlparse(fiche.lien)
        valide = adresse.scheme in ("http", "https") and bool(adresse.hostname)
    except ValueError:
        valide = False
    if not valide:
        raise ErreurConfiguration("Le lien doit ressembler à https://exemple.com/")


def construire_config(fiche: Fiche) -> ConfigIA:
    """Transforme une fiche en configuration utilisable par le moteur."""
    verifier_fiche(fiche)
    hote = (urlparse(fiche.lien).hostname or "").removeprefix("www.")
    connu = next((c for c in IA_DISPONIBLES.values()
                  if url_correspond(fiche.lien, c.motifs_url)), None)
    if connu:  # Site connu : sélecteurs de config.py
        balise = connu.balise if fiche.nom == connu.nom else nom_de_balise(fiche.nom)
        config = replace(connu, nom=fiche.nom, balise=balise)
    else:
        domaines = next((g for g in DOMAINES_LIES if hote in g), (hote,))
        config = ConfigIA(
            nom=fiche.nom, motifs_url=domaines, balise=nom_de_balise(fiche.nom),
            selecteurs_saisie=SAISIE_GENERIQUE, selecteurs_envoi=ENVOI_GENERIQUE,
            selecteurs_stop=STOP_GENERIQUE, selecteurs_reponse=())
    ajouts = {}  # Les sélecteurs saisis par l'utilisateur passent en premier
    for option in ("saisie", "envoi", "stop", "reponse"):
        valeur = getattr(fiche, option).strip()
        if valeur:
            champ = f"selecteurs_{option}"
            ajouts[champ] = (valeur, *getattr(config, champ))
    return replace(config, **ajouts)


def configurer_participants(fiches: list[Fiche]) -> list[tuple[ConfigIA, str]]:
    """Configurations d'une conversation, avec des balises toutes différentes."""
    if len(fiches) < 2:
        raise ErreurConfiguration("Choisissez au moins deux IA.")
    if len({f.nom.casefold() for f in fiches}) != len(fiches):
        raise ErreurConfiguration("Chaque IA ne peut participer qu'une fois.")
    resultat, prises = [], {BALISE_FIN_CONVERSATION}  # Balise réservée
    for fiche in fiches:
        config = construire_config(fiche)
        balise, suffixe = config.balise, 2
        while balise in prises:
            balise, suffixe = f"{config.balise}_{suffixe}", suffixe + 1
        prises.add(balise)
        resultat.append((replace(config, balise=balise), fiche.lien))
    return resultat


class Banque:
    """Liste de fiches enregistrée dans banque_ia.json."""

    def __init__(self, chemin: Path):
        self.chemin = chemin
        self.fiches: list[Fiche] = []
        self.avertissement = ""
        self._charger()

    def _charger(self) -> None:
        try:
            donnees = json.loads(self.chemin.read_text(encoding="utf-8"))
            self.fiches = [Fiche(**element) for element in donnees]
        except FileNotFoundError:
            self.fiches = [replace(f) for f in FICHES_PAR_DEFAUT]
            self._enregistrer()
        except (OSError, ValueError, TypeError) as erreur:
            # Le fichier abîmé est conservé pour pouvoir être réparé
            copie = self.chemin.with_suffix(".illisible.json")
            try:
                self.chemin.replace(copie)
            except OSError:
                pass
            journal.warning("Banque illisible : %s", erreur)
            self.avertissement = (f"La banque d'IA était illisible ; elle est conservée "
                                  f"dans {copie.name} et la liste par défaut est chargée.")
            self.fiches = [replace(f) for f in FICHES_PAR_DEFAUT]
            self._enregistrer()

    def _enregistrer(self) -> None:
        ecrire_json(self.chemin, [asdict(f) for f in self.fiches])

    def trouver(self, nom: str) -> Fiche | None:
        return next((f for f in self.fiches if f.nom == nom), None)

    def sauvegarder_fiche(self, fiche: Fiche, ancien_nom: str | None = None) -> None:
        """Ajoute une fiche, ou remplace celle appelée ancien_nom."""
        fiche = Fiche(**{cle: valeur.strip() for cle, valeur in asdict(fiche).items()})
        verifier_fiche(fiche)
        for autre in self.fiches:
            if autre.nom != ancien_nom and autre.nom.casefold() == fiche.nom.casefold():
                raise ErreurConfiguration(f"Une IA appelée « {autre.nom} » existe déjà.")
        ancienne = self.trouver(ancien_nom) if ancien_nom else None
        if ancienne:
            self.fiches[self.fiches.index(ancienne)] = fiche
        else:
            self.fiches.append(fiche)
        self._enregistrer()

    def supprimer(self, nom: str) -> None:
        self.fiches = [f for f in self.fiches if f.nom != nom]
        self._enregistrer()
