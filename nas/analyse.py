"""Analyse de l'historique climat.csv pour le dashboard : courbes longues, statistiques,
tendance et événements récents. Aucune dépendance, aucune écriture.

Une mesure est un tuple (ts, temp, hum) ; ts est en secondes depuis l'époque, pour que les
durées restent justes lors des changements d'heure.
"""
import math
from datetime import datetime

HEURE = 3600
JOUR = 24 * HEURE

INTERVALLE_MESURES = 60         # une ligne par minute dans le CSV (INTERVALLE_ECRITURE)
JOURS_ANALYSES = 30             # les événements plus anciens ne sont pas recherchés
NB_LIGNES = JOURS_ANALYSES * JOUR // INTERVALLE_MESURES
DELAI_COUPURE = 15 * 60         # trou signalé comme une coupure (même délai que l'alerte ntfy)
NB_EVENEMENTS = 10              # la page en montre 3, les autres au survol de l'icône

# Courbes longues : durée affichée et durée de chaque point (moyenne)
PERIODES = {"24h": (JOUR, 10 * 60), "7j": (7 * JOUR, HEURE)}
PERIODES_STATS = {"30min": 30 * 60, "24h": JOUR, "7j": 7 * JOUR}

# Ouverture de porte probable : chute brusque de la température du capteur principal.
# Sur l'historique réel, seules les visites dans la cave atteignent ce seuil (−2 °C environ,
# retour en 45 à 60 min). Ces moments restent dans le CSV mais sont exclus des statistiques.
CHUTE_OUVERTURE = 0.8           # °C perdus…
FENETRE_CHUTE = 5 * 60          # …en 5 minutes au plus
RETOUR_OUVERTURE = 0.3          # fin : température revenue à 0,3 °C de celle d'avant
DUREE_MAX_OUVERTURE = 2 * HEURE

# Arrivée d'eau probable (second capteur) : l'air du vide technique contient plus d'eau que
# celui de la niche. Les deux suivent d'ordinaire le même air (écart observé : −0,7 à +0,2 g/m³).
DUREE_ECART_EAU = 2 * HEURE     # écart au-dessus du seuil pendant 2 h avant l'alerte
HYSTERESIS_ECART_EAU = 0.3      # g/m³, de l'ordre de la précision des capteurs

# Tendance : moyenne de la dernière heure, comparée à la même heure la veille
DUREE_TENDANCE = HEURE
MESURES_MIN_TENDANCE = 30       # sur 60 attendues, sinon pas de comparaison


def texte_heure(ts):
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")


def lire_mesures(lignes):
    """Convertit les lignes du CSV ; l'en-tête et les lignes abîmées sont ignorées."""
    mesures = []
    precedent = None
    for ligne in lignes:
        champs = ligne.split(",")
        if len(champs) != 3:
            continue
        try:
            moment = datetime.fromisoformat(champs[0])
            ts, temp, hum = moment.timestamp(), float(champs[1]), float(champs[2])
        except (ValueError, OverflowError, OSError):
            continue
        if not (math.isfinite(temp) and math.isfinite(hum)):
            continue
        if precedent is not None and ts < precedent:
            # Passage à l'heure d'hiver : l'heure lue est la seconde des deux
            ts = moment.replace(fold=1).timestamp()
        precedent = ts
        mesures.append((ts, temp, hum))
    mesures.sort(key=lambda m: m[0])    # horloge du NAS recalée
    return mesures


def depuis(mesures, debut, fin):
    return [m for m in mesures if debut <= m[0] <= fin]


def _moyenne(valeurs):
    return sum(valeurs) / len(valeurs)


def statistiques(mesures, maintenant, duree):
    """Min, moyenne et max sur la durée, ou None sans mesure."""
    fenetre = depuis(mesures, maintenant - duree, maintenant)
    if not fenetre:
        return None
    resultat = {"duree": duree, "couverture": min(duree, len(fenetre) * INTERVALLE_MESURES)}
    for nom, i in (("temp", 1), ("hum", 2)):
        valeurs = [m[i] for m in fenetre]
        resultat[nom] = {"min": min(valeurs), "moy": round(_moyenne(valeurs), 1),
                         "max": max(valeurs)}
    return resultat


def tendance(mesures, maintenant):
    """Écart entre la dernière heure et la même heure la veille, ou None faute de mesures."""
    recentes = depuis(mesures, maintenant - DUREE_TENDANCE, maintenant)
    veille = depuis(mesures, maintenant - JOUR - DUREE_TENDANCE, maintenant - JOUR)
    if min(len(recentes), len(veille)) < MESURES_MIN_TENDANCE:
        return None
    return {nom: round(_moyenne([m[i] for m in recentes]) - _moyenne([m[i] for m in veille]), 1)
            for nom, i in (("temp", 1), ("hum", 2))}


def _depassements(mesures, nom, i, seuil, hysteresis):
    """Mêmes règles que les alertes : fin du dépassement à « seuil - hystérésis »."""
    evenements = []
    actuel = None
    precedent = None
    for m in mesures:
        ts, valeur = m[0], m[i]
        if actuel and ts - precedent > DELAI_COUPURE:
            actuel["fin"] = precedent       # on ne sait pas ce qui s'est passé ensuite
            actuel = None
        if actuel is None:
            if valeur > seuil:
                actuel = {"type": nom, "debut": ts, "fin": None, "pic": valeur, "seuil": seuil}
                evenements.append(actuel)
        elif valeur <= seuil - hysteresis:
            actuel["fin"] = ts
            actuel = None
        else:
            actuel["pic"] = max(actuel["pic"], valeur)
        precedent = ts
    return evenements


def ouvertures(mesures):
    """Ouvertures de porte probables, dans l'ordre : {debut, fin, avant, mini}.

    debut : première mesure en baisse ; fin : retour à la température d'avant (au plus
    DUREE_MAX_OUVERTURE, ou dernière mesure avant une coupure), None si en cours.
    """
    resultat = []
    i, n = 0, len(mesures)
    while i < n:
        ts, temp, _ = mesures[i]
        # Référence : la mesure la plus chaude (la plus récente à égalité) des 5 min d'avant
        ref = None
        j = i - 1
        while j >= 0 and ts - mesures[j][0] <= FENETRE_CHUTE:
            if ref is None or mesures[j][1] > mesures[ref][1]:
                ref = j
            j -= 1
        if ref is None or mesures[ref][1] - temp < CHUTE_OUVERTURE:
            i += 1
            continue
        avant = mesures[ref][1]
        debut = mesures[ref + 1][0]
        fin, mini, k = None, temp, i
        while k < n:
            tk, temp_k, _ = mesures[k]
            if tk - mesures[k - 1][0] > DELAI_COUPURE or tk - debut > DUREE_MAX_OUVERTURE:
                fin = mesures[k - 1][0]
                break
            mini = min(mini, temp_k)
            if temp_k >= avant - RETOUR_OUVERTURE:
                fin = tk
                break
            k += 1
        resultat.append({"debut": debut, "fin": fin, "avant": avant, "mini": mini})
        if fin is None:
            break
        i = k + 1
    return resultat


def hors_ouvertures(mesures, liste):
    """Les mesures prises en dehors des ouvertures (une ouverture en cours court toujours)."""
    if not liste:
        return mesures
    return [m for m in mesures
            if not any(o["debut"] <= m[0] and (o["fin"] is None or m[0] <= o["fin"])
                       for o in liste)]


def _clore_si_muet(liste, mesures, maintenant):
    """Capteur muet depuis DELAI_COUPURE : ses événements en cours s'arrêtent à sa dernière
    mesure (on ne sait pas ce qui s'est passé ensuite). Retourne cette dernière mesure, ou None."""
    derniere = mesures[-1][0]
    if maintenant - derniere <= DELAI_COUPURE:
        return None
    for e in liste:
        if e["fin"] is None:
            e["fin"] = derniere
    return derniere


def evenements(mesures, maintenant, seuils, mesures2=None):
    """Derniers dépassements de seuil, ouvertures de porte et coupures de mesures, le plus
    récent d'abord.

    mesures2 : second capteur, dont seules les arrivées d'eau probables sont reprises
    (« eau » : écart d'humidité absolue avec le capteur principal, au-dessus du seuil 2 h).
    """
    liste = []
    if mesures2 and mesures:
        ecarts = ecarts_eau(mesures2, mesures)
        liste = [e for e in _depassements(ecarts, "eau", 1, seuils["ecart_eau_max"],
                                          HYSTERESIS_ECART_EAU)
                 if (maintenant if e["fin"] is None else e["fin"]) - e["debut"] >= DUREE_ECART_EAU]
        if ecarts:
            _clore_si_muet(liste, ecarts, maintenant)
    if mesures:
        principal = (_depassements(mesures, "temp", 1, seuils["temp_max"], seuils["temp_hysteresis"])
                     + _depassements(mesures, "hum", 2, seuils["hum_max"], seuils["hum_hysteresis"]))
        for avant, apres in zip(mesures, mesures[1:]):
            if apres[0] - avant[0] > DELAI_COUPURE:
                principal.append({"type": "coupure", "debut": avant[0], "fin": apres[0]})
        principal += [{"type": "ouverture", "debut": o["debut"], "fin": o["fin"],
                       "chute": round(o["avant"] - o["mini"], 1)} for o in ouvertures(mesures)]
        derniere = _clore_si_muet(principal, mesures, maintenant)
        if derniere is not None:
            principal.append({"type": "coupure", "debut": derniere, "fin": None})
        liste += principal
    return _finaliser(liste, maintenant)


def _finaliser(liste, maintenant):
    # Ce qui est en cours passe en premier, même commencé il y a longtemps
    liste.sort(key=lambda e: (e["fin"] is None, e["debut"]), reverse=True)
    return [dict(e, debut=texte_heure(e["debut"]), en_cours=e["fin"] is None,
                 duree=round((maintenant if e["fin"] is None else e["fin"]) - e["debut"]))
            for e in liste[:NB_EVENEMENTS]]


def ecarts_eau(mesures2, mesures):
    """Écart d'humidité absolue (g/m³) entre le second capteur et le principal, aux moments
    mesurés par les deux (même horodatage dans les deux CSV) : tuples (ts, ecart, ecart)."""
    principal = {ts: (t, h) for ts, t, h in mesures}
    resultat = []
    for ts, t, h in mesures2:
        if ts in principal:
            e = round(humidite_absolue(t, h) - humidite_absolue(*principal[ts]), 2)
            resultat.append((ts, e, e))
    return resultat


def risque(mesures2, mesures, maintenant, duree, seuil_ecart):
    """Carte du second capteur : humidité, marge avant condensation, et eau dans l'air
    comparée au capteur principal (écart moyen et maximal). None sans mesure."""
    fenetre = depuis(mesures2, maintenant - duree, maintenant)
    if not fenetre:
        return None
    rosees = [point_de_rosee(t, h) for _, t, h in fenetre]
    principal = depuis(mesures, maintenant - duree, maintenant)
    ecarts = [e for _, e, _ in ecarts_eau(fenetre, principal)]
    return {
        "hum_moy": round(_moyenne([h for _, _, h in fenetre]), 1),
        "hum_min": min(h for _, _, h in fenetre),
        "hum_max": max(h for _, _, h in fenetre),
        "ecart_moy": round(_moyenne(ecarts), 1) if ecarts else None,
        "ecart_max": round(max(ecarts), 1) if ecarts else None,
        "seuil_ecart": seuil_ecart,
        "marge_min": round(min(t - r for (_, t, _), r in zip(fenetre, rosees)), 1),
        "rosee_moy": round(_moyenne(rosees), 1),
        "eau": round(_moyenne([humidite_absolue(t, h) for _, t, h in fenetre]), 1),
        "eau_principal": (round(_moyenne([humidite_absolue(t, h) for _, t, h in principal]), 1)
                          if principal else None),
    }


def analyser(mesures, maintenant, seuils, mesures2=None):
    """mesures2 : second capteur, ou None s'il n'existe pas.

    Les statistiques ignorent les ouvertures de porte (pour les deux capteurs).
    """
    liste = ouvertures(mesures)
    propres = hors_ouvertures(mesures, liste)
    resultat = {
        "stats": {nom: statistiques(propres, maintenant, duree)
                  for nom, duree in PERIODES_STATS.items()},
        "tendance": tendance(propres, maintenant),
        "evenements": evenements(mesures, maintenant, seuils, mesures2),
        # Pour griser le graphique, et dire combien d'ouvertures sont exclues des calculs
        "ouvertures": [{"debut": texte_heure(o["debut"]),
                        "fin": None if o["fin"] is None else texte_heure(o["fin"])}
                       for o in liste],
        "ouvertures_exclues": {nom: sum(1 for o in liste if o["fin"] is None
                                        or o["fin"] >= maintenant - duree)
                               for nom, duree in PERIODES_STATS.items()},
        "capteur2": None,
    }
    if mesures2 is not None:
        propres2 = hors_ouvertures(mesures2, liste)
        resultat["capteur2"] = {
            "stats": {nom: statistiques(propres2, maintenant, duree)
                      for nom, duree in PERIODES_STATS.items()},
            "tendance": tendance(propres2, maintenant),
            "risque": {nom: risque(propres2, propres, maintenant, duree, seuils["ecart_eau_max"])
                       for nom, duree in PERIODES_STATS.items()},
        }
    return resultat


def courbe(mesures, maintenant, periode, mesures2=None):
    """Points moyennés, à intervalle régulier ; un point sans mesure vaut None (trait coupé).

    mesures2 : second capteur, ajouté aux mêmes points (clés temp2 et hum2).
    """
    duree, pas = PERIODES[periode]
    series = {"": mesures} if mesures2 is None else {"": mesures, "2": mesures2}
    groupes = {}
    for suffixe, serie in series.items():
        g = groupes[suffixe] = {}
        for ts, temp, hum in depuis(serie, maintenant - duree, maintenant):
            g.setdefault(int(ts // pas), []).append((temp, hum))
    if not any(groupes.values()):
        return []
    premier = min(min(g) for g in groupes.values() if g)
    points = []
    for n in range(premier, int(maintenant // pas) + 1):
        point = {"time": texte_heure(n * pas)}
        for suffixe, g in groupes.items():
            groupe = g.get(n)
            point["temp" + suffixe] = round(_moyenne([m[0] for m in groupe]), 1) if groupe else None
            point["hum" + suffixe] = round(_moyenne([m[1] for m in groupe]), 1) if groupe else None
        points.append(point)
    return points


# ============================================================
# EXPORT CSV
# ============================================================
# Précision : durée de chaque ligne (moyenne), libellé repris dans la légende du fichier
PRECISIONS = {
    "1min": (60, "chaque mesure (1 minute)"),
    "10min": (10 * 60, "moyennes par 10 minutes"),
    "1h": (HEURE, "moyennes par heure"),
    "1j": (JOUR, "moyennes par jour"),
}
COLONNES_EXPORT = ["date", "temperature_c", "humidite_pct", "humidite_absolue_g_m3",
                   "point_de_rosee_c"]
PREFIXE_CAPTEUR2 = "vide_"     # colonnes du second capteur : vide_temperature_c, etc.

# Formule de Magnus (au-dessus de l'eau)
MAGNUS_A, MAGNUS_B = 17.62, 243.12


def humidite_absolue(temp, hum):
    """Masse d'eau dans l'air, en g/m³."""
    pression = 6.112 * math.exp(MAGNUS_A * temp / (MAGNUS_B + temp)) * hum / 100   # hPa
    return 216.7 * pression / (273.15 + temp)


def point_de_rosee(temp, hum):
    """Température à laquelle l'eau de l'air se condense, en °C."""
    gamma = math.log(max(hum, 0.1) / 100) + MAGNUS_A * temp / (MAGNUS_B + temp)
    return MAGNUS_B * gamma / (MAGNUS_A - gamma)


def _debut_periode(ts, pas):
    """Début de la période, en heure locale (les jours commencent à minuit chez l'utilisateur)."""
    moment = datetime.fromtimestamp(ts)
    if pas >= JOUR:
        return moment.strftime("%Y-%m-%d")
    minutes = pas // 60
    minute = moment.minute - moment.minute % minutes if minutes < 60 else 0
    return moment.replace(minute=minute).strftime("%Y-%m-%d %H:%M")


def colonnes_export(avec_capteur2):
    colonnes = list(COLONNES_EXPORT)
    if avec_capteur2:
        colonnes += [PREFIXE_CAPTEUR2 + c for c in COLONNES_EXPORT[1:]]
    return colonnes + ["ouverture"]


def _moyennes_par_periode(mesures, pas):
    groupes = {}
    for ts, temp, hum in mesures:
        groupes.setdefault(_debut_periode(ts, pas), []).append(
            (temp, hum, humidite_absolue(temp, hum), point_de_rosee(temp, hum)))
    return {periode: [f"{_moyenne([g[i] for g in groupe]):.{decimales}f}"
                      for i, decimales in enumerate((1, 1, 2, 1))]
            for periode, groupe in groupes.items()}


def lignes_export(mesures, pas, mesures2=None):
    """Moyennes par période ; une période sans aucune mesure n'a pas de ligne.

    mesures2 : second capteur, dans des colonnes à la suite (vides s'il manque).
    Dernière colonne : 1 si la période contient une ouverture de porte probable.
    """
    vide = [""] * 4
    liste = ouvertures(mesures)
    perturbees = {_debut_periode(m[0], pas)
                  for m in mesures if m not in hors_ouvertures([m], liste)}
    niche = _moyennes_par_periode(mesures, pas)
    second = _moyennes_par_periode(mesures2, pas) if mesures2 is not None else {}
    lignes = []
    # Le texte AAAA-MM-JJ HH:MM se trie dans l'ordre chronologique
    for periode in sorted(niche.keys() | second.keys()):
        ligne = [periode] + niche.get(periode, vide)
        if mesures2 is not None:
            ligne += second.get(periode, vide)
        lignes.append(ligne + ["1" if periode in perturbees else "0"])
    return lignes


def legende_export(precision, mesures, nb_lignes, debut_analyse, exporte_le, nom_capteur2=None):
    """Lignes « # » placées en tête du fichier exporté.

    mesures : toutes les mesures exportées (pour la première et la dernière date) ;
    nom_capteur2 : nom du second capteur si ses colonnes sont présentes.
    """
    mesures = sorted(mesures, key=lambda m: m[0])
    colonnes2 = ""
    if nom_capteur2:
        colonnes2 = (
            f"  {PREFIXE_CAPTEUR2}...                mêmes valeurs pour le second capteur "
            f"(« {nom_capteur2} ») ;\n"
            "                          les quatre colonnes de mesure qui précèdent viennent du capteur\n"
            "                          principal. Une case vide : le capteur concerné n'a rien mesuré\n"
            "                          pendant la période.\n")
    exclues = (f"celles d'avant le {debut_analyse.replace('T', ' ')} (début de l'analyse "
               "réglé dans PloufNAS)" if debut_analyse else "aucune")
    # Aucune virgule dans la légende : un tableur la laisse ainsi dans la première colonne
    texte = f"""PloufNAS - mesures climat autour du NAS

Ce fichier contient la température et l'humidité relevées près du NAS par un capteur SHT31
relié à un Arduino (une mesure par minute). Il ajoute deux valeurs calculées à partir d'elles.
Les lignes qui commencent par « # » forment cette légende ; les données suivent au format CSV
standard : une ligne d'en-tête puis une ligne par période. Séparateur : la virgule.
Séparateur décimal : le point. Encodage : UTF-8. Cette légende ne contient aucune virgule :
chacune de ses lignes reste dans la première colonne d'un tableur.

Pour l'ouvrir :
  LibreOffice Calc ou Excel : importez le fichier avec la virgule comme séparateur et le point
    comme séparateur décimal (encodage UTF-8). Les données commencent sous la légende.
  Python (pandas) : pandas.read_csv avec l'option comment="#" ignore cette légende.

Exporté le : {exporte_le.strftime("%Y-%m-%d %H:%M")} (heure du NAS)
Mesures : de {texte_heure(mesures[0][0])[:16]} à {texte_heure(mesures[-1][0])[:16]}
Précision : {PRECISIONS[precision][1]}
Mesures exclues : {exclues}
Nombre de lignes de données : {nb_lignes}

Colonnes :
  date                    début de la période en heure locale du NAS (AAAA-MM-JJ HH:MM
                          ou AAAA-MM-JJ pour les moyennes par jour)
  temperature_c           température moyenne en °C (précision du capteur : ±0.2 °C environ)
  humidite_pct            humidité relative moyenne en % (précision du capteur : ±2 % environ)
  humidite_absolue_g_m3   masse d'eau contenue dans un mètre cube d'air en g/m³ (calculée)
  point_de_rosee_c        température en dessous de laquelle l'eau de l'air se condense
                          en °C (calculé)
{colonnes2}  ouverture               1 si la période contient une ouverture de porte probable
                          (chute brusque de la température du capteur principal) ; ces
                          mesures restent dans le fichier mais PloufNAS les exclut de ses
                          statistiques. Filtrez sur 0 pour faire de même.

Interprétation :
  - L'humidité relative dépend de la température : elle monte quand l'air se refroidit même
    sans apport d'eau. L'humidité absolue ne change que si de l'eau entre dans l'air ou en sort
    (porte ouverte ou temps humide par exemple) : c'est elle qu'il faut comparer d'un jour à
    l'autre.
  - Plus le point de rosée est proche de la température et plus le risque de condensation est
    grand : une surface plus froide que le point de rosée se couvre de buée. Un écart de moins
    de 3 °C mérite attention.
  - Les valeurs calculées utilisent la formule de Magnus. Leur précision découle de celle du
    capteur (environ ±0.3 g/m³ et ±0.5 °C).
  - Une période sans aucune mesure n'a pas de ligne : un saut dans les dates indique une
    coupure (capteur débranché ou NAS éteint par exemple). Une période incomplète est moyennée
    sur les mesures reçues.
"""
    return [("# " + ligne).rstrip() for ligne in texte.splitlines()]
