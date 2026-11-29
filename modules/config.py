"""Configuration technique du moteur.

Les IA et leurs liens se choisissent dans le logiciel (onglet « Banque d'IA »).

Ce fichier contient les sélecteurs CSS des sites les plus connus. Chaque liste est
essayée DANS L'ORDRE. Pour corriger un sélecteur sans modifier ce fichier, utilisez
les champs avancés de la fiche dans la banque d'IA.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class ConfigIA:
    """Tout ce qui distingue une IA d'une autre."""

    nom: str                          # Nom affiché dans la console et le JSON
    motifs_url: tuple[str, ...]       # Début de l'adresse (sans https:// ni www.)
    balise: str                       # Balise de fin, sans les chevrons
    selecteurs_saisie: tuple[str, ...]   # Zone où l'on écrit le message
    selecteurs_envoi: tuple[str, ...]    # Bouton « Envoyer »
    selecteurs_stop: tuple[str, ...]     # Bouton « Arrêter » (visible pendant la génération)
    selecteurs_reponse: tuple[str, ...]  # Blocs contenant UNIQUEMENT les réponses de l'IA

    @property
    def balise_complete(self) -> str:
        """Balise avec ses chevrons, ex. <fin_chatgpt>."""
        return f"<{self.balise}>"


@dataclass
class Parametres:
    """Réglages d'une conversation."""

    delai_chargement: float = 30.0    # Attente max. d'un élément de la page (s)
    delai_reponse: float = 300.0      # Attente max. d'une réponse complète (s)
    delai_stabilite: float = 3.0      # Le texte doit rester inchangé ce temps-là (s)
    delai_forcage: float = 30.0       # Balise présente et texte figé : on accepte même
                                      # si un bouton « Arrêter » semble encore visible
    delai_confirmation: float = 15.0  # Attente max. de la preuve qu'un message est parti
    intervalle: float = 0.5           # Fréquence de lecture de la page (s)
    delai_entre_messages: float = 3.0  # Pause de politesse entre deux envois (s)
    tours_min: int = 0                # 0 = aucun ; 1 tour = une réponse de chaque IA
    tours_max: int = 0                # 0 = illimité
    fin_par_ia: bool = True           # Les IA peuvent terminer avec <fin_conversation>


# ---------------------------------------------------------------------------
# Sélecteurs HTML : susceptibles de changer sans préavis !
# ---------------------------------------------------------------------------
IA_DISPONIBLES: dict[str, ConfigIA] = {
    "chatgpt": ConfigIA(
        nom="ChatGPT",
        motifs_url=("chatgpt.com", "chat.openai.com"),
        balise="fin_chatgpt",
        selecteurs_saisie=(
            "#prompt-textarea[contenteditable='true']",
            "#prompt-textarea",
            "textarea[data-id='root']",
            "form div[contenteditable='true']",
        ),
        selecteurs_envoi=(
            "button[data-testid='send-button']",
            "#composer-submit-button:not([data-testid='stop-button'])",
            "button[aria-label*='Send']",
            "button[aria-label*='Envoyer']",
        ),
        selecteurs_stop=(
            "button[data-testid='stop-button']",
            "button[aria-label*='Stop streaming']",
            "button[aria-label*='Arrêter']",
        ),
        selecteurs_reponse=(
            # Tour complet : inclut le texte placé dans un « document » ChatGPT
            "[data-turn='assistant']",
            "[data-message-author-role='assistant']",
        ),
    ),
    "gemini": ConfigIA(
        nom="Gemini",
        motifs_url=("gemini.google.com",),
        balise="fin_gemini",
        selecteurs_saisie=(
            "rich-textarea div.ql-editor[contenteditable='true']",
            "div.ql-editor[contenteditable='true']",
            "rich-textarea [contenteditable='true']",
        ),
        selecteurs_envoi=(
            "button.send-button:not(.stop)",
            "button[aria-label*='Envoyer']:not(.stop)",
            "button[aria-label*='Send message']:not(.stop)",
        ),
        selecteurs_stop=(
            "button.send-button.stop",
            "button[aria-label*='Arrêter']",
            "button[aria-label*='Stop']",
        ),
        selecteurs_reponse=(
            "model-response message-content",
            "message-content",
            "model-response",
        ),
    ),
    # Ces profils sont reconnus automatiquement d'après le lien d'une fiche.
}
