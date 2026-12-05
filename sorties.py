"""Exports CSV, tableaux de terminal et graphiques PNG."""

import csv

from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator

from mesures import debit_mbit_s


def ecrire_csv(chemin, colonnes, lignes):
    with chemin.open("w", encoding="utf-8", newline="") as fichier:
        tableau = csv.writer(fichier)
        tableau.writerow(colonnes)
        tableau.writerows(lignes)


def afficher_mesure(valeur, unite):
    if valeur is None:
        return "non calculable"
    return f"{float(valeur):.9g} {unite}"


def afficher_table(titre, colonnes, lignes):
    print(f"\n{titre}")
    if not lignes:
        print("  Aucune donnée.")
        return
    largeurs = [max(len(str(v)) for v in cellule) for cellule in zip(colonnes, *lignes)]
    for ligne in [colonnes, *lignes]:
        print("  " + "  ".join(str(v).ljust(n) for v, n in zip(ligne, largeurs)).rstrip())


def lignes_protocoles(capture):
    protocoles = sorted(capture.protocoles.items(), key=lambda p: (-p[1].octets, p[0]))
    return [(nom, v.trames, v.octets) for nom, v in protocoles]


def lignes_conversations(capture):
    conversations = sorted(capture.conversations.items(), key=lambda p: (-p[1].octets, p[0]))
    return [(proto, *a, *b, v.trames, v.octets) for (proto, a, b), v in conversations]


def adresse_port(adresse, port):
    return f"[{adresse}]:{port}" if ":" in adresse else f"{adresse}:{port}"


def exporter_analyse(sortie, capture, duree, serie, pas):
    sortie.mkdir(parents=True, exist_ok=True)
    ecrire_csv(sortie / "protocoles.csv", ("protocole", "trames", "octets"), lignes_protocoles(capture))
    ecrire_csv(sortie / "conversations.csv", (
        "protocole", "adresse_a", "port_a", "adresse_b", "port_b", "trames", "octets"
    ), lignes_conversations(capture))
    ecrire_csv(sortie / "tailles.csv", ("taille_octets", "trames"), sorted(capture.tailles.items()))
    exporter_serie(sortie / "debit.csv", serie)

    fig = Figure(figsize=(9, 3.8), layout="constrained")
    axe = fig.subplots()
    axe.set_title(f"Débit par intervalle de {float(pas):g} s", loc="left", weight="bold")
    tracer_serie(axe, serie, "Débit par intervalle", "#0B618B")
    preparer_axe(axe, duree)
    axe.set_xlabel("Temps depuis le début de l’observation (s)")
    fig.savefig(sortie / "debit.png", dpi=150)


def afficher_analyse(chemin, sortie, capture, duree, top):
    print(f"Capture {chemin.name}")
    print(f"  Durée entre les trames     {afficher_mesure(capture.duree, 's')}")
    print(f"  Durée d’observation        {afficher_mesure(duree, 's')}")
    print(f"  Nombre de trames           {capture.total.trames}")
    print(f"  Volume original            {capture.total.octets} octets")
    print(f"  Débit moyen                {afficher_mesure(debit_mbit_s(capture.total.octets, duree), 'Mbit/s')}")
    print(f"  Trames tronquées / sans date   {capture.tronquees} / {capture.sans_date}")
    afficher_table("Répartition par protocole", ("Protocole", "Trames", "Octets"), lignes_protocoles(capture))
    lignes_top = [(proto, adresse_port(a, pa), adresse_port(b, pb), trames, octets)
                  for proto, a, pa, b, pb, trames, octets in lignes_conversations(capture)[:top]]
    afficher_table("Conversations TCP/UDP par volume", ("Protocole", "A", "B", "Trames", "Octets"), lignes_top)
    afficher_table("Tailles les plus fréquentes", ("Taille (octets)", "Trames"), capture.tailles.most_common(10))
    print(f"\nExports dans {sortie.resolve()}")


def exporter_serie(chemin, serie):
    ecrire_csv(chemin, ("debut_s", "fin_s", "octets", "debit_mbit_s"), (
        (float(i.debut), float(i.fin), i.octets, float(i.debit)) for i in serie
    ))


def tracer_serie(axe, serie, etiquette, couleur, style="-"):
    if not serie:
        axe.text(0.5, 0.5, "Débit non calculable", transform=axe.transAxes, ha="center", va="center")
        return
    bornes = [float(i.debut) for i in serie] + [float(serie[-1].fin)]
    axe.stairs([float(i.debit) for i in serie], bornes, baseline=None,
               color=couleur, linewidth=1.7, linestyle=style, label=etiquette)


def preparer_axe(axe, duree, legende=True):
    axe.set_ylabel("Débit (Mbit/s)")
    if duree:
        axe.set_xlim(0, float(duree))
    axe.set_ylim(bottom=0)
    axe.yaxis.set_major_locator(MaxNLocator(nbins=5))
    axe.grid(axis="y", color="#DCE3EA")
    axe.set_axisbelow(True)
    axe.spines[["right", "top"]].set_visible(False)
    if legende and axe.get_legend_handles_labels()[0]:
        axe.legend(loc="upper right", frameon=False)


def tracer_comparaison(chemin, pas_disponibles, series, duree):
    fig = Figure(figsize=(10, 7.5), layout="constrained")
    axes = fig.subplots(len(pas_disponibles), 1, sharex=True)
    fig.suptitle("Trafic régulier et trafic en rafales", x=0.07, ha="left", fontsize=16, weight="bold")
    for index, (pas, axe) in enumerate(zip(pas_disponibles, axes)):
        axe.set_title(f"Intervalle de {float(pas):g} s", loc="left", weight="bold", fontsize=11)
        tracer_scenarios(axe, series, pas, duree, legende=index == 0)
    axes[-1].set_xlabel("Temps depuis le début de l’observation (s)")
    fig.savefig(chemin, dpi=165)


def tracer_scenarios(axe, series, pas, duree, legende=True):
    tracer_serie(axe, series["rafales", pas], "Rafales", "#B9471B")
    tracer_serie(axe, series["regulier", pas], "Régulier", "#0B618B", "--")
    preparer_axe(axe, duree, legende=legende)
