import struct
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

from scapy.all import IP, TCP, UDP, Ether, IPv6, Raw
from scapy.utils import EDecimal, PcapNgWriter, PcapWriter, RawPcapReader

from experience import DUREE, ORIGINE, PAS, generer_captures
from mesures import calculer_serie, debit_mbit_s, lire_capture
from validation import lire_octets_intervalles


def ethernet(type_ether=None):
    adresses = {"src": "02:00:00:00:00:11", "dst": "02:00:00:00:00:12"}
    if type_ether is not None:
        adresses["type"] = type_ether
    return Ether(**adresses)


class TestMesures(unittest.TestCase):
    def setUp(self):
        temporaire = tempfile.TemporaryDirectory()
        self.addCleanup(temporaire.cleanup)
        self.dossier = Path(temporaire.name)

    def test_pcap_bidirectionnel_et_trame_tronquee(self):
        chemin = self.dossier / "reponses.pcap"
        aller = ethernet() / IP(src="192.0.2.1", dst="192.0.2.2") / TCP(sport=7000, dport=8000)
        retour = ethernet() / IP(src="192.0.2.2", dst="192.0.2.1") / TCP(sport=8000, dport=7000)
        inconnu = ethernet(0x88B5) / Raw(b"a" * 50)
        with PcapWriter(str(chemin), linktype=1, nano=True) as fichier:
            fichier.write_header(aller)
            fichier.write_packet(aller, sec=ORIGINE, usec=0)
            fichier.write_packet(retour, sec=ORIGINE, usec=1, wirelen=100)
            fichier.write_packet(inconnu, sec=ORIGINE, usec=2)
        capture = lire_capture(chemin)
        self.assertEqual((capture.total.trames, capture.total.octets), (3, 218))
        self.assertEqual(capture.duree, Fraction(2, 10**9))
        self.assertEqual(capture.tronquees, 1)
        self.assertEqual(capture.tailles, {54: 1, 100: 1, 64: 1})
        self.assertEqual(capture.protocoles["Non reconnu"].octets, 64)
        self.assertEqual(sum(v.trames for v in capture.protocoles.values()), 3)
        self.assertEqual(sum(v.octets for v in capture.protocoles.values()), 218)
        cle = ("TCP", ("192.0.2.1", 7000), ("192.0.2.2", 8000))
        self.assertEqual(list(capture.conversations), [cle])
        self.assertEqual((capture.conversations[cle].trames, capture.conversations[cle].octets), (2, 154))

    def test_pcapng_frontiere_interne_intervalles_vides_et_borne_finale(self):
        chemin = self.dossier / "frontiere.pcapng"
        paquet = (ethernet() / IPv6(src="2001:db8::1", dst="2001:db8::2")
                  / UDP(sport=7000, dport=8000) / Raw(b"ab"))
        with PcapNgWriter(str(chemin)) as fichier:
            fichier.write_header(paquet)
            for secondes in ("0", "0.1", "0.4"):
                fichier.write_packet(paquet, sec=EDecimal(ORIGINE) + EDecimal(secondes))
        capture = lire_capture(chemin)
        self.assertEqual((capture.total.trames, capture.total.octets), (3, 192))
        self.assertEqual(capture.protocoles["UDP"].octets, 192)
        pas = Fraction(1, 10)
        duree, serie = calculer_serie(capture, pas, ORIGINE, Fraction(1, 2))
        self.assertEqual([i.octets for i in serie], [64, 64, 0, 0, 64])
        self.assertEqual([i.debit for i in serie], [Fraction(64, 12_500)] * 2 + [0, 0, Fraction(64, 12_500)])
        self.assertEqual(duree, Fraction(1, 2))
        duree, serie = calculer_serie(capture, pas)
        self.assertEqual(duree, Fraction(2, 5))
        self.assertEqual([i.octets for i in serie], [64, 64, 0, 64])
        with self.assertRaisesRegex(ValueError, "hors de la fenêtre"):
            calculer_serie(capture, pas, ORIGINE, Fraction(2, 5))
        _, partielle = calculer_serie(capture, Fraction(3, 10))
        self.assertEqual((partielle[-1].debut, partielle[-1].fin), (Fraction(3, 10), Fraction(2, 5)))
        self.assertEqual(partielle[-1].debit, Fraction(64, 12_500))

    def test_capture_vide_et_capture_une_trame(self):
        chemin = self.dossier / "vide.pcap"
        with PcapWriter(str(chemin), linktype=1) as fichier:
            fichier.write_header(b"")
        capture = lire_capture(chemin)
        self.assertEqual(capture.total.trames, 0)
        self.assertEqual(calculer_serie(capture, Fraction(1)), (None, []))
        duree, serie = calculer_serie(capture, Fraction(1), ORIGINE, Fraction(2))
        self.assertEqual([i.octets for i in serie], [0, 0])
        self.assertEqual(debit_mbit_s(capture.total.octets, duree), 0)

        chemin = self.dossier / "une.pcap"
        with PcapWriter(str(chemin)) as fichier:
            fichier.write(ethernet() / IP(dst="192.0.2.2", src="192.0.2.1") / UDP())
        capture = lire_capture(chemin)
        self.assertEqual((capture.total.trames, capture.total.octets), (1, 42))
        self.assertEqual(calculer_serie(capture, Fraction(1)), (0, []))
        self.assertIsNone(debit_mbit_s(capture.total.octets, capture.duree))

    def test_pcapng_sans_horodatage(self):
        chemin = self.dossier / "sans-date.pcapng"
        paquet = ethernet() / IP(src="192.0.2.1", dst="192.0.2.2") / UDP() / Raw(b"ab")
        with PcapNgWriter(str(chemin)) as fichier:
            fichier.write_header(paquet)
        data = bytes(paquet)
        with chemin.open("ab") as fichier:
            # Simple Packet Block PCAPNG (sans horodatage), sur interface 0.
            longueur = 16 + len(data)
            fichier.write(struct.pack("<III", 3, longueur, len(data)) + data + struct.pack("<I", longueur))
        capture = lire_capture(chemin)
        self.assertEqual((capture.total.octets, capture.sans_date), (44, 1))
        self.assertEqual(calculer_serie(capture, Fraction(1)), (None, []))

    def test_experience_memes_octets_et_resultats_attendus(self):
        chemins = generer_captures(self.dossier)
        with RawPcapReader(str(chemins["regulier"])) as a, RawPcapReader(str(chemins["rafales"])) as b:
            paires = list(zip(a, b, strict=True))
        self.assertEqual(len(paires), 400)
        self.assertTrue(all(trame_a == trame_b for (trame_a, _), (trame_b, _) in paires))

        pics_attendus = {"regulier": ("0.16", "0.16", "0.16"), "rafales": ("16", "1.6", "0.32")}
        for scenario, pics in pics_attendus.items():
            capture = lire_capture(chemins[scenario])
            self.assertEqual(capture.total.octets, 400_000)
            for pas, pic in zip(PAS, pics, strict=True):
                _, serie = calculer_serie(capture, pas, ORIGINE, DUREE)
                self.assertEqual(sum(i.octets for i in serie), 400_000)
                self.assertEqual(max(i.debit for i in serie), Fraction(pic))

    def test_table_tshark_intervalles(self):
        texte = ("| Interval   | Frames | Bytes |\n| 0.0 <> 0.1 | 2 | 2000 |\n"
                 "| 0,1 <> 0,2 | 0 | 0 |\n| 0.2 <> Dur| 1 | 1300 |")
        self.assertEqual(lire_octets_intervalles(texte, Fraction(1, 10)), {0: 2000, 1: 0, 2: 1300})
