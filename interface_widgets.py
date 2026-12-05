"""Composants de l’interface locale, indépendants du calcul des mesures."""

import tkinter as tk
from bisect import bisect_right
from tkinter import ttk

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure


FOND = "#F2F5F9"
BLANC = "#FFFFFF"
ENCRE = "#14263A"
SECONDAIRE = "#4B6075"
BORD = "#D8E2ED"
BLEU = "#0B618B"
ORANGE = "#B9471B"
VERT = "#116344"
ENTETE = "#14273E"
FONT = "Segoe UI"


def nombre(valeur, decimales=3):
    if valeur is None:
        return "—"
    if isinstance(valeur, int):
        return f"{valeur:,}".replace(",", " ")
    texte = f"{float(valeur):,.{decimales}f}".rstrip("0").rstrip(".")
    if valeur and float(valeur) < 10**-decimales:
        texte = f"{float(valeur):.3g}"
    return texte.replace(",", " ").replace(".", ",")


def texte(parent, libelle="", *, fond=BLANC, couleur=ENCRE, taille=10, gras=False, **options):
    return tk.Label(parent, text=libelle, bg=fond, fg=couleur, font=(FONT, taille, "bold" if gras else "normal"),
                    anchor="w", justify="left", **options)


def cadre(parent, fond=BLANC, **options):
    return tk.Frame(parent, bg=fond, **options)


def carte(parent, **options):
    return cadre(parent, highlightthickness=1, highlightbackground=BORD, highlightcolor=BORD, **options)


def configurer_style(racine):
    style = ttk.Style(racine)
    style.theme_use("clam")
    style.configure(".", font=(FONT, 10), foreground=ENCRE)
    style.configure("TButton", background=BLANC, bordercolor=BORD, lightcolor=BLANC,
                    darkcolor=BLANC, focusthickness=2, focuscolor=BLEU, padding=(12, 7))
    style.map("TButton", background=[("disabled", "#EAF0F5"), ("active", "#E5F0F7")],
              foreground=[("disabled", "#5F7285")])
    style.configure("Principal.TButton", background=BLEU, foreground=BLANC,
                    bordercolor=BLEU, lightcolor=BLEU, darkcolor=BLEU, font=(FONT, 10, "bold"))
    style.map("Principal.TButton", background=[("disabled", "#EAF0F5"), ("active", "#094F71")],
              foreground=[("disabled", "#5F7285")])
    style.configure("TNotebook", background=FOND, borderwidth=0, tabmargins=(0, 0, 0, 0))
    style.configure("TNotebook.Tab", background="#E7EDF5", foreground=SECONDAIRE,
                    padding=(15, 8), bordercolor=BORD, focuscolor=BLEU)
    style.map("TNotebook.Tab", background=[("selected", BLANC), ("active", "#EEF5FA")],
              foreground=[("selected", BLEU)])
    style.configure("TEntry", padding=(7, 5), bordercolor=BORD, fieldbackground=BLANC)
    style.configure("TCheckbutton", background=BLANC)
    style.configure("TMenubutton", background=BLANC, bordercolor=BORD, padding=(9, 7))
    style.configure("TCombobox", padding=(6, 4), bordercolor=BORD, fieldbackground=BLANC)
    style.map("TCombobox", fieldbackground=[("readonly", BLANC)], foreground=[("readonly", ENCRE)])
    style.configure("Treeview", background=BLANC, fieldbackground=BLANC, rowheight=27, borderwidth=0)
    style.configure("Treeview.Heading", background="#EBF1F7", bordercolor=BORD,
                    lightcolor="#EBF1F7", darkcolor="#EBF1F7", font=(FONT, 9, "bold"), padding=(6, 4))
    style.map("Treeview", background=[("selected", "#D7EBF5")], foreground=[("selected", ENCRE)])
    style.configure("Horizontal.TProgressbar", background=BLEU, troughcolor="#DCE6EF", bordercolor=FOND)


def indicateurs(parent, libelles):
    ligne = cadre(parent, FOND)
    valeurs = []
    for indice, libelle in enumerate(libelles):
        bloc = carte(ligne, padx=13, pady=7)
        bloc.grid(row=0, column=indice, sticky="nsew", padx=(0 if indice == 0 else 8, 0))
        ligne.columnconfigure(indice, weight=1, uniform="indicateur")
        texte(bloc, libelle, couleur=SECONDAIRE, taille=9).pack(fill="x")
        valeur = texte(bloc, "—", taille=19, gras=True)
        valeur.pack(fill="x")
        valeurs.append(valeur)
    return ligne, valeurs


def tableau(parent, colonnes, *, hauteur=5, defiler=True):
    conteneur = cadre(parent)
    table = ttk.Treeview(conteneur, columns=tuple(range(len(colonnes))), show="headings", height=hauteur)
    if defiler:
        defilement = ttk.Scrollbar(conteneur, orient="vertical", command=table.yview)
        table.configure(yscrollcommand=defilement.set)
        defilement.pack(side="right", fill="y")
    table.pack(side="left", fill="both", expand=True)
    for indice, (nom, largeur, alignement) in enumerate(colonnes):
        table.heading(indice, text=nom, anchor=alignement)
        table.column(indice, width=largeur, minwidth=largeur // 2, anchor=alignement,
                     stretch=alignement == "w")
    table.tag_configure("pair", background="#F4F7FA")
    return conteneur, table


def remplir_tableau(table, lignes):
    table.delete(*table.get_children())
    for indice, ligne in enumerate(lignes):
        table.insert("", "end", values=ligne, tags=("pair",) if indice % 2 else ())


class Graphe:
    def __init__(self, parent):
        self.bloc = cadre(parent)
        figure = Figure(figsize=(6, 3), dpi=100, layout="constrained", facecolor=BLANC)
        self.axe = figure.subplots()
        self.canvas = FigureCanvasTkAgg(figure, master=self.bloc)
        self.indice = texte(self.bloc, couleur=SECONDAIRE, taille=9, padx=5, pady=6)
        self.indice.pack(side="bottom", fill="x")
        self.canvas.get_tk_widget().pack(fill="both", expand=True)
        self.canvas.mpl_connect("motion_notify_event", self.survoler)
        self.canvas.mpl_connect("figure_leave_event", lambda _: self.indice.configure(text=self.aide))
        self.effacer("Aucune mesure")

    def preparer(self, series=None, aide=""):
        self.axe.clear()
        self.axe.tick_params(labelcolor=SECONDAIRE, color=BORD, labelsize=9)
        self.axe.spines[["top", "right"]].set_visible(False)
        self.axe.spines[["bottom", "left"]].set_color(BORD)
        self.series = series or {}
        serie = next(iter(self.series.values()), ())
        self.bornes = [float(i.debut) for i in serie]
        self.fin = float(serie[-1].fin) if serie else 0
        self.aide = "Survole la courbe pour lire un intervalle." if self.bornes else aide
        self.indice.configure(text=self.aide)
        return self.axe

    def effacer(self, message):
        axe = self.preparer()
        axe.set_axis_off()
        axe.text(0.5, 0.5, message, transform=axe.transAxes, ha="center", va="center",
                 fontsize=11, color=SECONDAIRE, wrap=True)
        self.canvas.draw_idle()

    def survoler(self, evenement):
        if evenement.inaxes is not self.axe or not self.bornes or evenement.xdata is None:
            self.indice.configure(text=self.aide)
            return
        temps = evenement.xdata
        if not 0 <= temps <= self.fin:
            self.indice.configure(text=self.aide)
            return
        position = bisect_right(self.bornes, temps) - 1
        premier, *autres = [(nom, serie[position]) for nom, serie in self.series.items()]
        debut, fin = nombre(premier[1].debut, 6), nombre(premier[1].fin, 6)
        lectures = [f"{nom}  {nombre(i.debit)} Mbit/s  ·  {nombre(i.octets)} octets"
                    for nom, i in [premier, *autres]]
        self.indice.configure(text=f"{debut} à {fin} s   |   " + "   |   ".join(lectures))
