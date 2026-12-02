"""Tests de l'analyse de l'historique (nas/analyse.py)."""
import os
import sys
import time
import unittest
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "nas"))

import analyse  # noqa: E402

SEUILS = {"temp_max": 30.0, "hum_max": 80.0, "temp_hysteresis": 1.0, "hum_hysteresis": 2.0}
T0 = datetime(2026, 12, 1, 18, 0).timestamp()
MIN = 60


def serie(temps, debut=T0, hum=60.0):
    """Une mesure par minute."""
    return [(debut + i * MIN, t, hum) for i, t in enumerate(temps)]


class TestLecture(unittest.TestCase):
    def test_lignes_abimees_ignorees(self):
        m = analyse.lire_mesures(["Date et Heure,Temperature_C,Humidite_Pct",
                                  "2026-12-01 18:00:00,17.8,61.3", "2026-12-01 18:01",
                                  "2026-12-01 18:02:00,nan,60", "abîmé,1,2", ""])
        self.assertEqual(m, [(T0, 17.8, 61.3)])

    @unittest.skipUnless(hasattr(time, "tzset"), "tzset indisponible")
    def test_changements_d_heure(self):
        ancien = os.environ.get("TZ")

        def restaurer():
            if ancien is None:
                os.environ.pop("TZ", None)
            else:
                os.environ["TZ"] = ancien
            time.tzset()
        self.addCleanup(restaurer)
        os.environ["TZ"] = "Europe/Paris"
        time.tzset()
        for lignes in (["2026-10-25 02:59:00", "2026-10-25 02:00:00", "2026-10-25 02:01:00"],
                       ["2027-03-28 01:59:00", "2027-03-28 03:00:00", "2027-03-28 03:01:00"]):
            m = analyse.lire_mesures([ligne + ",18,60" for ligne in lignes])
            self.assertEqual([b[0] - a[0] for a, b in zip(m, m[1:])], [60, 60])


class TestStatistiques(unittest.TestCase):
    def test_min_moy_max(self):
        s = analyse.statistiques(serie([10, 20, 30]), T0 + 2 * MIN, analyse.JOUR)
        self.assertEqual(s["temp"], {"min": 10, "moy": 20, "max": 30})
        self.assertEqual(s["couverture"], 180)

    def test_hors_periode(self):
        self.assertIsNone(analyse.statistiques(serie([10]), T0 + 2 * analyse.JOUR, analyse.JOUR))

    def test_tendance(self):
        jour = 24 * 60
        mesures = serie([18.0] * jour + [19.5] * 61)
        fin = mesures[-1][0]
        self.assertEqual(analyse.tendance(mesures, fin), {"temp": 1.5, "hum": 0.0})
        self.assertIsNone(analyse.tendance(mesures[100:], fin))


class TestEvenements(unittest.TestCase):
    def test_depassement_avec_hysteresis(self):
        # 29,5 est sous le seuil mais dans la marge : le dépassement continue
        mesures = serie([28, 31, 29.5, 32, 29, 28])
        e, = analyse.evenements(mesures, mesures[-1][0], SEUILS)
        self.assertEqual((e["type"], e["pic"], e["duree"], e["en_cours"]), ("temp", 32, 180, False))
        self.assertEqual(e["debut"], "2026-12-01 18:01:00")

    def test_seuil_atteint_sans_depassement(self):
        self.assertEqual(analyse.evenements(serie([30, 30]), T0 + MIN, SEUILS), [])

    def test_depassement_en_cours(self):
        e, = analyse.evenements(serie([31, 31]), T0 + 5 * MIN, SEUILS)
        self.assertTrue(e["en_cours"])
        self.assertEqual(e["duree"], 300)

    def test_coupure_pendant_un_depassement(self):
        mesures = serie([31, 31]) + serie([20], debut=T0 + 3600)
        coupure, depassement = analyse.evenements(mesures, T0 + 3600, SEUILS)
        self.assertEqual((coupure["type"], coupure["duree"]), ("coupure", 3540))
        self.assertEqual(depassement["duree"], 60)

    def test_coupure_en_cours(self):
        coupure, depassement = analyse.evenements(serie([31, 31]), T0 + 3600, SEUILS)
        self.assertTrue(coupure["en_cours"])
        self.assertFalse(depassement["en_cours"])

    def test_redemarrage_du_nas_non_signale(self):
        mesures = serie([20]) + serie([20], debut=T0 + 10 * MIN)
        self.assertEqual(analyse.evenements(mesures, T0 + 10 * MIN, SEUILS), [])

    def test_nombre_limite(self):
        mesures = serie([31, 20] * 12)
        liste = analyse.evenements(mesures, mesures[-1][0], SEUILS)
        self.assertEqual(len(liste), analyse.NB_EVENEMENTS)
        self.assertEqual(liste[0]["debut"], "2026-12-01 18:22:00")


class TestCourbe(unittest.TestCase):
    def test_trou_dans_les_mesures(self):
        mesures = serie([10, 20]) + serie([18], debut=T0 + 20 * MIN)
        points = analyse.courbe(mesures, T0 + 20 * MIN, "24h")
        self.assertEqual([p["temp"] for p in points], [15, None, 18])

    def test_sans_mesure(self):
        self.assertEqual(analyse.courbe([], T0, "7j"), [])
        self.assertEqual(analyse.analyser([], T0, SEUILS)["evenements"], [])


if __name__ == "__main__":
    unittest.main()
