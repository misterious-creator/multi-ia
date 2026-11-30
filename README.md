# Multi IA

Logiciel de bureau qui fait dialoguer plusieurs IA à travers leurs sites web.
Windows, macOS et Linux.

## Démarrage

Il faut Python 3.10 ou plus récent et un navigateur compatible : Edge, Chrome, Brave,
Chromium ou Vivaldi. Dans le dossier `multi_ia` :

    python -m pip install -r requirements.txt
    python main.py

* macOS / Linux : utilisez `python3`, de préférence dans un environnement virtuel
  (`python3 -m venv .venv` puis `source .venv/bin/activate`).
* Linux : Tkinter peut manquer (`sudo apt install python3-tk`).
* Aucun fichier `.bat` n'est nécessaire.

**Logo** : placez votre fichier `logo.ico` à côté de `main.py`. Il apparaît dans l'en-tête,
la fenêtre et la barre des tâches (le Dock de macOS peut garder l'icône de Python tant que
le logiciel n'est pas compilé).

## Première utilisation

1. **Vérification** : l'onglet s'actualise au démarrage. « Vérifier aussi le pilote » ouvre
   le navigateur et teste la connexion Selenium.
2. **Banque d'IA** : ajoutez, modifiez ou supprimez des services (nom et lien).
   Par défaut : Copilot, ChatGPT, Gemini, Claude, Z.ai, Perplexity, Meta AI, Grok, Duck.ai,
   DeepSeek et Le Chat. Cette liste par défaut est copiée au premier lancement ; ensuite,
   vos modifications sont conservées.
3. **Comptes et navigateur** : sélectionnez des IA, « Ouvrir le navigateur pour me
   connecter », connectez-vous, puis « J'ai terminé : cacher le navigateur ».
4. **Nouvelle conversation** : sujet (facultatif), participants et ordre de parole,
   minimum et maximum de tours, puis « Démarrer ».
5. **Conversations** : suivez les échanges, mettez en pause, arrêtez, relisez les anciennes.

## Fonctionnement

* Chaque conversation ouvre **ses propres fenêtres**, donc de nouvelles discussions. Plusieurs
  conversations peuvent tourner en même temps (attention aux quotas de vos comptes).
* « Cacher » signifie **réduire** les fenêtres : leur icône peut rester dans la barre des
  tâches. Si une réponse n'avance plus quand le navigateur est caché, montrez-le, ou
  décochez l'option dans les réglages.
* Un tour = une réponse de chaque IA. La préparation (« Prêt ») ne compte pas.
* **Fin par les IA** : la conversation s'arrête quand toutes ont écrit `<fin_conversation>`
  à leur dernier tour. Avant le minimum de tours, ces demandes sont ignorées. Le maximum
  arrête toujours la conversation. 0 signifie aucun minimum / aucun maximum.
* **Balise oubliée** : le programme la réclame automatiquement (2 rappels au maximum).
* **Problème** : la conversation se met en pause et affiche quoi faire. Montrez le
  navigateur, corrigez, puis « Reprendre ».

## Navigateur

Le navigateur par défaut est utilisé s'il est compatible. Firefox et Safari ne le sont pas :
un autre navigateur installé est alors choisi (indiqué dans « Vérification »).

Le logiciel emploie un **profil séparé** : les navigateurs récents interdisent le pilotage
de votre profil habituel. Il faut donc vous connecter une première fois. Sous Linux, un
Chromium installé par Snap peut refuser ce profil : choisissez un autre navigateur.

Selenium télécharge le pilote automatiquement. En cas d'échec, indiquez son chemin dans
les réglages.

## Vos fichiers

| Système | Dossier |
|---|---|
| Windows | `%APPDATA%\MultiIA` |
| macOS | `~/Library/Application Support/MultiIA` |
| Linux | `~/.local/share/MultiIA` |

Il contient `conversations/`, `banque_ia.json`, `reglages.json`, `logs/` et les profils du
navigateur (sauf l'ancien profil Edge, réutilisé à son emplacement). Pour retrouver vos
anciens historiques : onglet Conversations, « Importer... », puis choisissez l'ancien
dossier `conversations`. L'ancien `ia.ini` n'est plus lu : ajoutez vos IA dans la banque.

## Compilation

À exécuter **sur chaque système visé** (PyInstaller ne compile pas pour un autre) :

    python -m pip install -r requirements-compilation.txt
    python compiler.py

Le résultat est dans `dist/` : dossier `MultiIA` (ou `MultiIA.app` sous macOS). Distribuez
le dossier complet. `python compiler.py --un-seul-fichier` crée un exécutable unique sous
Windows ou Linux. Avec un dépôt GitHub contenant ce dossier à sa racine, l'action
« Compiler Multi IA » produit les trois versions. Les applications ne sont pas signées :
Windows et macOS afficheront un avertissement au premier lancement.

## Organisation du code

    main.py               point d'entrée
    config.py             sélecteurs des sites connus et délais
    compiler.py           compilation
    interface/            fenêtre et pages
    modules/
      navigateurs.py      détection, lancement, masquage, pilote
      client_ia.py        envoyer_message, attendre_reponse, recuperer_reponse
      conversation.py     boucle_principale, fin de conversation
      gestionnaire.py     conversations en parallèle
      banque.py           banque d'IA
      historique.py       sauvegarder_conversation
      verification.py     vérification du système

## Si un site ne fonctionne pas

ChatGPT et Gemini ont des sélecteurs dédiés dans `config.py` ; les autres sites utilisent
une détection générique. Aucun n'est garanti, car les pages changent souvent.

1. Dans « Comptes et navigateur », ouvrez le site puis lancez « Diagnostic des sélecteurs ».
2. Dans le navigateur, touche F12, repérez l'élément et copiez un sélecteur CSS.
3. Dans « Banque d'IA », ajoutez-le dans les réglages avancés de la fiche.

## Précautions

* Les conditions d'OpenAI interdisent d'extraire automatiquement les réponses ; vérifiez
  celles de chaque service. Votre compte peut être limité ou suspendu. La voie prévue pour
  l'automatisation est l'API officielle. Le logiciel ne contourne ni CAPTCHA ni quota.
* Tant que le navigateur du logiciel est ouvert, même caché, les programmes de votre
  ordinateur peuvent le piloter par le port de débogage. Gardez l'option « Fermer le
  navigateur en quittant ».
* N'activez pas dans ces comptes des outils donnant accès à vos fichiers ou courriels :
  le texte d'une IA devient une instruction pour les autres.

  ## Utilisation commerciale

Ce projet est distribué sous la licence PolyForm Noncommercial 1.0.0.
Toute utilisation commerciale de ce logiciel, de son code source ou de ses dérivés est interdite sans autorisation écrite préalable de l'auteur.
Les personnes ou organisations souhaitant utiliser ce projet à des fins commerciales doivent obtenir une licence commerciale distincte après négociation avec l'auteur.
Les demandes de licence commerciale doivent être adressées via les coordonnées de contact disponibles sur :
https://misteriouscreator.misteriouscreator.workers.dev/

Aucun droit d'utilisation commerciale n'est accordé tant qu'un accord écrit n'a pas été conclu avec l'auteur.
## Retrouver le créateur à :https://misteriouscreator.misteriouscreator.workers.dev/
<sub>© 2026 Misterious Creator — Tous droits réservés.</sub>
