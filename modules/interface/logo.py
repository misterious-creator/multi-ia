"""Affichage du logo (logo.ico) dans la fenêtre, la barre des tâches et l'en-tête."""

import base64
import io
import logging
import sys
import tkinter as tk
from pathlib import Path

journal = logging.getLogger("multi_ia.logo")


def preparer_barre_des_taches() -> None:
    """Windows : sans cet identifiant, la barre des tâches montre l'icône de Python."""
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("MultiIA")
        except (AttributeError, OSError):
            journal.info("Identifiant d'application non défini", exc_info=True)


def _image_tk(fenetre: tk.Tk, image, taille: int) -> tk.PhotoImage:
    """Convertit une image Pillow à la taille voulue en image Tk (via PNG)."""
    from PIL import Image

    copie = image.copy()
    copie.thumbnail((taille, taille), Image.Resampling.LANCZOS)
    tampon = io.BytesIO()
    copie.save(tampon, format="PNG")
    return tk.PhotoImage(master=fenetre, data=base64.b64encode(tampon.getvalue()))


def appliquer_logo(fenetre: tk.Tk, chemin: Path | None) -> tk.PhotoImage | None:
    """Pose l'icône de la fenêtre et retourne l'image de l'en-tête (ou None).

    Un logo absent ou abîmé n'empêche jamais le logiciel de démarrer.
    """
    if chemin is None:
        return None
    if sys.platform == "win32":
        try:  # « default » : l'icône vaut aussi pour les boîtes de dialogue
            fenetre.iconbitmap(default=str(chemin))
        except tk.TclError:
            journal.warning("Icône Windows illisible : %s", chemin, exc_info=True)
    try:  # Linux et macOS ne lisent pas directement les .ico : Pillow les convertit
        from PIL import Image

        with Image.open(chemin) as fichier:
            image = fichier.convert("RGBA")  # Pillow ouvre la plus grande taille
        if sys.platform != "win32":
            icones = [_image_tk(fenetre, image, t) for t in (256, 64, 32)]
            fenetre.iconphoto(True, *icones)
            fenetre._icones = icones  # Références conservées
        return _image_tk(fenetre, image, 40)
    except Exception:
        journal.warning("Logo non affiché : %s", chemin, exc_info=True)
        return None
