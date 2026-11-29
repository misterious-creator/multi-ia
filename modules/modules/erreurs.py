"""Exceptions propres au programme (une classe par type de problème)."""


class ErreurMultiIA(Exception):
    """Classe de base de toutes les erreurs prévues par le programme."""


class ErreurNavigateur(ErreurMultiIA):
    """Navigateur injoignable ou fenêtre introuvable."""


class ErreurConfiguration(ErreurMultiIA):
    """Une fiche d'IA ou un réglage est incomplet."""


class ErreurEnvoi(ErreurMultiIA):
    """Le message n'est PAS parti : on peut le renvoyer sans risque."""


class ErreurEnvoiIncertain(ErreurMultiIA):
    """On a cliqué sur Envoyer mais rien ne le confirme : ne pas renvoyer."""


class ErreurReponse(ErreurMultiIA):
    """Réponse absente, incomplète (sans balise) ou illisible."""


class ArretDemande(Exception):
    """L'utilisateur veut arrêter. Ce n'est pas une erreur."""
