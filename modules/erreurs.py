"""Exceptions propres au programme (une classe par type de problème)."""


class ErreurDuo(Exception):
    """Classe de base de toutes les erreurs prévues par le programme."""


class ErreurNavigateur(ErreurDuo):
    """Connexion à Edge impossible ou onglet introuvable."""


class ErreurConfiguration(ErreurDuo):
    """Le fichier ia.ini est absent ou mal rempli."""


class ErreurEnvoi(ErreurDuo):
    """Le message n'est PAS parti : on peut le renvoyer sans risque."""


class ErreurEnvoiIncertain(ErreurDuo):
    """On a cliqué sur Envoyer mais rien ne le confirme : ne pas renvoyer."""


class ErreurReponse(ErreurDuo):
    """Réponse absente, incomplète (sans balise) ou illisible."""


class ArretDemande(Exception):
    """L'utilisateur veut arrêter. Ce n'est pas une erreur."""
