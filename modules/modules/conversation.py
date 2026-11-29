"""Orchestration : qui parle, quand, et quand la conversation s'arrête."""

import logging

from config import Parametres

from .banque import BALISE_FIN_CONVERSATION
from .client_ia import ClientIA
from .controle import Controleur
from .erreurs import (ArretDemande, ErreurEnvoi, ErreurEnvoiIncertain, ErreurMultiIA,
                      ErreurReponse)
from .historique import Historique

journal = logging.getLogger("multi_ia.conversation")

PROGRAMME = "Programme"
FIN = f"<{BALISE_FIN_CONVERSATION}>"


def message_initial(ia: ClientIA, autres: list[ClientIA], sujet: str,
                    p: Parametres) -> str:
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
    duree = []
    if p.tours_min:
        duree.append(f"au minimum {p.tours_min} tour(s)")
    if p.tours_max:
        duree.append(f"au maximum {p.tours_max} tour(s)")
    regles = f"Durée prévue : {' et '.join(duree)}.\n\n" if duree else ""
    if p.fin_par_ia:
        apres = f" à partir du tour {p.tours_min}" if p.tours_min > 1 else ""
        regles += (
            f"Fin de conversation : quand tu estimes que la discussion est vraiment "
            f"terminée{apres}, ajoute `{FIN}` seul sur la ligne juste avant ta balise. "
            "La conversation s'arrête quand tous les participants l'ont mise à leur "
            "dernier tour. Ne l'écris pour aucune autre raison.\n\n")
    return (
        f"Tu es {ia.nom} et tu vas participer à une conversation avec {partenaires}. "
        "Un programme relaiera les messages entre les participants, à tour de rôle.\n\n"
        f"{theme}\n\n{regles}"
        "Règle : Chaque réponse doit obligatoirement se terminer par une balise "
        f"unique. Ta balise est `{ia.config.balise_complete}`. Écris-la seule sur la "
        "dernière ligne, entourée d'accents graves pour qu'elle reste visible, et ne "
        "l'écris nulle part ailleurs.\n\n"
        "Écris toujours directement dans le chat, en texte normal : ne crée jamais de "
        "document, de canevas, de bloc de rédaction ni de bloc de code.\n\n"
        "Reste concis. Pour l'instant, réponds seulement « Prêt », puis ta balise."
    )


def message_relais(recus: list[tuple[str, str]], destinataire: ClientIA,
                   veulent_finir: list[str] = ()) -> str:
    """Regroupe les messages (auteur, texte) arrivés depuis son dernier tour."""
    corps = "\n\n".join(f"Message de {auteur} :\n\n{texte}" for auteur, texte in recus)
    if veulent_finir:
        corps += (f"\n\n(Souhaite(nt) terminer la conversation : "
                  f"{', '.join(veulent_finir)}. Si tu es d'accord, réponds puis ajoute "
                  f"`{FIN}` avant ta balise.)")
    return (
        f"{corps}\n\n"
        "(Réponds directement dans le chat, sans créer de document. Obligatoire, même "
        "pour une réponse courte, sinon ton message ne sera pas transmis : termine "
        f"par `{destinataire.config.balise_complete}`.)"
    )


class Conversation:
    """Fait dialoguer les IA à tour de rôle (la première de la liste commence)."""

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
            self.controle.notifier(f"Envoi à {ia.nom}")
            try:
                ia.envoyer_message(message)
                break
            except ErreurEnvoiIncertain as erreur:
                journal.error("%s", erreur, exc_info=True)
                self.controle.pause_sur_erreur(
                    f"{erreur}\nAffichez le navigateur : si le message n'est pas parti "
                    f"chez {ia.nom}, cliquez sur Envoyer. Puis « Reprendre ».")
                break
            except ErreurEnvoi as erreur:
                journal.error("%s", erreur, exc_info=True)
                self.controle.pause_sur_erreur(
                    f"{erreur}\nAffichez le navigateur, corrigez (connexion au compte, "
                    "fenêtre surgissante...), puis « Reprendre » : l'envoi sera retenté.")

        self.historique.ajouter(PROGRAMME, ia.nom, genre, message, tour)

        # --- Attente et récupération ---
        while True:
            self.controle.notifier(f"{ia.nom} répond...")
            try:
                ia.attendre_reponse()
                reponse = ia.recuperer_reponse()
                break
            except ErreurReponse as erreur:
                journal.error("%s", erreur, exc_info=True)
                self.controle.pause_sur_erreur(
                    f"{erreur}\nAffichez le navigateur (au besoin, demandez à {ia.nom} "
                    f"d'écrire {ia.config.balise_complete}), puis « Reprendre ».")

        autres = ", ".join(a.nom for a in self.ias if a is not ia)
        destinataire = PROGRAMME if genre == "instruction" else autres
        self.historique.ajouter(ia.nom, destinataire, "reponse", reponse, tour,
                                ia.veut_terminer and genre == "relais")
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
                self._echanger(ia, message_initial(ia, autres, sujet, self.p),
                               "instruction", 0)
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
            votes = {ia.nom: False for ia in self.ias}  # Veut terminer ?
            numero = 0  # Nombre de réponses déjà obtenues
            while not self.controle.fin_demandee.is_set():
                if self.p.tours_max and numero >= nombre * self.p.tours_max:
                    motif = "nombre maximal de tours atteint"
                    return motif
                ia = self.ias[numero % nombre]
                tour = numero // nombre + 1
                if numero:
                    veulent = [nom for nom, vote in votes.items() if vote and nom != ia.nom]
                    message = message_relais(en_attente[ia.nom], ia, veulent)
                reponse = self._echanger(ia, message, "relais", tour)
                en_attente[ia.nom] = []
                for autre in self.ias:
                    if autre is not ia:
                        en_attente[autre.nom].append((ia.nom, reponse))
                numero += 1

                # La demande de fin ne compte qu'à partir du minimum de tours
                votes[ia.nom] = (self.p.fin_par_ia and ia.veut_terminer
                                 and tour >= self.p.tours_min)
                if all(votes.values()):
                    motif = "toutes les IA ont terminé la conversation"
                    return motif
                if not self.p.tours_max or numero < nombre * self.p.tours_max:
                    self.controle.attendre(self.p.delai_entre_messages)

            motif = "arrêt après la réponse en cours (demandé par l'utilisateur)"
        except (ArretDemande, KeyboardInterrupt):
            motif = "arrêt demandé par l'utilisateur"
        except ErreurMultiIA as erreur:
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
