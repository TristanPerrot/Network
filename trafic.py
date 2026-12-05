"""Point d'entrée de l'analyseur et de l'expérience."""

import argparse
import subprocess
from fractions import Fraction
from pathlib import Path

from scapy.error import Scapy_Exception

from experience import lancer_experience
from mesures import calculer_serie, lire_capture
from sorties import afficher_analyse, exporter_analyse


def secondes(texte):
    try:
        return Fraction(texte)
    except (ValueError, ZeroDivisionError) as erreur:
        raise argparse.ArgumentTypeError("Utilisez un nombre en secondes avec un point décimal.") from erreur


def main():
    cli = argparse.ArgumentParser(description="Analyse hors ligne d’une capture PCAP ou PCAPNG.")
    commandes = cli.add_subparsers(dest="commande", required=True)
    analyse = commandes.add_parser("analyser", help="Analyser une capture fournie par l’utilisateur.")
    analyse.add_argument("capture", type=Path)
    analyse.add_argument("--intervalle", type=secondes, default=Fraction(1), help="Largeur en secondes (défaut 1).")
    analyse.add_argument("--origine", type=secondes, help="Début de fenêtre en secondes Unix (UTC).")
    analyse.add_argument("--duree", type=secondes, help="Durée de la fenêtre explicite (s).")
    analyse.add_argument("--top", type=int, default=10, help="Nombre de conversations affichées (défaut 10).")
    analyse.add_argument("--sortie", type=Path, help="Dossier des CSV et du PNG.")
    experience = commandes.add_parser("experience", help="Reproduire l’expérience régulier/rafales.")
    experience.add_argument("--sortie", type=Path, default=Path("resultats/experience"))
    experience.add_argument("--tshark", type=Path, help="Chemin de tshark.exe si la détection échoue.")
    args = cli.parse_args()

    try:
        if args.commande == "experience":
            return 0 if lancer_experience(args.sortie, args.tshark) else 1
        if args.top < 1:
            raise ValueError("--top doit être au moins égal à 1.")
        capture = lire_capture(args.capture)
        duree, serie = calculer_serie(capture, args.intervalle, args.origine, args.duree)
        sortie = args.sortie or Path("resultats") / f"analyse-{args.capture.stem}"
        exporter_analyse(sortie, capture, duree, serie, args.intervalle)
        afficher_analyse(args.capture, sortie, capture, duree, args.top)
    except (OSError, ValueError, Scapy_Exception, subprocess.SubprocessError) as erreur:
        cli.exit(1, f"Erreur. {erreur}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
