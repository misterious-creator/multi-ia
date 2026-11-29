"""Orchestration : qui parle, quand, et que faire en cas de problème."""

import logging

from config import Parametres

from .client_ia import ClientIA
from .controle import Controleur
from .erreurs import (ArretDemande, ErreurDuo, ErreurEnvoi, ErreurEnvoiIncertain,
                      ErreurReponse)
from .historique import Historique

journal = logging.getLogger("duo_ia.conversation")

PROGRAMME = "Programme"


def message_initial(ia: ClientIA, autres: list[ClientIA], sujet: str) -> str:
    """Texte de départ envoyé à CHAQUE IA (sujet vide = libre)."""
    if sujet:
        theme = f"Sujet de la conversation : {sujet}"
    else:
        theme = (
            "La conversation est libre : aucun sujet n'est imposé. Laisse-la évoluer "
            "naturellement, donne ton avis, relance avec des idées ou des questions "
            "et évite les politesses répétitives."
        )
    noms = ", ".join(a.nom for a in autres)
    partenaires = f"une autre IA, {noms}" if len(autres) == 1 else f"d'autres IA : {noms}"
    return (
        f"Tu es {ia.nom} et tu vas participer à une conversation avec {partenaires}. "
        "Un programme relaiera les messages entre les participants, à tour de rôle.\n\n"
        f"{theme}\n\n"
        "Règle : Chaque réponse doit obligatoirement se terminer par une balise "
        f"unique. Ta balise est `{ia.config.balise_complete}`. Écris-la seule sur la "
        "dernière ligne, entourée d'accents graves pour qu'elle reste visible, et ne "
        "l'écris nulle part ailleurs.\n\n"
        "Écris toujours directement dans le chat, en texte normal : ne crée jamais de "
        "document, de canevas, de bloc de rédaction ni de bloc de code.\n\n"
        "Reste concis. Pour l'instant, réponds seulement « Prêt », puis ta balise."
    )


def message_relais(recus: list[tuple[str, str]], destinataire: ClientIA) -> str:
    """Regroupe les messages (auteur, texte) arrivés depuis son dernier tour."""
    corps = "\n\n".join(f"Message de {auteur} :\n\n{texte}" for auteur, texte in recus)
    return (
        f"{corps}\n\n"
        "(Réponds directement dans le chat, sans créer de document, puis termine "
        f"par `{destinataire.config.balise_complete}`.)"
    )


def afficher(auteur: str, destinataire: str, texte: str, tour: int) -> None:
    """Affiche un échange dans la console."""
    titre = f" Tour {tour} | {auteur} → {destinataire} " if tour else \
            f" Préparation | {auteur} → {destinataire} "
    print(f"\n{titre:=^72}\n{texte}\n", flush=True)


class Conversation:
    """Fait dialoguer deux clients ou plus, à tour de rôle (le premier commence)."""

    def __init__(self, clients: list[ClientIA], historique: Historique,
                 controleur: Controleur, parametres: Parametres):
        self.ias = tuple(clients)
        self.historique = historique
        self.controle = controleur
        self.p = parametres

    def _echanger(self, ia: ClientIA, message: str, genre: str, tour: int) -> str:
        """Envoie un message, attend la réponse et enregistre les deux."""
        # --- Envoi (répété uniquement s'il est certain que rien n'est parti) ---
        while True:
            self.controle.point_de_controle()
            try:
                ia.envoyer_message(message)
                break
            except ErreurEnvoiIncertain as erreur:
                journal.error("%s", erreur, exc_info=True)
                self.controle.pause_sur_erreur(
                    f"Regardez l'onglet {ia.nom} : si le message n'est pas parti, "
                    "cliquez vous-même sur Envoyer.")
                break
            except ErreurEnvoi as erreur:
                journal.error("%s", erreur, exc_info=True)
                self.controle.pause_sur_erreur(
                    f"Corrigez le problème dans l'onglet {ia.nom} ; l'envoi sera retenté.")

        self.historique.ajouter(PROGRAMME, ia.nom, genre, message, tour)
        if genre == "instruction":
            afficher(PROGRAMME, ia.nom, message, tour)

        # --- Attente et récupération ---
        while True:
            try:
                ia.attendre_reponse()
                reponse = ia.recuperer_reponse()
                break
            except ErreurReponse as erreur:
                journal.error("%s", erreur, exc_info=True)
                self.controle.pause_sur_erreur(
                    f"Vérifiez l'onglet {ia.nom} (au besoin, demandez-lui d'écrire "
                    f"`{ia.config.balise_complete}`) ; l'attente reprendra.")

        autres = ", ".join(a.nom for a in self.ias if a is not ia)
        destinataire = PROGRAMME if genre == "instruction" else autres
        self.historique.ajouter(ia.nom, destinataire, "reponse", reponse, tour)
        afficher(ia.nom, destinataire, reponse, tour)
        return reponse

    def boucle_principale(self, sujet: str = "") -> str:
        """Déroule la conversation et retourne le motif de son arrêt."""
        motif = "erreur inattendue"
        try:
            nombre = len(self.ias)
            premier = self.ias[0]

            # Étape 1 : texte initial à toutes les IA
            for ia in self.ias:
                if self.controle.fin_demandee.is_set():
                    raise ArretDemande
                autres = [a for a in self.ias if a is not ia]
                self._echanger(ia, message_initial(ia, autres, sujet), "instruction", 0)
                self.controle.attendre(self.p.delai_entre_messages)

            # Étape 2 : la première IA ouvre la discussion
            ouverture = "sur le sujet donné" if sujet else "comme tu le souhaites"
            message = (
                f"La conversation commence. Ouvre la discussion {ouverture}. "
                "Réponds directement dans le chat, sans créer de document, "
                f"et termine par `{premier.config.balise_complete}`."
            )

            # Étape 3 : à tour de rôle. Chaque IA a sa boîte de messages en attente
            en_attente = {ia.nom: [] for ia in self.ias}
            numero = 0  # Nombre de réponses déjà obtenues
            while not self.controle.fin_demandee.is_set():
                if self.p.tours_max and numero >= nombre * self.p.tours_max:
                    motif = "limite de tours atteinte"
                    return motif
                ia = self.ias[numero % nombre]
                if numero:
                    message = message_relais(en_attente[ia.nom], ia)
                reponse = self._echanger(ia, message, "relais", numero // nombre + 1)
                en_attente[ia.nom] = []
                for autre in self.ias:
                    if autre is not ia:
                        en_attente[autre.nom].append((ia.nom, reponse))
                numero += 1
                if not self.p.tours_max or numero < nombre * self.p.tours_max:
                    self.controle.attendre(self.p.delai_entre_messages)

            motif = "arrêt demandé par l'utilisateur (Q)"
        except (ArretDemande, KeyboardInterrupt):
            motif = "arrêt demandé par l'utilisateur"
        except ErreurDuo as erreur:
            journal.error("%s", erreur)
            motif = f"erreur : {erreur}"
        except Exception as erreur:
            if self.controle.arret.is_set():  # Erreur provoquée par l'interruption
                motif = "arrêt demandé par l'utilisateur"
            else:
                journal.exception("Erreur inattendue")
                motif = f"erreur inattendue : {erreur}"
        finally:
            self.historique.terminer(motif)  # Toujours sauvegarder
        return motif
