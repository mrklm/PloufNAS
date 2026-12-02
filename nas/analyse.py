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


def evenements(mesures, maintenant, seuils):
    """Derniers dépassements de seuil et coupures de mesures, le plus récent d'abord."""
    if not mesures:
        return []
    liste = (_depassements(mesures, "temp", 1, seuils["temp_max"], seuils["temp_hysteresis"])
             + _depassements(mesures, "hum", 2, seuils["hum_max"], seuils["hum_hysteresis"]))
    for avant, apres in zip(mesures, mesures[1:]):
        if apres[0] - avant[0] > DELAI_COUPURE:
            liste.append({"type": "coupure", "debut": avant[0], "fin": apres[0]})
    derniere = mesures[-1][0]
    if maintenant - derniere > DELAI_COUPURE:
        for e in liste:
            if e["fin"] is None:
                e["fin"] = derniere
        liste.append({"type": "coupure", "debut": derniere, "fin": None})

    # Ce qui est en cours passe en premier, même commencé il y a longtemps
    liste.sort(key=lambda e: (e["fin"] is None, e["debut"]), reverse=True)
    return [dict(e, debut=texte_heure(e["debut"]), en_cours=e["fin"] is None,
                 duree=round((maintenant if e["fin"] is None else e["fin"]) - e["debut"]))
            for e in liste[:NB_EVENEMENTS]]


def analyser(mesures, maintenant, seuils):
    return {
        "stats": {nom: statistiques(mesures, maintenant, duree)
                  for nom, duree in PERIODES_STATS.items()},
        "tendance": tendance(mesures, maintenant),
        "evenements": evenements(mesures, maintenant, seuils),
    }


def courbe(mesures, maintenant, periode):
    """Points moyennés, à intervalle régulier ; un point sans mesure vaut None (trait coupé)."""
    duree, pas = PERIODES[periode]
    groupes = {}
    for ts, temp, hum in depuis(mesures, maintenant - duree, maintenant):
        groupes.setdefault(int(ts // pas), []).append((temp, hum))
    if not groupes:
        return []
    points = []
    for n in range(min(groupes), int(maintenant // pas) + 1):
        groupe = groupes.get(n)
        points.append({
            "time": texte_heure(n * pas),
            "temp": round(_moyenne([g[0] for g in groupe]), 1) if groupe else None,
            "hum": round(_moyenne([g[1] for g in groupe]), 1) if groupe else None,
        })
    return points
