"""Tests du dashboard Flask (ignorés si Flask n'est pas installé)."""
import base64
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "nas"))

try:
    import flask  # noqa: F401
except ImportError:
    flask = None

import config  # noqa: E402

if flask is not None:
    import dashboard  # noqa: E402


def auth(mdp):
    return {"Authorization": "Basic " + base64.b64encode(f":{mdp}".encode()).decode()}


class TestDernieresLignes(unittest.TestCase):
    def test_fin_de_fichier(self):
        with tempfile.TemporaryDirectory() as d:
            chemin = os.path.join(d, "f.csv")
            with open(chemin, "w") as f:
                f.write("".join(f"ligne {i}\n" for i in range(5000)))
            if flask is None:
                self.skipTest("Flask non installé")
            lignes = dashboard.lire_dernieres_lignes(chemin, 3, taille_bloc=64)
        self.assertEqual(lignes, ["ligne 4997", "ligne 4998", "ligne 4999"])


@unittest.skipIf(flask is None, "Flask non installé")
class TestEtatMesures(unittest.TestCase):
    MESURES = [{"time": "2026-11-27 14:16:05", "temp": 17.1, "hum": 57.8}]

    def etat(self, maintenant):
        return dashboard.etat_mesures(self.MESURES, datetime.fromisoformat(maintenant))

    def test_a_jour(self):
        etat = self.etat("2026-11-27 14:17:00")
        self.assertEqual(etat["age"], 55)
        self.assertTrue(etat["a_jour"])
        self.assertTrue(etat["meme_jour"])

    def test_perime_le_meme_jour(self):
        etat = self.etat("2026-11-27 14:21:06")
        self.assertFalse(etat["a_jour"])
        self.assertTrue(etat["meme_jour"])

    def test_perime_un_autre_jour(self):
        etat = self.etat("2026-11-28 08:00:00")
        self.assertFalse(etat["a_jour"])
        self.assertFalse(etat["meme_jour"])

    def test_horloge_en_retard(self):
        self.assertEqual(self.etat("2026-11-27 14:00:00")["age"], 0)

    def test_sans_mesure(self):
        etat = dashboard.etat_mesures([])
        self.assertEqual((etat["mesures"], etat["age"], etat["a_jour"]), ([], None, False))

    def test_horodatage_illisible(self):
        etat = dashboard.etat_mesures([{"time": "abîmé", "temp": 1.0, "hum": 1.0}])
        self.assertIsNone(etat["age"])
        self.assertFalse(etat["a_jour"])


@unittest.skipIf(flask is None, "Flask non installé")
class TestApi(unittest.TestCase):
    def setUp(self):
        self.dossier = tempfile.TemporaryDirectory()
        d = self.dossier.name
        self.chemin_config = os.path.join(d, "config.json")
        cfg = dict(config.DEFAUTS, mot_de_passe_hash=config.hacher_mot_de_passe("secret123"),
                   ntfy_url="http://localhost:8080/topic-tres-secret")
        config.enregistrer(cfg, self.chemin_config)
        with open(os.path.join(d, "climat.csv"), "w") as f:
            f.write("Date et Heure,Temperature_C,Humidite_Pct\n")
            for i in range(40):
                f.write(f"2026-11-12 10:{i:02d}:00,22.{i % 10},5{i % 10}.0\n")
            f.write("ligne abîmée\n")
        self.patch = mock.patch.object(config, "CHEMIN_CONFIG", self.chemin_config)
        self.patch.start()
        self.patch_limiteur = mock.patch.object(dashboard, "limiteur", dashboard.Limiteur())
        self.patch_limiteur.start()
        # Données de test en dents de scie : pas de détection d'ouverture de porte
        self.patch_ouverture = mock.patch.object(dashboard.analyse, "CHUTE_OUVERTURE", 100)
        self.patch_ouverture.start()
        self.client = dashboard.app.test_client()

    def tearDown(self):
        self.patch_ouverture.stop()
        self.patch_limiteur.stop()
        self.patch.stop()
        self.dossier.cleanup()

    def post(self, donnees, headers=None):
        return self.client.post("/api/config", data=json.dumps(donnees),
                                content_type="application/json", headers=headers or {})

    def test_api_mesures(self):
        data = self.client.get("/api").get_json()
        mesures = data["mesures"]
        self.assertEqual(len(mesures), dashboard.NB_POINTS)
        self.assertEqual(mesures[-1], {"time": "2026-11-12 10:39:00", "temp": 22.9, "hum": 59.0})
        self.assertFalse(data["a_jour"])   # mesures de test anciennes
        self.assertGreater(data["age"], 0)

    def test_courbe(self):
        maintenant = datetime(2026, 11, 12, 10, 39, 30).timestamp()
        with mock.patch.object(dashboard.time, "time", return_value=maintenant):
            points = self.client.get("/api/courbe/24h").get_json()
            self.assertEqual([p["time"][11:16] for p in points],
                             ["10:00", "10:10", "10:20", "10:30"])
        self.assertEqual(self.client.get("/api/courbe/1an").status_code, 404)

    def test_analyse_et_debut(self):
        maintenant = datetime(2026, 11, 12, 10, 39, 30).timestamp()
        with mock.patch.object(dashboard.time, "time", return_value=maintenant):
            stats = self.client.get("/api/analyse").get_json()["stats"]["24h"]
            self.assertEqual(stats["couverture"], 40 * 60)
            r = self.post({"analyse": {"debut": "2026-11-12T10:30"}}, auth("secret123"))
            self.assertEqual(r.status_code, 200)
            stats = self.client.get("/api/analyse").get_json()["stats"]["24h"]
            self.assertEqual(stats["couverture"], 10 * 60)

    def test_analyse_relit_le_csv_modifie(self):
        chemin = os.path.join(self.dossier.name, "climat.csv")
        h = dashboard.Historique()
        self.assertEqual(len(h.lire(chemin)), 40)
        with open(chemin, "a") as f:
            f.write("2026-11-12 10:40:00,22.0,50.0\n")
        self.assertEqual(len(h.lire(chemin)), 41)
        os.remove(chemin)
        self.assertEqual(h.lire(chemin), [])

    def export(self, **params):
        return self.client.get("/api/export", query_string=params)

    def test_export_dates(self):
        r = self.export(periode="dates", du="2026-11-12", au="2026-11-12", precision="10min")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.mimetype, "text/csv")
        self.assertIn('filename="ploufnas_climat_2026-11-12_2026-11-12_10min.csv"',
                      r.headers["Content-Disposition"])
        lignes = r.get_data(as_text=True).splitlines()
        donnees = [l for l in lignes if not l.startswith("#")]
        self.assertTrue(lignes[0].startswith("# PloufNAS"))
        self.assertEqual(donnees[0], ",".join(dashboard.analyse.colonnes_export(False)))
        self.assertEqual([l[:16] for l in donnees[1:]],
                         ["2026-11-12 10:00", "2026-11-12 10:10", "2026-11-12 10:20",
                          "2026-11-12 10:30"])
        jour = self.export(periode="dates", du="2026-11-01", au="2026-11-30", precision="1j")
        self.assertEqual(jour.get_data(as_text=True).splitlines()[-1][:11], "2026-11-12,")

    def test_export_debut_analyse(self):
        r = self.post({"analyse": {"debut": "2026-11-12T10:30"}}, auth("secret123"))
        self.assertEqual(r.status_code, 200)
        params = dict(periode="dates", du="2026-11-12", au="2026-11-12", precision="1min")
        texte = self.export(debut_analyse="1", **params).get_data(as_text=True)
        self.assertIn("avant le 2026-11-12 10:30", texte)
        self.assertEqual(len([l for l in texte.splitlines() if not l.startswith("#")]), 1 + 10)
        texte = self.export(debut_analyse="0", **params).get_data(as_text=True)
        self.assertEqual(len([l for l in texte.splitlines() if not l.startswith("#")]), 1 + 40)

    def test_export_tout_l_historique(self):
        maintenant = datetime(2027, 6, 1).timestamp()     # au-delà des 30 jours en cache
        with mock.patch.object(dashboard.time, "time", return_value=maintenant):
            r = self.export(periode="tout", precision="1h")
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.get_data(as_text=True).splitlines()[-1][:17], "2026-11-12 10:00,")
            self.assertEqual(self.export(periode="7j", precision="1h").status_code, 404)

    def test_export_parametres_invalides(self):
        for params in ({"periode": "1an", "precision": "1h"},
                       {"periode": "7j", "precision": "2min"},
                       {"periode": "dates", "precision": "1h", "du": "2026-11-13", "au": "2026-11-12"},
                       {"periode": "dates", "precision": "1h", "du": "hier"}):
            with self.subTest(params=params):
                r = self.export(**params)
                self.assertEqual(r.status_code, 400)
                self.assertTrue(r.get_json()["message"])

    def ecrire_capteur2(self, nombre=2):
        if nombre == 2:
            self.assertEqual(self.post({"capteurs": {"nombre": 2}}, auth("secret123")).status_code, 200)
        with open(os.path.join(self.dossier.name, "vide.csv"), "w") as f:
            f.write("Date et Heure,Temperature_C,Humidite_Pct\n")
            for i in range(20, 40):
                f.write(f"2026-11-12 10:{i:02d}:00,15.0,81.0\n")

    def test_second_capteur_absent(self):
        # Réglé à 1 : vide.csv est ignoré même s'il existe
        self.ecrire_capteur2(nombre=1)
        self.assertIsNone(self.client.get("/api").get_json()["capteur2"])
        maintenant = datetime(2026, 11, 12, 10, 39, 30).timestamp()
        with mock.patch.object(dashboard.time, "time", return_value=maintenant):
            self.assertNotIn("temp2", self.client.get("/api/courbe/24h").get_json()[0])
        texte = self.export(periode="dates", du="2026-11-12", au="2026-11-12",
                            precision="10min").get_data(as_text=True)
        self.assertNotIn("vide_", texte)
        self.assertIsNone(self.client.get("/api/analyse").get_json()["capteur2"])

    def test_deux_capteurs_sans_mesure_du_second(self):
        self.post({"capteurs": {"nombre": 2}}, auth("secret123"))
        self.assertEqual(self.client.get("/api").get_json()["capteur2"]["mesures"], [])
        c2 = self.client.get("/api/analyse").get_json()["capteur2"]
        self.assertIsNone(c2["stats"]["24h"])
        self.assertEqual(self.post({"capteurs": {"nombre": 3}}, auth("secret123")).status_code, 400)

    def test_second_capteur(self):
        self.ecrire_capteur2()
        data = self.client.get("/api").get_json()
        self.assertEqual(data["capteur2"]["mesures"][-1],
                         {"time": "2026-11-12 10:39:00", "temp": 15.0, "hum": 81.0})
        maintenant = datetime(2026, 11, 12, 10, 39, 30).timestamp()
        with mock.patch.object(dashboard.time, "time", return_value=maintenant):
            points = self.client.get("/api/courbe/24h").get_json()
        self.assertEqual([p["temp2"] for p in points], [None, None, 15.0, 15.0])
        texte = self.export(periode="dates", du="2026-11-12", au="2026-11-12",
                            precision="10min").get_data(as_text=True)
        donnees = [l for l in texte.splitlines() if not l.startswith("#")]
        self.assertEqual(donnees[0].split(",")[5], "vide_temperature_c")
        self.assertEqual(donnees[1].split(",")[5:], ["", "", "", "", "0"])
        self.assertEqual(donnees[3].split(",")[5:7], ["15.0", "81.0"])
        self.assertIn("Vide technique", texte)
        self.assertEqual(self.client.get("/api/config").get_json()["nom_capteur2"],
                         "Vide technique")
        with mock.patch.object(dashboard.time, "time", return_value=maintenant):
            c2 = self.client.get("/api/analyse").get_json()["capteur2"]
        self.assertEqual(c2["stats"]["24h"]["hum"]["moy"], 81.0)
        self.assertEqual(c2["risque"]["24h"]["hum_max"], 81.0)

    def test_seuil_vide_technique(self):
        r = self.post({"seuils": {"ecart_eau_max": 2}}, auth("secret123"))
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertEqual(config.charger()["seuils"]["ecart_eau_max"], 2.0)
        self.assertEqual(self.post({"seuils": {"ecart_eau_max": 50}},
                                   auth("secret123")).status_code, 400)

    def test_page_revérifiée_à_chaque_ouverture(self):
        # Après une mise à jour, une tablette ne doit pas garder l'ancien app.js en cache
        for chemin in ("/", "/static/js/app.js", "/static/css/style.css"):
            r = self.client.get(chemin)
            self.assertEqual(r.status_code, 200, chemin)
            self.assertEqual(r.headers["Cache-Control"], "no-cache", chemin)
            r.close()
        self.assertEqual(self.client.get("/api").headers["Cache-Control"], "no-store")

    def test_get_config_sans_secret(self):
        data = self.client.get("/api/config").get_json()
        texte = json.dumps(data)
        self.assertNotIn("topic-tres-secret", texte)
        self.assertNotIn("pbkdf2", texte)
        self.assertTrue(data["mot_de_passe_defini"])
        self.assertEqual(data["version"], dashboard.VERSION)

    def test_post_sans_mot_de_passe(self):
        r = self.post({"seuils": {"hum_max": 70}})
        self.assertEqual(r.status_code, 401)
        self.assertNotIn("WWW-Authenticate", r.headers)
        self.assertEqual(config.charger()["seuils"]["hum_max"], 80.0)

    def test_post_mauvais_mot_de_passe(self):
        r = self.post({"seuils": {"hum_max": 70}}, auth("faux"))
        self.assertEqual(r.status_code, 401)

    def test_post_valide(self):
        r = self.post({"seuils": {"hum_max": 70}, "ntfy_url": "http://pirate/x"},
                      auth("secret123"))
        self.assertEqual(r.status_code, 200, r.get_json())
        cfg = config.charger()
        self.assertEqual(cfg["seuils"]["hum_max"], 70.0)
        self.assertEqual(cfg["ntfy_url"], "http://localhost:8080/topic-tres-secret")

    def test_post_n_ecrit_que_les_reglages(self):
        c_config, c_ntfy, _ = config.chemins()
        avant = [open(c).read() for c in (c_config, c_ntfy)]
        r = self.post({"seuils": {"temp_max": 28}}, auth("secret123"))
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertEqual([open(c).read() for c in (c_config, c_ntfy)], avant)
        self.assertEqual(config.charger()["seuils"]["temp_max"], 28.0)

    def test_config_illisible_page_refusee(self):
        # Impossible de savoir si la consultation est protégée : la page n'est pas servie
        with open(self.chemin_config, "w") as f:
            f.write("{abîmé")
        for chemin in ("/", "/api", "/static/js/app.js"):
            with self.subTest(chemin=chemin):
                self.assertEqual(self.client.get(chemin).status_code, 503)

    def test_post_valeur_invalide(self):
        r = self.post({"seuils": {"hum_max": 500}}, auth("secret123"))
        self.assertEqual(r.status_code, 400)
        self.assertIn("hum_max", r.get_json()["message"])

    def test_post_sans_mot_de_passe_defini(self):
        cfg = config.charger()
        cfg["mot_de_passe_hash"] = ""
        config.enregistrer(cfg)
        r = self.post({"seuils": {"hum_max": 70}}, auth("secret123"))
        self.assertEqual(r.status_code, 403)
        self.assertIn("--mot-de-passe", r.get_json()["message"])

    def test_api_systeme(self):
        self.assertEqual(self.client.get("/api/systeme").get_json(), {"disponible": False})
        dashboard.systeme.ecrire({"horodatage": dashboard.time.time() - 120,
                                  "cpu": {"temp": 41.0}, "disques": []},
                                 os.path.join(self.dossier.name, "systeme.json"))
        data = self.client.get("/api/systeme").get_json()
        self.assertTrue(data["disponible"])
        self.assertEqual(data["cpu"]["temp"], 41.0)
        self.assertGreaterEqual(data["age"], 120)

    def modifier_config(self, **dashboard_):
        cfg = config.charger()
        cfg["dashboard"].update(dashboard_)
        config.enregistrer(cfg)

    def test_blocage_apres_plusieurs_echecs(self):
        for _ in range(dashboard.ESSAIS_MAX):
            self.assertEqual(self.post({"seuils": {"hum_max": 70}}, auth("faux")).status_code, 401)
        r = self.post({"seuils": {"hum_max": 70}}, auth("secret123"))   # même le bon est refusé
        self.assertEqual(r.status_code, 429)
        self.assertIn("Réessayez dans", r.get_json()["message"])

    def test_succes_remet_le_compteur_a_zero(self):
        for _ in range(dashboard.ESSAIS_MAX - 1):
            self.post({"seuils": {"hum_max": 70}}, auth("faux"))
        self.assertEqual(self.post({"seuils": {"hum_max": 70}}, auth("secret123")).status_code, 200)
        self.assertEqual(self.post({"seuils": {"hum_max": 70}}, auth("faux")).status_code, 401)

    def test_blocage_leve_apres_la_fenetre(self):
        horloge = [1000.0]
        l = dashboard.Limiteur(essais_max=2, fenetre=60, horloge=lambda: horloge[0])
        l.echec("1.2.3.4")
        l.echec("1.2.3.4")
        self.assertGreater(l.attente("1.2.3.4"), 0)
        self.assertEqual(l.attente("5.6.7.8"), 0)       # les autres adresses ne sont pas bloquées
        horloge[0] += 61
        self.assertEqual(l.attente("1.2.3.4"), 0)

    def test_requete_d_un_autre_site_refusee(self):
        r = self.post({"seuils": {"hum_max": 70}},
                      dict(auth("secret123"), **{"Sec-Fetch-Site": "cross-site"}))
        self.assertEqual(r.status_code, 403)

    def test_post_non_json_refuse(self):
        r = self.client.post("/api/config", data="seuils=1", content_type="text/plain",
                             headers=auth("secret123"))
        self.assertEqual(r.status_code, 400)

    def test_en_tetes_de_securite(self):
        r = self.client.get("/")
        self.assertIn("script-src 'self'", r.headers["Content-Security-Policy"])
        self.assertEqual(r.headers["X-Frame-Options"], "DENY")
        self.assertEqual(r.headers["X-Content-Type-Options"], "nosniff")
        r.close()
        self.assertEqual(self.client.get("/api").headers["Cache-Control"], "no-store")

    def test_page_sans_code_en_ligne(self):
        r = self.client.get("/")
        page = r.get_data(as_text=True)
        r.close()
        self.assertNotRegex(page, r"\son[a-z]+=")       # onclick, onerror…
        self.assertNotIn("<script>", page)
        self.assertNotIn("style=", page)

    def test_consultation_libre_par_defaut(self):
        r = self.client.get("/")
        self.assertEqual(r.status_code, 200)
        r.close()

    def test_consultation_protegee(self):
        self.modifier_config(consultation_protegee=True)
        r = self.client.get("/api")
        self.assertEqual(r.status_code, 401)
        self.assertIn("Basic", r.headers["WWW-Authenticate"])   # fenêtre du navigateur
        self.assertEqual(self.client.get("/api", headers=auth("secret123")).status_code, 200)
        r = self.client.get("/static/js/app.js", headers=auth("faux"))
        self.assertEqual(r.status_code, 401)
        r.close()

    def test_consultation_protegee_post_sans_fenetre_navigateur(self):
        self.modifier_config(consultation_protegee=True)
        r = self.post({"seuils": {"hum_max": 70}}, auth("faux"))
        self.assertEqual(r.status_code, 401)
        self.assertNotIn("WWW-Authenticate", r.headers)

    def test_consultation_protegee_sans_mot_de_passe(self):
        cfg = config.charger()
        cfg["mot_de_passe_hash"] = ""
        cfg["dashboard"]["consultation_protegee"] = True
        config.enregistrer(cfg)
        self.assertEqual(self.client.get("/").status_code, 503)    # fermé, pas ouvert

    def test_le_navigateur_ne_peut_pas_ouvrir_la_consultation(self):
        self.modifier_config(consultation_protegee=True)
        r = self.post({"dashboard": {"consultation_protegee": False}}, auth("secret123"))
        self.assertEqual(r.status_code, 200)
        self.assertTrue(config.charger()["dashboard"]["consultation_protegee"])

    def test_fichiers_statiques(self):
        for chemin in ("/", "/static/js/app.js", "/static/css/style.css",
                       "/static/vendor/chart.umd.min.js", "/static/img/NAS.png"):
            with self.subTest(chemin=chemin):
                r = self.client.get(chemin)
                self.assertEqual(r.status_code, 200)
                r.close()

    def test_pas_d_acces_hors_static(self):
        r = self.client.get("/static/../config.py")
        self.assertEqual(r.status_code, 404)


if __name__ == "__main__":
    unittest.main()
