"""Comparaison indépendante de l'expérience avec les mesures de TShark."""

import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

from sorties import ecrire_csv


@dataclass(frozen=True)
class RapportValidation:
    version: str | None
    captures: int = 0
    intervalles: int = 0
    ecart_trames: int = 0
    ecart_volume: int = 0
    ecart_intervalles: int = 0

    @property
    def concorde(self):
        return self.version is not None and self.ecart_trames == self.ecart_volume == self.ecart_intervalles == 0

    @property
    def texte(self):
        if self.version is None:
            return ("TShark introuvable dans PATH et dans les dossiers Wireshark de Program Files. "
                    "La comparaison du nombre de trames, du total d’octets et des octets par intervalle "
                    "(100 ms, 1 s et 5 s) sur les deux captures reste à exécuter.")
        return (f"{self.version}\nÉcarts absolus maximaux sur {self.captures} captures et {self.intervalles} "
                f"intervalles.\nNombre de trames {self.ecart_trames}, volume {self.ecart_volume} octets, "
                f"octets par intervalle {self.ecart_intervalles}.\n"
                "Les intervalles après le dernier paquet ont été complétés avec zéro octet.")


def trouver_tshark(chemin):
    if chemin is not None:
        if not chemin.is_file():
            raise ValueError(f"Exécutable TShark introuvable à {chemin}.")
        return str(chemin.resolve())
    sur_path = shutil.which("tshark")
    if sur_path:
        return sur_path
    for variable in ("ProgramFiles", "ProgramFiles(x86)"):
        dossier = os.environ.get(variable)
        if dossier:
            candidat = Path(dossier) / "Wireshark" / "tshark.exe"
            if candidat.is_file():
                return str(candidat)
    return None


def executer_tshark(executable, *arguments):
    resultat = subprocess.run([executable, *arguments], capture_output=True, check=False,
                              encoding="utf-8", errors="replace", timeout=60,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if resultat.returncode:
        raise ValueError(f"TShark a renvoyé le code {resultat.returncode}. {resultat.stderr.strip()}")
    return resultat.stdout


def lire_octets_intervalles(texte, pas):
    # La seconde colonne de mesure de « io,stat » est le volume original.
    nombre = r"\d+(?:[.,]\d+)?"
    # « Dur » remplace parfois la borne droite affichée de la dernière ligne.
    fin = rf"(?:{nombre}|Dur)"
    motif = rf"^\|\s*({nombre})\s*<>\s*{fin}\s*\|\s*\d+\s*\|\s*(\d+)\s*\|\s*$"
    octets_par_indice = {}
    for ligne in texte.splitlines():
        match = re.match(motif, ligne.strip())
        if match:
            debut, octets = match.groups()
            indice = Fraction(debut.replace(",", ".")) / pas
            if indice.denominator != 1 or indice in octets_par_indice:
                raise ValueError("Intervalles TShark illisibles ou non alignés.")
            octets_par_indice[int(indice)] = int(octets)
    if not octets_par_indice:
        raise ValueError("Aucun intervalle lisible dans la sortie TShark io,stat.")
    return octets_par_indice


def lire_io_stat(executable, capture_path, pas):
    arguments = ("-n", "-r", str(capture_path), "-q", "-z")
    intervalle = f"{float(pas):g}"
    try:
        texte = executer_tshark(executable, *arguments, f"io,stat,{intervalle}")
    except ValueError as erreur:
        # TShark sous Windows peut lire les décimales dans la locale du poste.
        if "." not in intervalle or 'invalid "-z io,stat' not in str(erreur):
            raise
        intervalle = intervalle.replace(".", ",")
        texte = executer_tshark(executable, *arguments, f"io,stat,{intervalle}")
    return lire_octets_intervalles(texte, pas)


def valider_tshark(chemin, sortie, chemins, captures, series, pas_disponibles, origine):
    fichier_totaux = sortie / "validation-totaux.csv"
    fichier_intervalles = sortie / "validation-intervalles.csv"
    fichier_statut = sortie / "validation-tshark.txt"
    champs_totaux = ("scenario", "trames_python", "trames_tshark", "ecart_trames", "octets_python",
                     "octets_tshark", "ecart_octets")
    champs_intervalles = ("scenario", "intervalle_s", "debut_s", "fin_s", "octets_python",
                          "octets_tshark", "ecart_octets")
    ecrire_csv(fichier_totaux, champs_totaux, [])
    ecrire_csv(fichier_intervalles, champs_intervalles, [])

    executable = trouver_tshark(chemin)
    if executable is None:
        rapport = RapportValidation(None)
        fichier_statut.write_text(rapport.texte + "\n", encoding="utf-8")
        return rapport

    version = executer_tshark(executable, "-v").splitlines()[0]
    totaux = []
    intervalles = []
    try:
        for scenario, capture_path in chemins.items():
            lecture = executer_tshark(executable, "-n", "-r", str(capture_path), "-T", "fields",
                                      "-e", "frame.time_epoch", "-e", "frame.len")
            reference = [ligne.split("\t") for ligne in lecture.splitlines()]
            dates = [Fraction(date) for date, _ in reference]
            if not dates or dates[0] != origine or min(dates) != origine:
                raise ValueError(f"L’origine TShark ne correspond pas à celle de {scenario}.")
            volume = sum(int(longueur) for _, longueur in reference)
            total = captures[scenario].total
            totaux.append((scenario, total.trames, len(reference), total.trames - len(reference),
                           total.octets, volume, total.octets - volume))

            for pas in pas_disponibles:
                contenu = lire_io_stat(executable, capture_path, pas)
                serie = series[scenario, pas]
                if (max(contenu) >= len(serie) or len(contenu) != max(contenu) + 1
                        or sum(contenu.values()) != volume):
                    raise ValueError(f"La référence io,stat ne couvre pas le volume de {scenario}.")
                for indice, intervalle in enumerate(serie):
                    octets = contenu.get(indice, 0)
                    intervalles.append((scenario, float(pas), float(intervalle.debut), float(intervalle.fin),
                                        intervalle.octets, octets, intervalle.octets - octets))
    except (OSError, ValueError, subprocess.SubprocessError) as erreur:
        fichier_statut.write_text(f"{version}\nValidation incomplète. {erreur}\n", encoding="utf-8")
        raise

    ecrire_csv(fichier_totaux, champs_totaux, totaux)
    ecrire_csv(fichier_intervalles, champs_intervalles, intervalles)
    ecart_trames = max(abs(ligne[3]) for ligne in totaux)
    ecart_volume = max(abs(ligne[6]) for ligne in totaux)
    ecart_intervalles = max(abs(ligne[-1]) for ligne in intervalles)
    rapport = RapportValidation(version, len(totaux), len(intervalles), ecart_trames, ecart_volume,
                                ecart_intervalles)
    fichier_statut.write_text(rapport.texte + "\n", encoding="utf-8")
    return rapport
