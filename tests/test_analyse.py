"""Tests de l'analyse de l'historique (nas/analyse.py)."""
import os
import sys
import time
import unittest
from datetime import datetime
from unittest import mock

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
    # Séries artificielles aux variations brutales : pas de détection d'ouverture ici
    def setUp(self):
        self.patch = mock.patch.object(analyse, "CHUTE_OUVERTURE", 100)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()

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



class TestExport(unittest.TestCase):
    def test_valeurs_calculees(self):
        self.assertAlmostEqual(analyse.humidite_absolue(16, 70), 9.52, places=2)
        self.assertAlmostEqual(analyse.point_de_rosee(16, 70), 10.53, places=2)
        self.assertAlmostEqual(analyse.point_de_rosee(20, 100), 20.0, places=6)
        self.assertLess(analyse.point_de_rosee(20, 0), -50)     # pas d'erreur à 0 %

    def test_moyennes_par_10_min(self):
        # 18:00 à 18:14, puis rien jusqu'à 18:40 : les périodes vides n'ont pas de ligne
        mesures = serie([20.0] * 10 + [22.0] * 5) + serie([25.0], debut=T0 + 40 * MIN)
        lignes = analyse.lignes_export(mesures, 600)
        self.assertEqual([l[0] for l in lignes],
                         ["2026-12-01 18:00", "2026-12-01 18:10", "2026-12-01 18:40"])
        self.assertEqual(lignes[1][1:3], ["22.0", "60.0"])
        self.assertEqual(len(lignes[0]), len(analyse.colonnes_export(False)))
        self.assertEqual({l[-1] for l in lignes}, {"0"})
        self.assertEqual(lignes[0][3], f"{analyse.humidite_absolue(20, 60):.2f}")

    def test_jour_et_minute(self):
        mesures = serie([20.0, 21.0, 22.0], debut=T0 + 5 * 3600 + 58 * MIN)   # 23:58 à 00:00
        jours = analyse.lignes_export(mesures, analyse.JOUR)
        self.assertEqual([l[0] for l in jours], ["2026-12-01", "2026-12-02"])
        self.assertEqual(jours[0][1], "20.5")
        self.assertEqual(len(analyse.lignes_export(mesures, 60)), 3)

    def test_legende(self):
        mesures = serie([20.0, 21.0])
        legende = analyse.legende_export("10min", mesures, 1, "2026-12-01T18:00",
                                         datetime(2026, 12, 9, 10, 0))
        self.assertTrue(all(l.startswith("#") for l in legende))
        self.assertFalse([l for l in legende if "," in l])      # tableur : une seule colonne
        texte = "\n".join(legende)
        for attendu in ("moyennes par 10 minutes", "de 2026-12-01 18:00 à 2026-12-01 18:01",
                        "avant le 2026-12-01 18:00", "point_de_rosee_c", 'comment="#"'):
            self.assertIn(attendu, texte)
        self.assertIn("Mesures exclues : aucune",
                      "\n".join(analyse.legende_export("1h", mesures, 1, "", datetime.now())))


class TestSecondCapteur(unittest.TestCase):
    def test_courbe_deux_capteurs(self):
        niche = serie([20.0] * 5, debut=T0 + 20 * MIN)
        vide = serie([15.0] * 5, debut=T0, hum=81.0)
        points = analyse.courbe(niche, T0 + 30 * MIN, "24h", vide)
        self.assertEqual([p["time"][11:16] for p in points], ["18:00", "18:10", "18:20", "18:30"])
        self.assertEqual((points[0]["temp"], points[0]["temp2"]), (None, 15.0))
        self.assertEqual((points[2]["temp"], points[2]["hum2"]), (20.0, None))
        self.assertNotIn("temp2", analyse.courbe(niche, T0 + 30 * MIN, "24h")[0])

    def test_export_deux_capteurs(self):
        niche = serie([20.0] * 10)
        vide = serie([15.0] * 10, debut=T0 + 10 * MIN, hum=81.0)
        lignes = analyse.lignes_export(niche, 600, vide)
        self.assertEqual(len(analyse.colonnes_export(True)), 10)
        self.assertEqual(analyse.colonnes_export(True)[5], "vide_temperature_c")
        self.assertEqual([l[0][11:] for l in lignes], ["18:00", "18:10"])
        self.assertEqual(lignes[0][5:], ["", "", "", "", "0"])
        self.assertEqual(lignes[1][1:3], ["", ""])
        self.assertEqual(lignes[1][5:7], ["15.0", "81.0"])
        legende = analyse.legende_export("10min", niche + vide, 2, "", datetime.now(),
                                         "Vide technique")
        self.assertIn("Vide technique", "\n".join(legende))
        self.assertFalse([l for l in legende if "," in l])


class TestCarteCapteur2(unittest.TestCase):
    SEUILS = dict(SEUILS, ecart_eau_max=1.5)

    def test_risque(self):
        vide = serie([12.0] * 60, hum=81.0) + serie([12.0] * 60, debut=T0 + 60 * MIN, hum=79.0)
        niche = serie([16.0] * 120, hum=60.0)
        r = analyse.risque(vide, niche, T0 + 119 * MIN, analyse.JOUR, 1.5)
        self.assertEqual((r["hum_moy"], r["hum_min"], r["hum_max"]), (80.0, 79.0, 81.0))
        self.assertAlmostEqual(r["marge_min"], 12.0 - analyse.point_de_rosee(12.0, 81.0), places=0)
        self.assertEqual((r["eau"], r["eau_principal"]), (8.5, 8.2))   # 12 °C à 80 % contre 16 °C à 60 %
        self.assertEqual((r["ecart_moy"], r["ecart_max"], r["seuil_ecart"]), (0.4, 0.5, 1.5))
        self.assertIsNone(analyse.risque([], niche, T0, analyse.JOUR, 1.5))
        sans_niche = analyse.risque(vide, [], T0 + 119 * MIN, analyse.JOUR, 1.5)
        self.assertIsNone(sans_niche["eau_principal"])
        self.assertIsNone(sans_niche["ecart_moy"])

    def test_arrivee_d_eau(self):
        # Niche 17 °C / 62 % (≈ 9,0 g/m³) ; vide à 12 °C : 85 % normal, 99 % = +1,6 g/m³
        niche = serie([17.0] * 300, hum=62.0)
        vide = serie([12.0] * 30, hum=85.0) + serie([12.0] * 270, debut=T0 + 30 * MIN, hum=99.0)
        # 1 h 30 au-dessus : pas encore un événement
        self.assertEqual(analyse.evenements(niche[:120], T0 + 119 * MIN, self.SEUILS, vide[:120]), [])
        evts = analyse.evenements(niche, T0 + 299 * MIN, self.SEUILS, vide)
        self.assertEqual([(e["type"], e["en_cours"]) for e in evts], [("eau", True)])
        self.assertEqual((round(evts[0]["pic"], 1), evts[0]["seuil"]), (1.6, 1.5))
        self.assertEqual(evts[0]["duree"], 269 * MIN)
        # Humidité relative haute mais même eau que la niche : rien
        self.assertEqual(analyse.evenements(niche, T0 + 299 * MIN, self.SEUILS,
                                            serie([12.0] * 300, hum=85.0)), [])

    def test_analyser(self):
        niche = serie([20.0] * 30)
        self.assertIsNone(analyse.analyser(niche, T0 + 29 * MIN, self.SEUILS)["capteur2"])
        c2 = analyse.analyser(niche, T0 + 29 * MIN, self.SEUILS, serie([12.0] * 30, hum=81.0))["capteur2"]
        self.assertEqual(c2["stats"]["30min"]["hum"]["moy"], 81.0)
        self.assertEqual(c2["risque"]["24h"]["hum_max"], 81.0)
        self.assertEqual(c2["risque"]["24h"]["seuil_ecart"], 1.5)



def porte(avant=16.8, mini=14.8, retour=40):
    """Ouverture comme celle du 09/12 : 10 min stables, −2 °C en 4 min, remontée en 40 min."""
    temps = [avant] * 10 + [avant - (avant - mini) * k / 4 for k in range(1, 5)]
    temps += [mini + (avant - mini) * k / retour for k in range(1, retour + 1)] + [avant] * 10
    return serie(temps)


class TestOuvertures(unittest.TestCase):
    def test_detection(self):
        o, = analyse.ouvertures(porte())
        self.assertEqual(o["debut"], T0 + 10 * MIN)
        self.assertEqual((o["avant"], round(o["mini"], 1)), (16.8, 14.8))
        # fin : première mesure revenue à 0,3 °C de la température d'avant
        self.assertEqual(o["fin"], T0 + 47 * MIN)

    def test_derive_lente_ignoree(self):
        # −2 °C en 2 h : variation naturelle, pas une porte
        self.assertEqual(analyse.ouvertures(serie([16.8 - k / 60 for k in range(120)])), [])

    def test_en_cours_et_duree_maximale(self):
        mesures = serie([16.8] * 10 + [14.8] * 30)
        self.assertIsNone(analyse.ouvertures(mesures)[0]["fin"])
        mesures = serie([16.8] * 10 + [14.8] * 200)
        o, = analyse.ouvertures(mesures)
        self.assertLessEqual(o["fin"] - o["debut"], analyse.DUREE_MAX_OUVERTURE)

    def test_exclue_des_statistiques_mais_dans_les_evenements(self):
        mesures = porte()
        resultat = analyse.analyser(mesures, mesures[-1][0], dict(SEUILS, ecart_eau_max=1.5))
        # sans l'ouverture, le minimum serait 14,8 °C
        self.assertGreaterEqual(resultat["stats"]["24h"]["temp"]["min"], 16.5)
        self.assertEqual(resultat["ouvertures_exclues"]["24h"], 1)
        self.assertEqual(resultat["ouvertures"][0]["debut"], "2026-12-01 18:10:00")
        e, = resultat["evenements"]
        self.assertEqual((e["type"], e["chute"], e["en_cours"]), ("ouverture", 2.0, False))

    def test_colonne_de_l_export(self):
        lignes = analyse.lignes_export(porte(), 600)
        self.assertEqual([l[-1] for l in lignes], ["0", "1", "1", "1", "1", "0", "0"])


if __name__ == "__main__":
    unittest.main()
