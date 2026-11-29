"""Dialogue avec UNE interface web : envoyer, attendre, récupérer."""

import logging
import re
import time

from selenium.common.exceptions import WebDriverException

from config import ConfigIA, Parametres

from .banque import BALISE_FIN_CONVERSATION
from .controle import Controleur
from .erreurs import ErreurEnvoi, ErreurEnvoiIncertain, ErreurNavigateur, ErreurReponse
from .navigateurs import Onglet

journal = logging.getLogger("multi_ia.client")

# ---------------------------------------------------------------------------
# Petits scripts JavaScript exécutés dans la page. Lire tout en un seul appel
# évite les erreurs « élément périmé » quand la page se redessine.
# ---------------------------------------------------------------------------

# Premier élément VISIBLE correspondant à la liste de sélecteurs
JS_PREMIER_VISIBLE = """
for (const selecteur of arguments[0]) {
  let elements = [];
  try { elements = document.querySelectorAll(selecteur); } catch (e) { continue; }
  for (const el of elements) {
    if (el.getClientRects().length && getComputedStyle(el).visibility !== 'hidden') {
      return el;
    }
  }
}
return null;
"""

# Fonctions communes : texte d'un bloc, et éléments dont le texte SE TERMINE par la balise
JS_OUTILS = r"""
const lireTexte = el => {
  // Libellés des boutons et textes cachés : ils ne font pas partie de la réponse
  const parasites = new Set(
    Array.from(el.querySelectorAll('button, .sr-only'))
         .map(b => (b.innerText || b.textContent || '').trim())
         .filter(t => t && t.length < 40 && !t.includes('<fin_')));
  return (el.innerText || el.textContent || '').split('\n')
    .filter(ligne => !parasites.has(ligne.trim())).join('\n').trim();
};
const balisesFinales = balise => {
  // La demande de fin ou la ponctuation peuvent suivre la balise
  const apres = /(?:<\s*\/?\s*fin_conversation\s*\/?\s*>|[\s`*.\u200b])+$/i;
  const trouves = [];
  const parcours = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (parcours.nextNode()) {
    const parent = parcours.currentNode.parentElement;
    if (parent && parent.textContent.replace(apres, '').endsWith(balise)
        && !parent.closest('[contenteditable="true"], textarea')) {
      trouves.push(parent);
    }
  }
  return trouves;
};
"""

# Marque tout ce qui est déjà présent AVANT d'envoyer un message
JS_MARQUER = JS_OUTILS + r"""
for (const selecteur of arguments[0]) {
  try {
    document.querySelectorAll(selecteur)
            .forEach(el => el.setAttribute('data-multi-vu', '1'));
  } catch (e) {}
}
balisesFinales(arguments[1]).forEach(el => el.setAttribute('data-multi-vu', '1'));
"""

# Texte et marque de chaque réponse (premier sélecteur qui donne un résultat)
JS_LIRE = JS_OUTILS + r"""
for (const selecteur of arguments[0]) {
  let elements = [];
  try { elements = Array.from(document.querySelectorAll(selecteur)); }
  catch (e) { continue; }
  if (elements.length) {
    return elements.map(el => ({ texte: lireTexte(el), vu: el.hasAttribute('data-multi-vu') }));
  }
}
return [];
"""

# SECOURS sans sélecteur : on part de la balise située APRÈS le message envoyé,
# puis on remonte jusqu'au plus grand bloc qui ne contient pas ce message.
JS_PAR_BALISE = JS_OUTILS + r"""
const [balise, empreinte] = arguments;
const net = t => (t || '').replace(/[\s​﻿`]+/g, '');
const porte = el => !['SCRIPT', 'STYLE'].includes(el.tagName)
  && el.getAttribute('contenteditable') !== 'true'
  && net(el.textContent).includes(empreinte);
let envoye = document.body;   // Dernier élément affichant le message envoyé
let enfant;
while ((enfant = Array.from(envoye.children).reverse().find(porte))) envoye = enfant;
if (!empreinte || envoye === document.body) return '';
const feuille = balisesFinales(balise).filter(el =>
  !el.hasAttribute('data-multi-vu') && !envoye.contains(el)
  && (envoye.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING)).pop();
if (!feuille) return '';
let bloc = feuille;
while (bloc.parentElement && bloc.parentElement !== document.body
       && !bloc.parentElement.contains(envoye)
       && !bloc.parentElement.querySelector('[contenteditable="true"], textarea')) {
  bloc = bloc.parentElement;
}
return lireTexte(bloc);
"""

# Place le curseur dans la zone de saisie et sélectionne l'ancien contenu
JS_SELECTIONNER = """
const el = arguments[0];
el.focus();
if (el.tagName === 'TEXTAREA' || el.tagName === 'INPUT') {
  el.select();
} else {
  const plage = document.createRange();
  plage.selectNodeContents(el);
  const selection = window.getSelection();
  selection.removeAllRanges();
  selection.addRange(plage);
}
"""

JS_CONTENU = """
const el = arguments[0];
return (el.value !== undefined && el.value !== null) ? el.value
       : (el.innerText || el.textContent || '');
"""


# Où se trouve la balise dans la page ? (utilisé par --diagnostic)
JS_LOCALISER = """
const balise = arguments[0];
return Array.from(document.querySelectorAll('body *'))
  .filter(el => !['SCRIPT', 'STYLE'].includes(el.tagName)
    && el.textContent.includes(balise)
    && !Array.from(el.children).some(c => c.textContent.includes(balise)))
  .slice(-3)
  .map(el => {
    const chemin = [];
    for (let e = el; e && e !== document.body && chemin.length < 12; e = e.parentElement) {
      let d = e.tagName.toLowerCase() + (e.id ? '#' + e.id : '');
      for (const a of e.attributes) {
        if (a.name.startsWith('data-') && a.name !== 'data-multi-vu') {
          d += '[' + a.name + '="' + a.value.slice(0, 30) + '"]';
        }
      }
      chemin.unshift(d);
    }
    return chemin.join(' > ');
  });
"""

# Texte toléré après la balise (ex. étiquette d'un document), en caractères
RESTE_TOLERE = 80


# Oubli de la balise : le programme la réclame lui-même
RAPPELS_MAX = 2          # Nombre de rappels avant de se mettre en pause
OUBLI_APRES_STOP = 10.0  # Page figée (s) après disparition du bouton « Arrêter »
OUBLI_SANS_STOP = 45.0   # Idem si ce bouton n'a jamais été vu (plus prudent)

JS_ACTIVITE = "return (document.querySelector('main') || document.body).innerText;"


def motif_balise(balise: str) -> re.Pattern:
    """Balise placée à la FIN du texte (tolère `, *, point ou </balise>)."""
    une = rf"<\s*/?\s*{re.escape(balise)}\s*/?\s*>"
    return re.compile(rf"(?:[`\s]*{une})+[`*_.\s]*$", re.IGNORECASE)


_UNE_FIN = rf"<\s*/?\s*{BALISE_FIN_CONVERSATION}\s*/?\s*>"
# <fin_conversation> collée devant la balise de l'IA, sur la même ligne
MOTIF_FIN_COLLEE = re.compile(rf"{_UNE_FIN}[ \t`*]*\Z", re.IGNORECASE)
# <fin_conversation> en fin de texte, seule sur sa ligne (ou juste après une balise)
MOTIF_FIN_CONVERSATION = re.compile(
    rf"(?:^|\n|(?<=>))[ \t`*]*(?:{_UNE_FIN}[`*_.\s]*)+$", re.IGNORECASE)


def retirer_fin_conversation(texte: str) -> tuple[str, bool]:
    """(texte sans la demande de fin placée au bout, True si elle y était)."""
    trouve = MOTIF_FIN_CONVERSATION.search(texte)
    if not trouve:
        return texte, False
    return texte[:trouve.start()].rstrip(" `\n"), True


def _compact(texte: str) -> str:
    """Texte sans espaces ni caractères invisibles (pour les comparaisons)."""
    return re.sub(r"[\s​﻿]+", "", texte)


class ClientIA:
    """Pilote l'onglet d'une IA donnée."""

    def __init__(self, config: ConfigIA, navigateur: Onglet,
                 parametres: Parametres, controleur: Controleur):
        self.config = config
        self.navigateur = navigateur
        self.p = parametres
        self.controle = controleur
        self._anciens_textes: list[str] = []  # Réponses présentes avant l'envoi
        self._empreinte = ""  # Fin du dernier message envoyé (pour le secours)
        self._sans_balise = ""  # Réponse reçue sans balise, avant un rappel
        self.veut_terminer = False  # La dernière réponse demande la fin
        self._fin = motif_balise(config.balise)
        self._ligne_seule = re.compile(  # Balise seule sur sa ligne
            rf"^[ \t`*]*<\s*/?\s*{re.escape(config.balise)}\s*/?\s*>[ \t`*.]*$",
            re.IGNORECASE | re.MULTILINE)

    @property
    def nom(self) -> str:
        return self.config.nom

    # ----- Accès à la page -------------------------------------------------
    def _js(self, script: str, *arguments):
        return self.navigateur.driver.execute_script(script, *arguments)

    def _visible(self, selecteurs: tuple[str, ...]):
        return self._js(JS_PREMIER_VISIBLE, list(selecteurs))

    def _generation_en_cours(self) -> bool:
        return self._visible(self.config.selecteurs_stop) is not None

    def _lire_reponses(self) -> list[dict]:
        return self._js(JS_LIRE, list(self.config.selecteurs_reponse)) or []

    def _nouvelle_reponse(self) -> str:
        """Nouvelle réponse : par les sélecteurs, sinon en repérant la balise."""
        texte = self._par_selecteurs()
        if self._extraire(texte) is not None:
            return texte
        secours = self._js(JS_PAR_BALISE, self.config.balise_complete, self._empreinte)
        secours = (secours or "").replace("\u200b", "").strip()
        if self._extraire(secours, tolerant=True) is not None:
            return secours
        return texte

    def _par_selecteurs(self) -> str:
        """Texte apparu depuis le dernier envoi (chaîne vide si rien)."""
        reponses = self._lire_reponses()
        # On ne prend que les blocs non marqués situés à la FIN de la page
        nouveaux = []
        for bloc in reversed(reponses):
            if bloc["vu"]:
                break
            nouveaux.insert(0, bloc["texte"])
        if not nouveaux:
            return ""
        redessinee = len(nouveaux) == len(reponses) and self._anciens_textes
        if redessinee:  # Page rechargée : seul le dernier bloc est candidat
            nouveaux = nouveaux[-1:]
        if redessinee or len(reponses) <= len(self._anciens_textes):
            # Anciens messages réaffichés par la page : on les écarte
            nouveaux = [t for t in nouveaux if t not in self._anciens_textes]
        return "\n\n".join(t for t in nouveaux if t).replace("​", "").strip()

    def _attendre_element(self, selecteurs, description: str, delai: float):
        """Attend qu'un élément soit visible (pages lentes à charger)."""
        limite = time.monotonic() + delai
        while True:
            self.controle.verifier_arret()
            element = self._visible(selecteurs)
            if element is not None:
                return element
            if time.monotonic() > limite:
                raise ErreurEnvoi(
                    f"{self.nom} : {description} introuvable. Vérifiez la connexion "
                    "au compte, les fenêtres surgissantes et les réglages avancés de la fiche."
                )
            self.controle.attendre(self.p.intervalle)

    # ----- 1. Envoi --------------------------------------------------------
    def _inserer(self, champ, message: str) -> None:
        """Écrit le message (multiligne et émojis compris) sans le valider."""
        attendu = len(_compact(message))
        for methode in ("cdp", "execCommand"):
            self._js(JS_SELECTIONNER, champ)
            if methode == "cdp":
                # send_keys enverrait à chaque saut de ligne et refuse les émojis
                self.navigateur.driver.execute_cdp_cmd("Input.insertText", {"text": message})
            else:
                self._js("document.execCommand('insertText', false, arguments[0]);", message)
            self.controle.attendre(0.5)
            champ = self._visible(self.config.selecteurs_saisie) or champ
            obtenu = len(_compact(self._js(JS_CONTENU, champ)))
            if attendu * 0.95 <= obtenu <= attendu * 1.05 + 5:
                return
            journal.info("%s : insertion %s incomplète (%d/%d caractères)",
                         self.nom, methode, obtenu, attendu)
        raise ErreurEnvoi(
            f"{self.nom} : le texte n'a pas été inséré correctement (message trop "
            "long ou sélecteur de saisie incorrect)."
        )

    def envoyer_message(self, message: str) -> None:
        """Écrit le message dans l'onglet, l'envoie et vérifie qu'il est parti."""
        clic_effectue = False
        try:
            self.navigateur.activer(self.config)

            # Attendre qu'une éventuelle génération précédente soit terminée
            limite = time.monotonic() + self.p.delai_reponse
            while self._generation_en_cours():
                if time.monotonic() > limite:
                    raise ErreurEnvoi(f"{self.nom} génère toujours un texte.")
                self.controle.attendre(self.p.intervalle)

            champ = self._attendre_element(
                self.config.selecteurs_saisie, "zone de saisie", self.p.delai_chargement)

            # Photographie de la conversation avant l'envoi
            self._anciens_textes = [r["texte"] for r in self._lire_reponses()]
            self._js(JS_MARQUER, list(self.config.selecteurs_reponse),
                     self.config.balise_complete)
            self._empreinte = _compact(message.replace("`", ""))[-40:]

            self._inserer(champ, message)

            # Attendre que le bouton Envoyer devienne actif
            bouton = None
            limite = time.monotonic() + 10
            while time.monotonic() < limite:
                candidat = self._visible(self.config.selecteurs_envoi)
                if (candidat is not None and candidat.is_enabled()
                        and candidat.get_attribute("aria-disabled") != "true"):
                    bouton = candidat
                    break
                self.controle.attendre(0.25)

            self.controle.verifier_arret()
            clic_effectue = True
            if bouton is not None:
                # Clic fait par la page : un clic WebDriver ferait réapparaître
                # la fenêtre réduite
                self._js("arguments[0].click();", bouton)
            else:
                journal.info("%s : bouton absent, validation avec Entrée", self.nom)
                self._js("arguments[0].focus();",
                         self._visible(self.config.selecteurs_saisie))
                self._touche_entree()

            self._confirmer_envoi()
        except (WebDriverException, ErreurNavigateur, AttributeError) as erreur:
            classe = ErreurEnvoiIncertain if clic_effectue else ErreurEnvoi
            raise classe(f"{self.nom} : échec pendant l'envoi ({erreur})") from erreur

    def _touche_entree(self) -> None:
        """Appui sur Entrée sans ramener la fenêtre au premier plan."""
        touche = {"key": "Enter", "code": "Enter", "windowsVirtualKeyCode": 13,
                  "nativeVirtualKeyCode": 13}
        pilote = self.navigateur.driver
        pilote.execute_cdp_cmd("Input.dispatchKeyEvent",
                               {**touche, "type": "keyDown", "text": "\r"})
        pilote.execute_cdp_cmd("Input.dispatchKeyEvent", {**touche, "type": "keyUp"})

    def _confirmer_envoi(self) -> None:
        """Preuve d'envoi : zone vidée, génération lancée ou nouvelle réponse."""
        limite = time.monotonic() + self.p.delai_confirmation
        while time.monotonic() < limite:
            champ = self._visible(self.config.selecteurs_saisie)
            vide = champ is not None and not _compact(self._js(JS_CONTENU, champ))
            if vide or self._generation_en_cours() or self._nouvelle_reponse():
                return
            self.controle.attendre(self.p.intervalle)
        raise ErreurEnvoiIncertain(f"{self.nom} : l'envoi n'est pas confirmé.")

    # ----- Détection de la balise -------------------------------------------
    def _analyser(self, texte: str, tolerant: bool = False) -> tuple[str, bool] | None:
        """(contenu, demande de fin) si la balise termine le texte, sinon None.

        En mode tolérant, une balise seule sur sa ligne peut être suivie de
        quelques caractères d'interface.
        """
        texte, fin_apres = retirer_fin_conversation(texte)  # Placée après la balise
        trouve = self._fin.search(texte)
        if trouve:
            contenu = texte[:trouve.start()]
            collee = MOTIF_FIN_COLLEE.search(texte[:texte.find("<", trouve.start())])
            if collee:  # « Au revoir ! <fin_conversation> <fin_ia> »
                contenu, fin_apres = texte[:collee.start()].rstrip(" `*\n"), True
        else:
            if not tolerant:
                return None
            occurrences = list(self._ligne_seule.finditer(texte))
            if not occurrences or len(texte) - occurrences[-1].end() > RESTE_TOLERE:
                return None
            reste = texte[occurrences[-1].end():]
            fin_apres = fin_apres or BALISE_FIN_CONVERSATION in reste
            contenu = texte[:occurrences[-1].start()].rstrip(" `\n")
        contenu, fin_avant = retirer_fin_conversation(contenu.strip())
        return contenu.strip(), fin_avant or fin_apres

    def _extraire(self, texte: str, tolerant: bool = False) -> str | None:
        """Texte placé avant la balise de fin, ou None si elle n'est pas à la fin."""
        resultat = self._analyser(texte, tolerant)
        return None if resultat is None else resultat[0]

    # ----- 2. Attente ------------------------------------------------------
    def attendre_reponse(self) -> None:
        """Attend une réponse terminée par la balise, stable et sans génération."""
        debut = time.monotonic()
        stable_depuis = debut
        precedent = ""
        prochain_point = debut + 5
        conseil_donne = False
        echecs = 0
        rappels = 0
        vu_stop = False
        page_precedente, page_stable_depuis = None, debut
        self._sans_balise = ""

        while True:
            self.controle.verifier_arret()
            try:
                self.navigateur.activer(self.config)
                texte = self._nouvelle_reponse()
                occupe = self._generation_en_cours()
                page = self._js(JS_ACTIVITE)
                echecs = 0
            except (WebDriverException, ErreurNavigateur) as erreur:
                self.controle.verifier_arret()
                echecs += 1  # Erreur passagère : on tolère quelques essais
                journal.info("%s : lecture impossible (%d) : %s", self.nom, echecs, erreur)
                if echecs >= 10:
                    raise ErreurReponse(f"{self.nom} : onglet illisible ({erreur})") from erreur
                self.controle.attendre(2)
                continue

            maintenant = time.monotonic()
            if texte != precedent:
                precedent, stable_depuis = texte, maintenant
            immobile = maintenant - stable_depuis
            vu_stop = vu_stop or occupe
            if page != page_precedente:  # Quelque chose bouge encore dans la page
                page_precedente, page_stable_depuis = page, maintenant
            calme = maintenant - page_stable_depuis

            # Réponse terminée sans balise : on la réclame à l'IA
            if (rappels < RAPPELS_MAX and not occupe
                    and calme >= (OUBLI_APRES_STOP if vu_stop else OUBLI_SANS_STOP)
                    and self._extraire(texte, tolerant=True) is None
                    and self.controle.en_marche.is_set()  # Rien n'est envoyé en pause
                    and self._saisie_vide()):
                rappels += 1
                self._rappeler_balise(texte, rappels)
                debut = stable_depuis = page_stable_depuis = time.monotonic()
                prochain_point = debut + 5
                precedent, page_precedente = "", None
                vu_stop = conseil_donne = False
                continue

            if texte and self._extraire(texte) is not None:
                if not occupe and immobile >= self.p.delai_stabilite:
                    return
                if immobile >= max(self.p.delai_forcage, self.p.delai_stabilite):
                    journal.warning("%s : réponse acceptée malgré un bouton « Arrêter » "
                                    "visible (vérifiez selecteurs_stop).", self.nom)
                    return
            elif (not occupe and immobile >= max(10, self.p.delai_stabilite)
                    and self._extraire(texte, tolerant=True) is not None):
                journal.info("%s : balise suivie d'un court texte d'interface", self.nom)
                return
            elif texte and not occupe and immobile >= 30 and not conseil_donne:
                conseil_donne = True
                journal.warning(
                    "%s semble avoir terminé SANS la balise. Dans sa fenêtre, "
                    "demandez-lui d'écrire `%s`.", self.nom, self.config.balise_complete)

            if maintenant - debut > self.p.delai_reponse:
                raison = ("aucune nouvelle réponse détectée (selecteurs_reponse ?)"
                          if not texte else "balise de fin absente")
                raise ErreurReponse(f"{self.nom} : délai dépassé, {raison}.")

            if maintenant >= prochain_point:
                self.controle.notifier(
                    f"{self.nom} répond... ({int(maintenant - debut)} s)")
                prochain_point += 5
            self.controle.attendre(self.p.intervalle)

    # ----- Rappel de la balise ----------------------------------------------
    def _saisie_vide(self) -> bool:
        """Faux si un texte attend encore dans la zone de saisie (non envoyé)."""
        try:
            champ = self._visible(self.config.selecteurs_saisie)
            return champ is not None and not _compact(self._js(JS_CONTENU, champ))
        except WebDriverException:
            return False

    def _rappeler_balise(self, texte: str, numero: int) -> None:
        """Demande à l'IA de renvoyer sa réponse, balise comprise."""
        self._sans_balise = texte or self._sans_balise  # Gardée en réserve
        journal.warning("%s a oublié la balise : rappel automatique %d/%d.",
                        self.nom, numero, RAPPELS_MAX)
        self.controle.notifier(f"{self.nom} a oublié la balise : rappel {numero}")
        try:
            self.envoyer_message(
                "Tu as oublié ta balise de fin. Renvoie ta dernière réponse en entier, "
                "directement dans le chat, sans commentaire ni excuse (garde la demande de "
                "fin de conversation si tu l'avais mise), et écris sur la "
                f"dernière ligne `{self.config.balise_complete}`. Fais-le aussi pour "
                "toutes tes prochaines réponses.")
        except (ErreurEnvoi, ErreurEnvoiIncertain) as erreur:
            raise ErreurReponse(f"{self.nom} : le rappel n'a pas pu être envoyé "
                                f"({erreur})") from erreur

    # ----- 3. Récupération --------------------------------------------------
    def recuperer_reponse(self) -> str:
        """Retourne la dernière réponse, débarrassée de sa balise de fin."""
        try:
            self.navigateur.activer(self.config)
            texte = self._nouvelle_reponse()
        except (WebDriverException, ErreurNavigateur) as erreur:
            raise ErreurReponse(f"{self.nom} : lecture impossible ({erreur})") from erreur
        resultat = self._analyser(texte, tolerant=True)
        if resultat is None:
            raise ErreurReponse(f"{self.nom} : réponse incomplète (balise absente).")
        propre, self.veut_terminer = resultat
        if not propre and self._sans_balise:  # L'IA n'a renvoyé que la balise
            propre, avant = retirer_fin_conversation(self._sans_balise)
            self.veut_terminer = self.veut_terminer or avant
        if not propre and self.veut_terminer:
            propre = "(souhaite terminer la conversation)"
        if not propre:
            raise ErreurReponse(f"{self.nom} : la réponse ne contient que la balise.")
        return propre

    # ----- Diagnostic -------------------------------------------------------
    def saisie_disponible(self) -> bool:
        """La zone d'écriture est-elle visible dans la page ?"""
        return self._visible(self.config.selecteurs_saisie) is not None

    def diagnostiquer(self) -> str:
        """Nombre d'éléments trouvés par chaque sélecteur (n'envoie rien)."""
        self.navigateur.activer(self.config)
        lignes = [f"=== {self.nom} : {self.navigateur.driver.current_url}"]
        groupes = {
            "Saisie": self.config.selecteurs_saisie,
            "Envoi (souvent absent si la zone est vide)": self.config.selecteurs_envoi,
            "Arrêt (présent pendant la génération)": self.config.selecteurs_stop,
            "Réponses (0 dans une discussion vide)": self.config.selecteurs_reponse,
        }
        for titre, selecteurs in groupes.items():
            lignes.append(f"  {titre}")
            for selecteur in selecteurs:
                nombre = self._js(
                    "try { return document.querySelectorAll(arguments[0]).length; }"
                    "catch (e) { return -1; }", selecteur)
                etat = "INVALIDE" if nombre < 0 else f"{nombre} élément(s)"
                lignes.append(f"    [{etat:>12}]  {selecteur}")
        lignes.append(f"  Emplacement de {self.config.balise_complete} dans la page")
        chemins = self._js(JS_LOCALISER, self.config.balise_complete)
        lignes += [f"    {chemin}" for chemin in chemins or ["introuvable"]]
        return "\n".join(lignes)
