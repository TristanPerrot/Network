"""Expérience déterministe sur deux captures synthétiques hors ligne."""

from fractions import Fraction
from typing import NamedTuple

from scapy.all import IP, TCP, UDP, Ether, IPv6, Raw
from scapy.utils import EDecimal, PcapNgWriter

from mesures import calculer_serie, debit_mbit_s, lire_capture
from sorties import afficher_table, ecrire_csv, exporter_serie, tracer_comparaison
from validation import valider_tshark


ORIGINE = 1_767_225_600
DUREE = Fraction(20)
PAS = (Fraction(1, 10), Fraction(1), Fraction(5))
NOMBRE_TRAMES = 400


class MesureScenario(NamedTuple):
    scenario: str
    pas: float
    origine: int
    duree: float
    trames: int
    octets: int
    octets_intervalles: int
    moyenne: float
    pic: float
    rapport: float


def generer_trames():
    mac_a, mac_b = "02:00:00:00:00:01", "02:00:00:00:00:02"
    aller, retour = Ether(src=mac_a, dst=mac_b), Ether(src=mac_b, dst=mac_a)
    udp_a = aller / IP(src="192.0.2.1", dst="192.0.2.2") / UDP(sport=41000, dport=42000)
    udp_b = retour / IP(src="192.0.2.2", dst="192.0.2.1") / UDP(sport=42000, dport=41000)
    tcp_a = aller / IPv6(src="2001:db8::1", dst="2001:db8::2")
    tcp_b = retour / IPv6(src="2001:db8::2", dst="2001:db8::1")
    sequence_a, sequence_b = 1000, 1000
    trames = []
    for _ in range(NOMBRE_TRAMES // 4):
        trames.append(udp_a / Raw(b"a" * (700 - len(udp_a))))
        trames.append(udp_b / Raw(b"b" * (1300 - len(udp_b))))
        a = tcp_a / TCP(sport=43000, dport=44000, flags="PA", seq=sequence_a, ack=sequence_b)
        taille_a = 700 - len(a)
        trames.append(a / Raw(b"c" * taille_a))
        sequence_a += taille_a
        b = tcp_b / TCP(sport=44000, dport=43000, flags="PA", seq=sequence_b, ack=sequence_a)
        taille_b = 1300 - len(b)
        trames.append(b / Raw(b"d" * taille_b))
        sequence_b += taille_b
    trames[0].comment = b"Capture synthetique hors ligne - Projet ESILV 17"
    return trames


def generer_captures(sortie):
    sortie.mkdir(parents=True, exist_ok=True)
    trames = generer_trames()
    demi = len(trames) // 2
    horodatages_us = {
        "regulier": [i * 50_000 for i in range(len(trames))],
        "rafales": [i * 400 for i in range(demi)] + [12_020_000 + i * 400 for i in range(demi)],
    }
    chemins = {}
    for scenario, temps in horodatages_us.items():
        chemin = sortie / f"synthetique-{scenario}.pcapng"
        with PcapNgWriter(str(chemin)) as fichier:
            fichier.write_header(trames[0])
            for trame, t_us in zip(trames, temps, strict=True):
                # Passer la date exacte évite la conversion implicite en flottant.
                date = EDecimal(ORIGINE) + EDecimal(t_us) / 1_000_000
                fichier.write_packet(trame, sec=date)
        chemins[scenario] = chemin
    return chemins


def mesurer_experience(chemins, sortie):
    captures = {scenario: lire_capture(chemin) for scenario, chemin in chemins.items()}
    series = {}
    resultats = []
    for scenario, capture in captures.items():
        for pas in PAS:
            duree, serie = calculer_serie(capture, pas, ORIGINE, DUREE)
            somme = sum(i.octets for i in serie)
            if duree != DUREE or somme != capture.total.octets:
                raise ValueError(f"La série {scenario}, {float(pas):g} s ne conserve pas le volume.")
            moyenne = debit_mbit_s(somme, duree)
            pic = max(i.debit for i in serie)
            resultats.append(MesureScenario(scenario, float(pas), ORIGINE, float(duree), capture.total.trames,
                                            capture.total.octets, somme, float(moyenne), float(pic),
                                            float(pic / moyenne)))
            series[scenario, pas] = serie
            exporter_serie(sortie / f"debit-{scenario}-{int(pas * 1000)}ms.csv", serie)

    ecrire_csv(sortie / "comparaison.csv", (
        "scenario", "intervalle_s", "origine_unix_s", "duree_s", "trames", "octets_capture",
        "octets_intervalles", "debit_moyen_mbit_s", "pic_mbit_s", "rapport_pic_moyenne"
    ), resultats)
    tracer_comparaison(sortie / "comparaison.png", PAS, series, DUREE)
    return captures, series, resultats


def lancer_experience(sortie, tshark):
    chemins = generer_captures(sortie)
    captures, series, resultats = mesurer_experience(chemins, sortie)
    afficher_table("Expérience synthétique sur 20 s", (
        "Scénario", "Pas (s)", "Trames", "Octets", "Moyen (Mbit/s)", "Pic (Mbit/s)", "Pic/moyenne"
    ), [(m.scenario, f"{m.pas:g}", m.trames, m.octets, f"{m.moyenne:g}", f"{m.pic:g}", f"{m.rapport:g}")
        for m in resultats])
    print(f"\nCaptures et résultats dans {sortie.resolve()}")
    rapport = valider_tshark(tshark, sortie, chemins, captures, series, PAS, ORIGINE)
    print(f"\n{rapport.texte}")
    return rapport.version is None or rapport.concorde
