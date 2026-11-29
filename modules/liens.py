"""Lecture de ia.ini : quelles IA utiliser, et à quelle adresse."""

import configparser
import re
import unicodedata
from dataclasses import replace
from urllib.parse import urlparse

from config import IA_DISPONIBLES, ConfigIA

from .erreurs import ErreurConfiguration
from .navigateur import url_correspond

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
STOP_GENERIQUE = (
    "button[aria-label*='Stop']",
    "button[aria-label*='Arrêter']",
)

# Nom d'une option dans ia.ini -> champ de ConfigIA
OPTIONS_SELECTEURS = {
    "saisie": "selecteurs_saisie",
    "envoi": "selecteurs_envoi",
    "stop": "selecteurs_stop",
    "reponse": "selecteurs_reponse",
}


def _balise(nom: str) -> str:
    """Transforme un nom en balise : « Le Chat » -> fin_le_chat."""
    simple = unicodedata.normalize("NFKD", nom).encode("ascii", "ignore").decode()
    simple = re.sub(r"[^a-z0-9]+", "_", simple.lower()).strip("_")
    return f"fin_{simple or 'ia'}"


def _construire(section: configparser.SectionProxy) -> tuple[ConfigIA, str]:
    """Crée la configuration d'une IA à partir de sa section."""
    lien = section.get("lien", "").strip().strip('"')
    try:
        adresse = urlparse(lien)
        hote = (adresse.hostname or "").removeprefix("www.")
    except ValueError:
        hote, adresse = "", urlparse("")
    if adresse.scheme not in ("http", "https") or not hote:
        raise ErreurConfiguration(
            f"ia.ini, [{section.name}] : « lien » doit ressembler à https://exemple.com/")

    # Site connu (config.py) : on reprend ses sélecteurs et sa balise
    connu = next((c for c in IA_DISPONIBLES.values()
                  if url_correspond(lien, c.motifs_url)), None)
    nom = section.get("nom", "").strip() or (connu.nom if connu else hote)
    config = replace(connu, nom=nom) if connu else ConfigIA(
        nom=nom, motifs_url=(hote,), balise=_balise(nom),
        selecteurs_saisie=SAISIE_GENERIQUE, selecteurs_envoi=ENVOI_GENERIQUE,
        selecteurs_stop=STOP_GENERIQUE, selecteurs_reponse=())

    # Les sélecteurs écrits dans ia.ini sont essayés en premier
    ajouts = {}
    for option, champ in OPTIONS_SELECTEURS.items():
        valeur = section.get(option, "").strip()
        if valeur:
            ajouts[champ] = (valeur, *getattr(config, champ))
    return replace(config, **ajouts), lien


def charger_ia(chemin: str) -> list[tuple[ConfigIA, str]]:
    """Retourne [(configuration, lien)] pour chaque section [iaN]."""
    lecteur = configparser.ConfigParser(interpolation=None)  # % autorisé dans les liens
    try:
        with open(chemin, encoding="utf-8-sig") as fichier:  # Accepte le Bloc-notes
            lecteur.read_file(fichier)
    except FileNotFoundError as erreur:
        raise ErreurConfiguration(f"Fichier des liens introuvable : {chemin}") from erreur
    except UnicodeDecodeError as erreur:
        raise ErreurConfiguration("Enregistrez ia.ini au format UTF-8.") from erreur
    except (configparser.Error, OSError) as erreur:
        raise ErreurConfiguration(f"ia.ini est illisible : {erreur}") from erreur

    # Toutes les sections [ia1], [ia2], [ia3]... dans l'ordre des numéros
    sections = sorted(
        (s for s in lecteur.sections() if re.fullmatch(r"ia\d+", s)),
        key=lambda s: int(s[2:]))
    if len(sections) < 2:
        raise ErreurConfiguration("ia.ini : il faut au moins deux sections [ia1] et [ia2].")

    ias: list[tuple[ConfigIA, str]] = []
    for section in sections:
        config, lien = _construire(lecteur[section])
        for autre, autre_lien in ias:  # Comparaison avec les précédentes
            if (url_correspond(lien, autre.motifs_url)
                    or url_correspond(autre_lien, config.motifs_url)):
                raise ErreurConfiguration(
                    f"ia.ini, [{section}] : chaque IA doit être sur un site différent.")
            if config.nom.casefold() == autre.nom.casefold():
                raise ErreurConfiguration(
                    f"ia.ini, [{section}] : chaque IA doit avoir un nom différent.")
        prises = {c.balise for c, _ in ias}
        balise, suffixe = config.balise, 2
        while balise in prises:  # Deux balises ne doivent jamais être identiques
            balise, suffixe = f"{config.balise}_{suffixe}", suffixe + 1
        ias.append((replace(config, balise=balise), lien))
    return ias
