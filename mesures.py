"""Lecture des captures et calcul des mesures, sans Wireshark ni TShark."""

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from fractions import Fraction
from math import ceil

from scapy.all import ARP, ICMP, IP, TCP, UDP, IPv6, conf
from scapy.layers.inet6 import _ICMPv6, _IPv6ExtHdr
from scapy.utils import RawPcapNgReader, RawPcapReader


@dataclass
class Volume:
    trames: int = 0
    octets: int = 0

    def ajouter(self, longueur):
        self.trames += 1
        self.octets += longueur


@dataclass
class Capture:
    total: Volume = field(default_factory=Volume)
    protocoles: dict = field(default_factory=lambda: defaultdict(Volume))
    conversations: dict = field(default_factory=lambda: defaultdict(Volume))
    tailles: Counter = field(default_factory=Counter)
    octets_par_date: Counter = field(default_factory=Counter)
    sans_date: int = 0
    tronquees: int = 0

    @property
    def duree(self):
        dates = self.octets_par_date
        if dates and not self.sans_date:
            return max(dates) - min(dates)
        return None


@dataclass(frozen=True)
class Intervalle:
    debut: Fraction
    fin: Fraction
    octets: int

    @property
    def debit(self):
        return debit_mbit_s(self.octets, self.fin - self.debut)


def debit_mbit_s(octets, duree):
    if duree:
        return 8 * octets / (1_000_000 * duree)
    return None


def horodatage(lecteur, enregistrement):
    if isinstance(lecteur, RawPcapNgReader):
        if enregistrement.tshigh is None:
            return None
        ticks = (enregistrement.tshigh << 32) | enregistrement.tslow
        return Fraction(ticks, enregistrement.tsresol)
    resolution = 10**9 if lecteur.nano else 10**6
    return enregistrement.sec + Fraction(enregistrement.usec, resolution)


def classer(lien, donnees):
    """Retourne une seule catégorie et, si possible, la clé de conversation."""
    decodeur = conf.l2types.get(lien)
    if decodeur is None or not donnees:
        return "Non reconnu", None
    try:
        paquet = decodeur(donnees)
    except Exception:
        # Le décodage de cette trame peut échouer indépendamment de sa lecture.
        return "Non reconnu", None

    for couche in paquet.iterpayloads():
        if isinstance(couche, ARP):
            return "ARP", None
        if isinstance(couche, (IP, IPv6)):
            # S'arrêter au premier réseau IP évite de compter les en-têtes cités
            # par ICMP ou transportés dans un tunnel IP.
            return classer_ip(couche)
    return "Non reconnu", None


def classer_ip(ip):
    transport = ip.payload
    while isinstance(transport, _IPv6ExtHdr):
        transport = transport.payload
    if isinstance(transport, (TCP, UDP)):
        protocole = "TCP" if isinstance(transport, TCP) else "UDP"
        a, b = sorted(((ip.src, transport.sport), (ip.dst, transport.dport)))
        return protocole, (protocole, a, b)
    if isinstance(transport, ICMP):
        return "ICMP", None
    if isinstance(transport, _ICMPv6):
        return "ICMPv6", None
    return ("IPv4 autre" if isinstance(ip, IP) else "IPv6 autre"), None


def lire_capture(chemin):
    capture = Capture()
    with RawPcapReader(str(chemin)) as lecteur:
        # RawPcapReader sélectionne le lecteur PCAPNG d'après la signature.
        for donnees, enregistrement in lecteur:
            longueur = enregistrement.wirelen
            capture.total.ajouter(longueur)
            capture.tailles[longueur] += 1
            date = horodatage(lecteur, enregistrement)
            if date is None:
                capture.sans_date += 1
            else:
                capture.octets_par_date[date] += longueur
            recues = getattr(enregistrement, "caplen", len(donnees))
            capture.tronquees += recues < longueur
            lien = getattr(enregistrement, "linktype", getattr(lecteur, "linktype", None))
            protocole, conversation = classer(lien, donnees)
            capture.protocoles[protocole].ajouter(longueur)
            if conversation is not None:
                capture.conversations[conversation].ajouter(longueur)
    return capture


def calculer_serie(capture, pas, origine=None, duree=None):
    """Renvoie la durée d'observation et les intervalles en secondes relatives."""
    if pas <= 0:
        raise ValueError("L’intervalle doit être strictement positif.")
    dates = capture.octets_par_date
    fenetre_imposee = origine is not None
    if fenetre_imposee != (duree is not None) or (duree is not None and duree <= 0):
        raise ValueError("Renseignez l’origine et une durée strictement positive ensemble.")
    if capture.sans_date:
        return None, []
    if fenetre_imposee:
        if dates and (min(dates) < origine or max(dates) >= origine + duree):
            raise ValueError("Des trames sont hors de la fenêtre [origine, origine + durée[.")
    else:
        duree = capture.duree
        if not duree:
            return duree, []
        origine = min(dates)

    nombre = ceil(duree / pas)
    if nombre > 1_000_000:
        raise ValueError(f"La série aurait {nombre:,} points. Augmentez --intervalle.")
    volumes = [0] * nombre
    for date, octets in dates.items():
        indice = (date - origine) // pas
        # La dernière trame d'une fenêtre déduite peut être sur sa borne droite.
        volumes[min(indice, nombre - 1)] += octets
    return duree, [
        Intervalle(i * pas, min((i + 1) * pas, duree), octets)
        for i, octets in enumerate(volumes)
    ]
