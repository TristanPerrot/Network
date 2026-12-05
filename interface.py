"""Interface Windows pour conduire l’expérience et explorer une capture."""

import os
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
from pathlib import Path
from tempfile import mkdtemp
from tkinter import filedialog, messagebox, ttk

from matplotlib.ticker import MaxNLocator, PercentFormatter

from experience import DUREE, ORIGINE, PAS, generer_captures, mesurer_experience
from interface_widgets import (BLEU, BLANC, ENTETE, FOND, ORANGE, SECONDAIRE, VERT, Graphe, cadre,
                               carte, configurer_style, indicateurs, nombre, remplir_tableau, tableau, texte)
from mesures import calculer_serie, debit_mbit_s, lire_capture
from sorties import (adresse_port, exporter_analyse, lignes_conversations, lignes_protocoles,
                     preparer_axe, tracer_scenarios, tracer_serie)
from validation import valider_tshark


PROJET = Path(__file__).resolve().parent
EXPORTS = PROJET / "resultats" / "interface"
INTERVALLES = dict(zip(("100 ms", "1 s", "5 s"), PAS, strict=True))
SCENARIOS = {"regulier": "Régulier", "rafales": "Rafales"}


def nouveau_dossier(prefixe):
    EXPORTS.mkdir(parents=True, exist_ok=True)
    return Path(mkdtemp(prefix=prefixe + "-", dir=EXPORTS))


def preparer_captures():
    dossier = nouveau_dossier("experience")
    return dossier, generer_captures(dossier)


def analyser_fichier(chemin, pas, origine, duree):
    capture = lire_capture(chemin)
    duree, serie = calculer_serie(capture, pas, origine, duree)
    dossier = nouveau_dossier("capture")
    exporter_analyse(dossier, capture, duree, serie, pas)
    return capture, duree, serie, dossier


def lire_secondes(valeur):
    try:
        return Fraction(valeur.strip().replace(",", "."))
    except (ValueError, ZeroDivisionError) as erreur:
        raise ValueError("Saisis une valeur numérique en secondes.") from erreur


def titre_section(parent, titre, description):
    texte(parent, titre, taille=17, gras=True).pack(fill="x")
    texte(parent, description, couleur=SECONDAIRE).pack(fill="x", pady=(2, 0))


class Application:
    def __init__(self, racine):
        self.racine = racine
        self.travail = ThreadPoolExecutor(max_workers=1)
        self.occupee = False
        self.fermeture = False
        racine.title("Analyse de trafic réseau · ESILV")
        racine.minsize(1000, 670)
        largeur = min(racine.winfo_screenwidth() - 70, 1270)
        hauteur = min(racine.winfo_screenheight() - 100, 830)
        racine.geometry(f"{max(1000, largeur)}x{max(670, hauteur)}")
        racine.configure(bg=FOND)
        racine.protocol("WM_DELETE_WINDOW", self.fermer)
        configurer_style(racine)

        entete = cadre(racine, ENTETE, padx=22, pady=8)
        entete.pack(fill="x")
        identite = cadre(entete, ENTETE)
        identite.pack(side="left", fill="x", expand=True)
        texte(identite, "PROJET RÉSEAU ESILV", fond=ENTETE, couleur="#AFCEE4", taille=9, gras=True).pack(fill="x")
        texte(identite, "Analyse de trafic", fond=ENTETE, couleur=BLANC, taille=22, gras=True).pack(fill="x")
        texte(entete, "PCAP / PCAPNG  ·  Hors ligne", fond=ENTETE, couleur="#D0E0EF").pack(side="right")

        pied = cadre(racine, FOND, padx=22, pady=6)
        pied.pack(side="bottom", fill="x")
        self.statut = texte(pied, "Prêt", fond=FOND, couleur=SECONDAIRE, taille=9)
        self.statut.pack(side="left", fill="x", expand=True)
        self.progression = ttk.Progressbar(pied, mode="indeterminate", length=125)

        self.onglets = ttk.Notebook(racine)
        self.onglets.pack(fill="both", expand=True, padx=21, pady=(12, 0))
        demo = cadre(self.onglets, FOND, padx=13, pady=12)
        self.onglet_capture = cadre(self.onglets, FOND, padx=13, pady=12)
        self.onglets.add(demo, text="Expérience")
        self.onglets.add(self.onglet_capture, text="Capture personnelle")
        self.demo = VueExperience(demo, self)
        self.analyse = VueCapture(self.onglet_capture, self)
        self.actualiser()

    def actualiser(self):
        self.demo.actualiser_actions()
        self.analyse.actualiser_actions()

    def lancer(self, libelle, operation, termine, echoue=None):
        self.occupee = True
        self.statut.configure(text=libelle)
        self.progression.pack(side="right")
        self.progression.start(12)
        self.actualiser()
        future = self.travail.submit(operation)

        def attendre():
            if not future.done():
                self.racine.after(80, attendre)
                return
            self.occupee = False
            if self.fermeture:
                self.fermer()
                return
            self.progression.stop()
            self.progression.pack_forget()
            try:
                resultat = future.result()
            except Exception as erreur:
                self.statut.configure(text="Opération interrompue")
                if echoue is not None:
                    echoue()
                messagebox.showerror("Impossible de terminer l’opération", str(erreur), parent=self.racine)
            else:
                self.statut.configure(text="Prêt")
                termine(resultat)
            self.actualiser()

        self.racine.after(80, attendre)

    def examiner_demo(self, scenario):
        self.onglets.select(self.onglet_capture)
        self.analyse.chemin.set(str(self.demo.chemins[scenario]))
        self.analyse.pas.set(nombre(INTERVALLES[self.demo.pas.get()]))
        self.analyse.origine.set(str(ORIGINE))
        self.analyse.duree.set(str(DUREE))
        self.analyse.fenetre.set(True)
        self.analyse.actualiser_actions()
        self.analyse.analyser()

    def ouvrir_dossier(self, chemin):
        try:
            os.startfile(chemin)
        except OSError as erreur:
            messagebox.showerror("Impossible d’ouvrir le dossier", str(erreur), parent=self.racine)

    def fermer(self):
        if self.occupee:
            self.fermeture = True
            self.racine.withdraw()
            return
        self.travail.shutdown(wait=False)
        self.racine.destroy()


class VueExperience:
    def __init__(self, parent, app):
        self.app = app
        self.dossier = None
        self.chemins = {}
        self.resultats = []

        actions = carte(parent, padx=14, pady=10)
        actions.pack(fill="x")
        texte_actions = cadre(actions)
        texte_actions.pack(side="left", fill="x", expand=True)
        titre_section(texte_actions, "Comparer deux rythmes de trafic",
                      "Mêmes trames sur 20 s. Seuls les horodatages varient.")
        boutons = cadre(actions)
        boutons.pack(side="right", padx=(8, 0))
        self.generer_bouton = ttk.Button(boutons, text="1  Générer", command=self.generer)
        self.mesurer_bouton = ttk.Button(boutons, text="2  Comparer", command=self.mesurer)
        self.valider_bouton = ttk.Button(boutons, text="3  Valider avec TShark", command=self.valider)
        for bouton in (self.generer_bouton, self.mesurer_bouton, self.valider_bouton):
            bouton.pack(side="left", padx=(0, 7))
        self.tout_bouton = ttk.Button(boutons, text="Tout exécuter", style="Principal.TButton",
                                      command=lambda: self.generer(tout=True))
        self.tout_bouton.pack(side="right")

        ligne, self.kpis = indicateurs(parent, ("Trames par capture", "Octets par capture",
                                               "Débit moyen (Mbit/s)", "Pic des rafales (Mbit/s)"))
        ligne.pack(fill="x", pady=9)

        bas = cadre(parent, FOND)
        bas.pack(fill="both", expand=True)
        panneau = carte(bas, padx=12, pady=8)
        panneau.pack(side="left", fill="both", expand=True, padx=(0, 9))
        titre = cadre(panneau)
        titre.pack(fill="x")
        texte(titre, "Débit au fil du temps", taille=13, gras=True).pack(side="left")
        self.pas = tk.StringVar(value="100 ms")
        self.choix_pas = ttk.Combobox(titre, textvariable=self.pas, values=tuple(INTERVALLES),
                                     state="readonly", width=8)
        self.choix_pas.pack(side="right")
        self.choix_pas.bind("<<ComboboxSelected>>", lambda _: self.afficher_comparaison())
        texte(titre, "Intervalle", couleur=SECONDAIRE, taille=9).pack(side="right", padx=(0, 7))
        self.exports_bouton = ttk.Button(titre, text="Ouvrir les exports",
                                         command=lambda: self.app.ouvrir_dossier(self.dossier))
        self.exports_bouton.pack(side="right", padx=(7, 12))
        self.examiner = ttk.Menubutton(titre, text="Examiner")
        menu = tk.Menu(self.examiner, tearoff=False)
        for scenario, nom in SCENARIOS.items():
            menu.add_command(label=f"Capture · {nom}", command=lambda s=scenario: self.app.examiner_demo(s))
        self.examiner.configure(menu=menu)
        self.examiner.pack(side="right")
        self.graphe = Graphe(panneau)
        self.graphe.bloc.pack(fill="both", expand=True)
        self.graphe.effacer("Génère les captures, puis compare les scénarios.")

        details = carte(bas, padx=12, pady=9)
        details.pack(side="right", fill="y")
        texte(details, "Pic et moyenne", taille=13, gras=True).pack(fill="x")
        texte(details, "Débits en Mbit/s pour l’intervalle choisi", couleur=SECONDAIRE,
              taille=9).pack(fill="x", pady=(2, 6))
        conteneur, self.table = tableau(details, (("Scénario", 75, "w"), ("Moyenne", 66, "e"),
                                                  ("Pic", 57, "e"), ("Pic / moy.", 73, "e")), hauteur=2,
                                          defiler=False)
        conteneur.pack(fill="x")
        self.lecture = texte(details, "Les mesures apparaîtront ici.", couleur=SECONDAIRE, wraplength=252)
        self.lecture.pack(fill="x", pady=(7, 8))
        ttk.Separator(details).pack(fill="x")
        texte(details, "Validation indépendante", taille=13, gras=True).pack(fill="x", pady=(8, 2))
        self.validation = texte(details, "En attente des mesures.", couleur=SECONDAIRE, wraplength=252)
        self.validation.pack(fill="x")

    def actualiser_actions(self):
        libre = not self.app.occupee
        for bouton, possible in ((self.generer_bouton, True), (self.tout_bouton, True),
                                 (self.mesurer_bouton, self.chemins), (self.valider_bouton, self.resultats)):
            bouton.configure(state="normal" if libre and possible else "disabled")
        self.choix_pas.configure(state="readonly" if self.resultats else "disabled")
        self.exports_bouton.configure(state="normal" if self.dossier else "disabled")
        self.examiner.configure(state="normal" if libre and self.chemins else "disabled")

    def generer(self, tout=False):
        self.dossier, self.chemins, self.resultats = None, {}, []
        self.lecture.configure(text="Génération des deux captures…")
        self.validation.configure(text="En attente des mesures.", fg=SECONDAIRE)
        remplir_tableau(self.table, ())
        for valeur in self.kpis:
            valeur.configure(text="—")
        self.graphe.effacer("Génération des captures en cours.")

        def termine(resultat):
            self.dossier, self.chemins = resultat
            self.lecture.configure(text="Deux captures synthétiques disponibles.")
            self.graphe.effacer("Captures prêtes. Lance la comparaison pour afficher les courbes.")
            if tout:
                self.mesurer(tout=True)

        self.app.lancer("Génération des captures synthétiques…", preparer_captures, termine,
                        lambda: self.lecture.configure(text="Relance la génération pour continuer."))

    def mesurer(self, tout=False):
        def termine(resultat):
            self.captures, self.series, self.resultats = resultat
            self.afficher_comparaison()
            if tout:
                self.valider()

        self.app.lancer("Calcul des séries à 100 ms, 1 s et 5 s…",
                        lambda: mesurer_experience(self.chemins, self.dossier), termine)

    def afficher_comparaison(self):
        pas = INTERVALLES[self.pas.get()]
        mesures = [m for m in self.resultats if m.pas == float(pas)]
        if not mesures:
            return
        regulier, rafales = mesures
        for carte_kpi, valeur in zip(self.kpis, (regulier.trames, regulier.octets, regulier.moyenne, rafales.pic)):
            carte_kpi.configure(text=nombre(valeur))
        remplir_tableau(self.table, ((SCENARIOS[m.scenario], nombre(m.moyenne), nombre(m.pic), f"{nombre(m.rapport)}×")
                                      for m in mesures))
        pics = [m.pic for m in self.resultats if m.scenario == "rafales"]
        self.lecture.configure(text=f"À {self.pas.get()}, le pic vaut {nombre(rafales.rapport)}× la moyenne.\n"
                              f"De 100 ms à 5 s, il est divisé par {nombre(pics[0] / pics[-1])}.")
        axe = self.graphe.preparer({nom: self.series[scenario, pas] for scenario, nom in SCENARIOS.items()})
        tracer_scenarios(axe, self.series, pas, DUREE)
        axe.set_xlabel("Temps depuis l’origine commune (s)")
        self.graphe.canvas.draw_idle()

    def valider(self):
        self.validation.configure(text="Comparaison en cours…", fg=SECONDAIRE)

        def operation():
            return valider_tshark(None, self.dossier, self.chemins, self.captures, self.series, PAS, ORIGINE)

        def termine(rapport):
            if rapport.version is None:
                message = "TShark introuvable. La comparaison reste à faire."
                couleur = SECONDAIRE
            elif rapport.concorde:
                message = f"{rapport.intervalles} intervalles concordants sur {rapport.captures} captures."
                couleur = VERT
            else:
                message = (f"Écarts max.  {rapport.ecart_trames} trames, {rapport.ecart_volume} octets au total, "
                           f"{rapport.ecart_intervalles} octets par intervalle.")
                couleur = ORANGE
            self.validation.configure(text=message, fg=couleur)

        self.app.lancer("Validation avec TShark…", operation, termine,
                        lambda: self.validation.configure(text="Validation interrompue. Réessaie avec TShark.",
                                                          fg=ORANGE))


class VueCapture:
    def __init__(self, parent, app):
        self.app = app
        self.dossier = None
        self.conversations = []
        self.chemin = tk.StringVar()
        self.pas = tk.StringVar(value="0,1")
        self.fenetre = tk.BooleanVar()
        self.origine = tk.StringVar()
        self.duree = tk.StringVar()

        actions = carte(parent, padx=14, pady=10)
        actions.pack(fill="x")
        outils = cadre(actions)
        outils.pack(fill="x")
        self.parcourir = ttk.Button(outils, text="Parcourir…", command=self.choisir)
        self.parcourir.pack(side="left")
        self.entree_chemin = ttk.Entry(outils, textvariable=self.chemin)
        self.entree_chemin.pack(side="left", fill="x", expand=True, padx=7)
        self.entree_chemin.bind("<Return>", lambda _: self.analyser())
        texte(outils, "Intervalle (s)", couleur=SECONDAIRE, taille=9).pack(side="left", padx=(5, 6))
        self.entree_pas = ttk.Combobox(outils, textvariable=self.pas, values=("0,1", "1", "5"), width=6)
        self.entree_pas.pack(side="left", padx=(0, 8))
        self.analyser_bouton = ttk.Button(outils, text="Analyser", style="Principal.TButton", command=self.analyser)
        self.analyser_bouton.pack(side="left")
        self.exports_bouton = ttk.Button(outils, text="Ouvrir les exports",
                                         command=lambda: self.app.ouvrir_dossier(self.dossier))
        self.exports_bouton.pack(side="left", padx=(8, 0))
        options = cadre(actions)
        options.pack(fill="x", pady=(6, 0))
        self.check_fenetre = ttk.Checkbutton(options, text="Fenêtre personnalisée", variable=self.fenetre,
                                            command=self.actualiser_actions)
        self.check_fenetre.pack(side="left", padx=(0, 10))
        texte(options, "Début Unix (s)", couleur=SECONDAIRE, taille=9).pack(side="left", padx=(0, 5))
        self.entree_origine = ttk.Entry(options, textvariable=self.origine, width=15)
        self.entree_origine.pack(side="left", padx=(0, 10))
        texte(options, "Durée (s)", couleur=SECONDAIRE, taille=9).pack(side="left", padx=(0, 5))
        self.entree_duree = ttk.Entry(options, textvariable=self.duree, width=6)
        self.entree_duree.pack(side="left")

        ligne, self.kpis = indicateurs(parent, ("Trames", "Volume (octets)", "Observation (s)", "Débit moyen (Mbit/s)"))
        ligne.pack(fill="x", pady=9)
        resultats = carte(parent, padx=12, pady=8)
        resultats.pack(fill="both", expand=True)
        barre = cadre(resultats)
        barre.pack(fill="x", pady=(0, 6))
        self.nom_capture = texte(barre, "Aucune capture analysée", taille=12, gras=True)
        self.nom_capture.pack(side="left", fill="x", expand=True)
        self.qualite = texte(barre, couleur=SECONDAIRE, taille=9)
        self.qualite.pack(side="right", padx=(7, 0))

        onglets = ttk.Notebook(resultats)
        onglets.pack(fill="both", expand=True)
        debit, protocoles, conversations, tailles = [cadre(onglets, padx=4, pady=3) for _ in range(4)]
        for page, libelle in zip((debit, protocoles, conversations, tailles),
                                 ("Débit", "Protocoles", "Conversations", "Tailles")):
            onglets.add(page, text=libelle)
        self.debit, self.protocoles, self.tailles = [Graphe(page) for page in (debit, protocoles, tailles)]
        for graphe in (self.debit, self.protocoles, self.tailles):
            graphe.bloc.pack(fill="both", expand=True)
            graphe.effacer("Analyse une capture pour afficher les mesures.")

        filtre = cadre(conversations, padx=8, pady=7)
        filtre.pack(fill="x")
        self.protocole = tk.StringVar(value="Tous")
        choix = ttk.Combobox(filtre, textvariable=self.protocole, values=("Tous", "TCP", "UDP"),
                             state="readonly", width=6)
        choix.pack(side="left")
        choix.bind("<<ComboboxSelected>>", lambda _: self.afficher_conversations())
        self.nb_conversations = texte(filtre, "Aucune conversation", couleur=SECONDAIRE, taille=9)
        self.nb_conversations.pack(side="left", padx=8)
        conteneur, self.table = tableau(conversations, (("Protocole", 85, "w"), ("Adresse et port A", 225, "w"),
                                                       ("Adresse et port B", 225, "w"), ("Trames", 85, "e"),
                                                       ("Octets", 105, "e")))
        conteneur.pack(fill="both", expand=True)

    def actualiser_actions(self):
        etat = "disabled" if self.app.occupee else "normal"
        for widget in (self.entree_chemin, self.entree_pas, self.parcourir, self.analyser_bouton, self.check_fenetre):
            widget.configure(state=etat)
        for widget in (self.entree_origine, self.entree_duree):
            widget.configure(state=etat if self.fenetre.get() else "disabled")
        self.exports_bouton.configure(state="normal" if self.dossier else "disabled")

    def choisir(self):
        fichier = filedialog.askopenfilename(parent=self.app.racine, title="Choisir une capture réseau",
                                             initialdir=PROJET.parent,
                                             filetypes=[("Captures réseau", ("*.pcap", "*.pcapng"))])
        if fichier and fichier != self.chemin.get():
            self.chemin.set(fichier)
            self.fenetre.set(False)
            self.actualiser_actions()

    def analyser(self):
        if self.app.occupee:
            return
        chemin = Path(self.chemin.get().strip().strip('"')).expanduser()
        try:
            if not chemin.is_file():
                raise ValueError("Choisis un fichier de capture existant avec le bouton Parcourir.")
            pas = lire_secondes(self.pas.get())
            if pas <= 0:
                raise ValueError("L’intervalle doit être strictement positif.")
            origine = lire_secondes(self.origine.get()) if self.fenetre.get() else None
            duree = lire_secondes(self.duree.get()) if self.fenetre.get() else None
            if duree is not None and duree <= 0:
                raise ValueError("La durée doit être strictement positive.")
        except (OSError, ValueError) as erreur:
            messagebox.showerror("Capture ou intervalle invalide", str(erreur), parent=self.app.racine)
            return

        def termine(resultat):
            capture, duree, serie, self.dossier = resultat
            self.afficher_capture(chemin, capture, duree, serie, pas)

        self.app.lancer(f"Analyse de {chemin.name}…", lambda: analyser_fichier(chemin, pas, origine, duree), termine)

    def afficher_capture(self, chemin, capture, duree, serie, pas):
        self.nom_capture.configure(text=chemin.name)
        moyenne = debit_mbit_s(capture.total.octets, duree)
        for kpi, valeur in zip(self.kpis, (capture.total.trames, capture.total.octets, duree, moyenne)):
            kpi.configure(text=nombre(valeur))
        self.qualite.configure(text=f"{nombre(capture.tronquees)} trames tronquées  ·  "
                              f"{nombre(capture.sans_date)} sans horodatage  ·  Intervalle de {nombre(pas, 6)} s")

        axe = self.debit.preparer({"Capture": serie}, "Sans débit calculable sur la fenêtre d’observation.")
        tracer_serie(axe, serie, "Débit", BLEU)
        preparer_axe(axe, duree, legende=False)
        axe.set_xlabel("Temps depuis le début de l’observation (s)")
        self.debit.canvas.draw_idle()
        self.afficher_protocoles(capture)
        self.afficher_tailles(capture)
        self.conversations = lignes_conversations(capture)
        self.afficher_conversations()

    def afficher_protocoles(self, capture):
        lignes = lignes_protocoles(capture)
        if not lignes:
            self.protocoles.effacer("Aucun protocole à afficher.")
            return
        axe = self.protocoles.preparer(aide="Une catégorie de protocole par trame.")
        parts = [octets * 100 / capture.total.octets if capture.total.octets else 0 for _, _, octets in lignes]
        barres = axe.barh([nom for nom, _, _ in lignes], parts, color=BLEU, height=0.56)
        axe.bar_label(barres, labels=[f"{nombre(p, 1)} %  ·  {nombre(n)} trames"
                                     for p, (_, n, _) in zip(parts, lignes)], padding=5, fontsize=9)
        axe.invert_yaxis()
        axe.set_xlim(0, 135)
        axe.set_xticks(range(0, 101, 25))
        axe.xaxis.set_major_formatter(PercentFormatter(100))
        axe.set_xlabel("Part du volume en octets")
        axe.grid(axis="x", color="#E0E8F0")
        axe.set_axisbelow(True)
        self.protocoles.canvas.draw_idle()

    def afficher_tailles(self, capture):
        if not capture.tailles:
            self.tailles.effacer("Aucune taille à afficher.")
            return
        axe = self.tailles.preparer(aide="Chaque trait correspond à une taille exacte.")
        tailles, effectifs = zip(*sorted(capture.tailles.items()))
        axe.vlines(tailles, 0, effectifs, color=BLEU, linewidth=1.6)
        axe.set_ylim(0, max(effectifs) * 1.08)
        axe.set_xlabel("Taille originale (octets)")
        axe.set_ylabel("Trames")
        axe.yaxis.set_major_locator(MaxNLocator(integer=True, nbins=5))
        axe.grid(axis="y", color="#E0E8F0")
        axe.set_axisbelow(True)
        self.tailles.canvas.draw_idle()

    def afficher_conversations(self):
        protocole = self.protocole.get()
        lignes = self.conversations if protocole == "Tous" else [c for c in self.conversations if c[0] == protocole]
        limite = 100
        self.nb_conversations.configure(text=f"{nombre(min(len(lignes), limite))} sur {nombre(len(lignes))} "
                                        "· triées par volume")
        remplir_tableau(self.table, ((proto, adresse_port(a, pa), adresse_port(b, pb), nombre(n), nombre(o))
                                      for proto, a, pa, b, pb, n, o in lignes[:limite]))


def main():
    racine = tk.Tk()
    Application(racine)
    racine.mainloop()


if __name__ == "__main__":
    main()
