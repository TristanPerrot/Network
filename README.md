# Network · Sujet 17 · Analyseur de captures réseau

À volume et durée identiques, dans quelle mesure le débit moyen masque-t-il
les rafales ? Comment la largeur de l’intervalle modifie-t-elle le pic
mesuré ? L’analyseur lit les captures PCAP et PCAPNG hors ligne avec Scapy.
Matplotlib produit les figures. L’analyse peut s’exécuter sans Wireshark,
TShark ni Npcap.

## Installer sous Windows

Installez Python 3.12 en ajoutant `python.exe` au `PATH`. Dans PowerShell,
placez-vous dans le dossier contenant ce README. L’appel direct à Python
dans l’environnement virtuel évite toute modification de la politique
d’exécution PowerShell.

```powershell
python --version
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r .\requirements.txt
```

## Utiliser l’interface Windows

Double-cliquez sur `ouvrir-interface.cmd` dans le dossier `Project`, ou
lancez cette commande depuis PowerShell.

```powershell
.\.venv\Scripts\python.exe .\interface.py
```

L’interface utilise Tkinter, fourni avec l’installation standard de Python
pour Windows lorsque l’option **tcl/tk and IDLE** est activée. Elle traite
les fichiers sur le poste.

- **Expérience** — Lancez **Générer**, **Comparer**, puis **Valider avec
  TShark**, ou utilisez **Tout exécuter**. Le sélecteur **Intervalle**
  change la courbe et le tableau à 100 ms, 1 s ou 5 s. Survolez la courbe
  pour lire les octets et le débit des deux scénarios à cet instant.
  **Examiner** ouvre l’une des captures synthétiques avec la fenêtre
  d’observation commune de 20 s.
- **Capture personnelle** — Cliquez sur **Parcourir…**, choisissez un PCAP
  ou un PCAPNG, puis cliquez sur **Analyser**. Les onglets affichent le débit,
  la part du volume par protocole, les conversations TCP/UDP et la
  distribution des tailles. La fenêtre personnalisée utilise un début
  en secondes Unix UTC et une durée en secondes.
- **Ouvrir les exports** donne accès aux captures générées, aux CSV et aux
  figures PNG du travail affiché. Chaque expérience ou analyse crée
  un dossier distinct sous `resultats/interface`.

## Analyser une capture personnelle

```powershell
.\.venv\Scripts\python.exe .\trafic.py analyser 'C:\Captures\ma-capture.pcapng' --intervalle 0.1 --top 10 --sortie .\resultats\ma-capture
```

`--intervalle` vaut 1 s par défaut. Utilisez un point décimal dans les
commandes. `--origine` (secondes Unix UTC) et `--duree` (secondes) permettent
de fixer une fenêtre commune à plusieurs captures. Utilisez ces deux options
ensemble. Le dossier par défaut est `resultats/analyse-<nom-de-capture>`.
Une nouvelle exécution dans le même dossier remplace les exports de la commande.

| Sortie | Contenu |
| --- | --- |
| Terminal | Durées, trames, octets, débit moyen, protocoles, principales conversations et tailles fréquentes |
| `protocoles.csv` | Trames et octets par catégorie exclusive |
| `conversations.csv` | Conversations TCP/UDP bidirectionnelles triées par volume |
| `tailles.csv` | Nombre de trames pour chaque taille exacte, en octets |
| `debit.csv`, `debit.png` | Série de débit avec bornes relatives et volume de chaque intervalle |

Les CSV sont en UTF-8 avec virgule comme séparateur de colonne et point comme
séparateur décimal. Dans Excel en français, utilisez **Données > À partir du
texte/CSV**, choisissez la virgule comme délimiteur et, au besoin, des
paramètres régionaux anglophones pour les colonnes décimales dans Power Query.

## Conventions de mesure

- **Volume.** On additionne la longueur originale enregistrée dans le fichier
  (`frame.len` dans Wireshark), y compris pour les trames tronquées à la capture.
  Les en-têtes inclus dans cette longueur sont comptés. Le préambule, les
  intervalles intertrames et un éventuel FCS absent de la capture ne sont pas ajoutés.
- **Classement.** Chaque trame reçoit une catégorie. Un ARP rencontré avant IP
  est classé `ARP`. Pour le premier en-tête IPv4 ou IPv6 décodé, un en-tête
  TCP, UDP, ICMP ou ICMPv6 accessible après IP et ses extensions reconnues
  donne la catégorie. Les autres trames IP, dont les fragments sans en-tête
  de transport exploitable, vont dans `IPv4 autre` ou `IPv6 autre`. Le reste est
  `Non reconnu`. Les en-têtes encapsulés dans un tunnel IP ou cités par ICMP
  ne sont pas comptés séparément. La conversation est identifiée par le
  protocole et les deux couples `(adresse, port)` triés pour réunir l’aller
  et le retour.
- **Temps.** La durée entre les trames va du plus ancien au plus récent
  horodatage, dans quelque ordre que soient les trames dans le fichier.
  Par défaut, elle sert de durée d’observation. Avec une fenêtre explicite,
  toutes les trames horodatées doivent se trouver entre son début inclus
  et sa fin exclue. Cette fenêtre couvre aussi le silence avant la première
  trame et après la dernière.
- **Intervalles.** Chaque intervalle inclut sa borne gauche et exclut sa borne
  droite. Une trame à une frontière interne va dans l’intervalle suivant.
  Pour une fenêtre déduite des dates de la capture, la dernière trame reste
  dans le dernier intervalle même si elle se trouve sur sa borne droite.
  Les intervalles vides valent zéro. Un dernier intervalle plus court utilise
  sa durée effective.
- **Débits.** Le débit en Mbit/s vaut `8 × octets / (durée en s × 1 000 000)`.
  La moyenne utilise la fenêtre entière et le pic est le maximum des débits
  par intervalle. Le rapport pic/moyenne est sans unité.
- **Cas limites.** Sans fenêtre explicite, une capture vide a une durée
  non calculable et une capture dont toutes les trames ont la même date
  a une durée de 0 s. Dans les deux cas, le débit est signalé comme non
  calculable et son CSV contient uniquement les en-têtes. Sur une fenêtre
  explicite, une capture vide donne des débits nuls. Une trame sans date
  reste dans les totaux, mais les mesures temporelles ne sont pas calculables.

Scapy fournit les octets disponibles, la longueur originale et la date de chaque
trame. L’analyseur met à jour la distribution, la catégorie et, le cas échéant,
la conversation. Il soustrait l’origine à la date et ajoute la longueur au
volume de l’intervalle correspondant. Le classement temporel utilise des
fractions exactes. Le débit calculé dans cet intervalle donne la hauteur
du palier sur la courbe.

## Reproduire l’expérience

```powershell
.\.venv\Scripts\python.exe .\trafic.py experience
```

Les résultats s’écrivent dans `resultats/experience`. Les deux fichiers
`synthetique-regulier.pcapng` et `synthetique-rafales.pcapng` portent aussi
un commentaire de trame qui indique leur origine synthétique. Ils contiennent
les mêmes 400 trames Ethernet de 700 ou 1 300 octets, dans le même ordre.
Le trafic utilise un échange UDP/IPv4 et un échange TCP/IPv6 dont le début
de connexion est supposé antérieur à la capture. Tout est généré dans les
fichiers, sans émission réseau ni tirage aléatoire.

L’origine commune est `1767225600` en secondes Unix et la fenêtre est
`[0, 20[` s en temps relatif. Le scénario régulier place une trame toutes
les 50 ms. Le scénario en rafales place les trames toutes les 400 µs, par
groupes de 200 démarrant à 0 s et à 12,02 s. La commande compare les mesures
à 100 ms, 1 s et 5 s. Pour chacune des six séries, elle vérifie que la somme
des octets des intervalles égale le volume de la capture.

`comparaison.csv` contient les six mesures et les totaux de contrôle.
`comparaison.png` superpose les scénarios avec une échelle verticale commune
dans chaque panneau. Les trois panneaux ont des échelles verticales propres
pour que les deux séries restent visibles. Les six `debit-*.csv` contiennent
les paliers de débit. Pour réanalyser un scénario avec la CLI habituelle et
la fenêtre de l’expérience, utilisez cette commande.

```powershell
.\.venv\Scripts\python.exe .\trafic.py analyser .\resultats\experience\synthetique-rafales.pcapng --intervalle 0.1 --origine 1767225600 --duree 20
```

## Vérifier les mesures

### Tests Python

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s .\tests -v
```

Les tests lisent de vrais fichiers PCAP et PCAPNG dans un dossier temporaire.
Ils couvrent le regroupement aller-retour, les trames tronquées, les
frontières de mesure, les intervalles vides ou partiels, l’absence
d’horodatage et l’identité des trames synthétiques.

### Référence TShark

La démonstration cherche TShark dans le `PATH` et dans les emplacements
usuels de Wireshark sous `Program Files`. Si nécessaire, indiquez son chemin.

```powershell
.\.venv\Scripts\python.exe .\trafic.py experience --tshark 'C:\Program Files\Wireshark\tshark.exe'
```

TShark compte les trames et fournit leurs longueurs `frame.len`.
Son agrégateur `io,stat` fournit indépendamment les octets par intervalle.
La première trame fixe la même origine pour les deux outils. Les intervalles
après la fin des données TShark sont complétés avec zéro jusqu’à 20 s.
Les écarts `Python − TShark` figurent dans `validation-totaux.csv` et
`validation-intervalles.csv`. `validation-tshark.txt` indique la version,
les écarts maximaux ou la raison pour laquelle la comparaison est en attente.
Si TShark est absent, l’expérience produit ses mesures et sa figure. La
comparaison des trames, du volume et des octets par intervalle reste à exécuter.

### Vérification manuelle dans Wireshark

1. Ouvrez l’une des captures synthétiques et effacez le filtre d’affichage.
   Dans **Statistics > Capture File Properties**, relevez **Packets** et
   **Bytes** dans la colonne **Captured**. Comparez au nombre de trames et
   au volume du scénario dans `comparaison.csv`. [Propriétés du fichier de capture](https://www.wireshark.org/docs/wsug_html_chunked/ChStatSummary.html)
2. Dans **Statistics > I/O Graphs**, conservez une courbe active avec le
   filtre vide. Choisissez **SUM(Y Field)** dans **Y Axis** et `frame.len`
   dans **Y Field**. Conservez un facteur Y de 1 et désactivez la moyenne
   glissante. Sélectionnez **100 ms**, **1 sec** puis **5 sec**. [Graphiques d’E/S de Wireshark](https://www.wireshark.org/docs/wsug_html_chunked/ChStatIOGraphs.html)
3. Gardez l’axe en temps relatif. Exportez chaque graphe en CSV via
   **Save As…** et comparez la valeur de chaque intervalle à la colonne
   `octets` du `debit-*.csv` correspondant. Traitez les intervalles
   silencieux omis comme des zéros jusqu’à 20 s. Répétez pour l’autre capture.

## Résultats mesurés et limites

Les deux captures donnent 400 000 octets en 20 s, soit 0,16 Mbit/s de
moyenne. Le pic du trafic régulier reste à 0,16 Mbit/s aux trois résolutions.
Pour les rafales, le pic passe de 16 Mbit/s à 100 ms à 1,6 Mbit/s à 1 s,
puis à 0,32 Mbit/s à 5 s. Cela représente 100, 10 et 2 fois la moyenne.
TShark 4.6.8 a donné les mêmes totaux et les mêmes volumes sur les 448
intervalles des deux captures.

Une rafale à cheval sur deux intervalles peut donner un pic plus faible.
Le débit de capture à la couche liaison repose sur les longueurs
originales enregistrées par le point de capture. Les catégories et
conversations dépendent des en-têtes que Scapy peut décoder. Pour les PCAPNG
à plusieurs interfaces, les dates sont supposées provenir de la même
horloge. Les décalages d’horloge par interface (`if_tsoffset`) ne sont pas
appliqués par le lecteur utilisé. Si plus d’un million d’intervalles sont
requis, la CLI demande d’augmenter le pas pour borner la mémoire du tracé.
