"""Dashboard web de PloufNAS (Flask).

Lancement : python3 dashboard.py   →   http://IP-DU-NAS:5000

Utilise le serveur de production waitress s'il est installé (paquet python3-waitress),
sinon le serveur intégré de Flask. Adresse, port, protection de la consultation et
reverse proxy se règlent dans la section « dashboard » de config.json.
Prévu pour tourner sans les droits root (compte « ploufnas », voir dashboard-climat.service).
"""
import base64
import csv
import io
import logging
import os
import threading
import time
from datetime import datetime, timedelta

from flask import Flask, Response, jsonify, request, send_from_directory

import analyse
import config
import systeme

VERSION = "1.5.0"
NB_POINTS = 30          # nombre de mesures renvoyées par /api (30 min à 1 mesure/min)
# Au-delà, la page signale que les mesures ne sont plus à jour (1 ligne par minute dans le CSV)
DELAI_MESURES_A_JOUR = 5 * 60   # secondes

# Export CSV : périodes proposées (None : dates choisies ou tout l'historique)
EXPORT_PERIODES = {"24h": analyse.JOUR, "7j": 7 * analyse.JOUR, "30j": 30 * analyse.JOUR,
                   "tout": None, "dates": None}

# Limitation des mots de passe faux, par adresse IP
ESSAIS_MAX = 5          # échecs autorisés…
FENETRE_ESSAIS = 15 * 60   # …sur cette durée (s), puis blocage jusqu'à la fin de la fenêtre

# Politique de sécurité : la page ne charge que ses propres fichiers (aucun script en ligne)
EN_TETES_SECURITE = {
    "Content-Security-Policy": ("default-src 'self'; script-src 'self'; style-src 'self'; "
                                "img-src 'self' data:; connect-src 'self'; base-uri 'none'; "
                                "form-action 'self'; frame-ancestors 'none'"),
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}

DOSSIER = os.path.dirname(os.path.abspath(__file__))
DOSSIER_STATIC = os.path.join(DOSSIER, "static")

app = Flask(__name__, static_folder=DOSSIER_STATIC, static_url_path="/static")
log = logging.getLogger("dashboard")
_verrou_config = threading.Lock()


# ============================================================
# LECTURE DU CSV
# ============================================================
def lire_dernieres_lignes(chemin, n, taille_bloc=4096):
    """Retourne les n dernières lignes d'un fichier texte, sans le lire en entier."""
    with open(chemin, "rb") as f:
        f.seek(0, os.SEEK_END)
        position = f.tell()
        morceaux = []
        nb_sauts = 0
        while position > 0 and nb_sauts <= n:
            lecture = min(taille_bloc, position)
            position -= lecture
            f.seek(position)
            bloc = f.read(lecture)
            morceaux.append(bloc)
            nb_sauts += bloc.count(b"\n")
    texte = b"".join(reversed(morceaux)).decode("utf-8", errors="replace")
    return texte.splitlines()[-n:]


def dernieres_mesures(chemin, n=NB_POINTS):
    try:
        lignes = lire_dernieres_lignes(chemin, n + 1)   # +1 : l'en-tête si le fichier est court
    except FileNotFoundError:
        return []
    mesures = []
    for ligne in csv.reader(io.StringIO("\n".join(lignes))):
        if len(ligne) != 3:
            continue
        horodatage, temp, hum = ligne
        try:
            mesures.append({"time": horodatage, "temp": float(temp), "hum": float(hum)})
        except ValueError:
            continue    # en-tête ou ligne abîmée
    return mesures[-n:]


def etat_mesures(mesures, maintenant=None):
    """Ajoute aux mesures l'âge de la dernière, calculé avec l'horloge du NAS.

    Le CSV est horodaté à l'heure locale du NAS, sans fuseau : le comparer à l'horloge
    du navigateur (téléphone mal réglé, accès depuis l'étranger) fausserait le résultat.
    """
    etat = {"mesures": mesures, "age": None, "a_jour": False, "meme_jour": False}
    if not mesures:
        return etat
    try:
        derniere = datetime.strptime(mesures[-1]["time"], "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return etat
    maintenant = maintenant or datetime.now()
    age = max(0, int((maintenant - derniere).total_seconds()))   # horloge recalée : 0
    etat.update(age=age, a_jour=age <= DELAI_MESURES_A_JOUR,
                meme_jour=derniere.date() == maintenant.date())
    return etat


class Historique:
    """Mesures des derniers jours, relues seulement quand le CSV a changé."""

    def __init__(self):
        self.signature = None
        self.mesures = []
        self.verrou = threading.Lock()

    def lire(self, chemin):
        with self.verrou:
            try:
                infos = os.stat(chemin)
                signature = (chemin, infos.st_mtime_ns, infos.st_size)
                if signature != self.signature:
                    self.mesures = analyse.lire_mesures(
                        lire_dernieres_lignes(chemin, analyse.NB_LIGNES, taille_bloc=65536))
                    self.signature = signature
            except FileNotFoundError:
                return []
            return self.mesures


historique = Historique()
historique2 = Historique()      # second capteur (vide.csv)


def deux_capteurs(cfg):
    return cfg["capteurs"]["nombre"] == 2


def mesures_analysees(cfg, maintenant, capteur2=False):
    """Historique à partir de la date de début réglée dans les paramètres.

    capteur2 : celui du second capteur, ou None si le nombre de capteurs réglé est 1.
    """
    debut = cfg["analyse"]["debut"]
    debut = datetime.fromisoformat(debut).timestamp() if debut else 0
    if capteur2:
        if not deux_capteurs(cfg):
            return None
        chemin = config.chemin_csv2(cfg)
        if not os.path.exists(chemin):
            return []           # réglé à 2 mais rien d'enregistré : signalé comme absent
        return analyse.depuis(historique2.lire(chemin), debut, maintenant)
    return analyse.depuis(historique.lire(config.chemin_csv(cfg)), debut, maintenant)


def lire_csv_complet(chemin):
    """Tout l'historique (export au-delà des jours gardés par Historique)."""
    try:
        with open(chemin, encoding="utf-8", errors="replace") as f:
            return analyse.lire_mesures(f)
    except FileNotFoundError:
        return []


def fenetre_export(args, maintenant):
    """(début, fin) en secondes depuis l'époque ; lève ValueError avec un message lisible."""
    periode = args.get("periode", "")
    if periode not in EXPORT_PERIODES:
        raise ValueError("Période inconnue.")
    if periode != "dates":
        duree = EXPORT_PERIODES[periode]
        return (maintenant - duree if duree else 0), maintenant
    try:
        du = datetime.strptime(args.get("du", ""), "%Y-%m-%d")
        au = datetime.strptime(args.get("au", ""), "%Y-%m-%d")
    except ValueError:
        raise ValueError("Dates invalides : choisissez un jour de début et un jour de fin.")
    if du > au:
        raise ValueError("La date de début est postérieure à la date de fin.")
    return du.timestamp(), (au + timedelta(days=1)).timestamp() - 1


# ============================================================
# AUTHENTIFICATION
# ============================================================
def mot_de_passe_recu():
    """Mot de passe envoyé en HTTP Basic (le nom d'utilisateur est ignoré)."""
    entete = request.headers.get("Authorization", "")
    if not entete.startswith("Basic "):
        return None
    try:
        decode = base64.b64decode(entete[6:], validate=True).decode("utf-8")
    except (ValueError, UnicodeDecodeError):
        return None
    return decode.partition(":")[2]


def erreur(message, code):
    # Pas d'en-tête WWW-Authenticate : le dashboard affiche son propre champ
    # mot de passe, au lieu de la fenêtre de connexion du navigateur.
    return jsonify({"status": "error", "message": message}), code


class Limiteur:
    """Bloque une adresse IP après ESSAIS_MAX mots de passe faux en FENETRE_ESSAIS secondes."""

    def __init__(self, essais_max=ESSAIS_MAX, fenetre=FENETRE_ESSAIS, horloge=time.monotonic):
        self.essais_max = essais_max
        self.fenetre = fenetre
        self.horloge = horloge
        self.echecs = {}        # ip -> horodatages des échecs récents
        self.verrou = threading.Lock()

    def _recents(self, ip):
        limite = self.horloge() - self.fenetre
        recents = [t for t in self.echecs.get(ip, []) if t > limite]
        if recents:
            self.echecs[ip] = recents
        else:
            self.echecs.pop(ip, None)
        return recents

    def attente(self, ip):
        """Secondes restantes de blocage (0 si l'adresse peut essayer)."""
        with self.verrou:
            recents = self._recents(ip)
            if len(recents) < self.essais_max:
                return 0
            return max(1, round(recents[0] + self.fenetre - self.horloge()))

    def echec(self, ip):
        with self.verrou:
            self._recents(ip)
            self.echecs.setdefault(ip, []).append(self.horloge())

    def succes(self, ip):
        with self.verrou:
            self.echecs.pop(ip, None)


limiteur = Limiteur()


def message_blocage(secondes):
    minutes = max(1, round(secondes / 60))
    return f"Trop de mots de passe incorrects. Réessayez dans {minutes} min."


def verifier_acces(cfg):
    """Contrôle le mot de passe reçu. Retourne None si correct, sinon (message, code HTTP)."""
    ip = request.remote_addr or "?"
    attente = limiteur.attente(ip)
    if attente:
        return message_blocage(attente), 429
    mdp = mot_de_passe_recu()
    if mdp is None or not config.verifier_mot_de_passe(mdp, cfg["mot_de_passe_hash"]):
        limiteur.echec(ip)
        log.warning("Mot de passe incorrect depuis %s.", ip)
        return "Mot de passe incorrect.", 401
    limiteur.succes(ip)
    return None


# ============================================================
# CONTRÔLES COMMUNS À TOUTES LES REQUÊTES
# ============================================================
@app.before_request
def controle_consultation():
    """Option « consultation_protegee » : mot de passe exigé pour toute la page."""
    if request.method == "POST" and request.path == "/api/config":
        return None    # contrôle dédié (sans fenêtre de connexion du navigateur)
    try:
        cfg = config.charger()
    except config.ConfigInvalide as e:
        # Impossible de savoir si la consultation est protégée : on refuse plutôt qu'ouvrir
        log.error("Configuration invalide : %s", e)
        return Response("Configuration du NAS illisible ou invalide : consultez le journal "
                        "(journalctl -u dashboard-climat).\n", 503, mimetype="text/plain")
    if not cfg["dashboard"]["consultation_protegee"]:
        return None
    if not cfg["mot_de_passe_hash"]:
        # Protection demandée mais aucun mot de passe : on refuse plutôt qu'ouvrir
        return Response("Consultation protégée, mais aucun mot de passe n'est défini.\n"
                        "Sur le NAS : python3 config.py --mot-de-passe\n",
                        503, mimetype="text/plain")
    refus = verifier_acces(cfg)
    if refus is None:
        return None
    message, code = refus
    entetes = {"WWW-Authenticate": 'Basic realm="PloufNAS", charset="UTF-8"'} if code == 401 else {}
    return Response(message + "\n", code, headers=entetes, mimetype="text/plain")


@app.after_request
def en_tetes_securite(reponse):
    for nom, valeur in EN_TETES_SECURITE.items():
        reponse.headers.setdefault(nom, valeur)
    if request.path.startswith("/api"):
        reponse.headers["Cache-Control"] = "no-store"
    return reponse


# ============================================================
# ROUTES
# ============================================================
@app.route("/")
def index():
    return send_from_directory(DOSSIER_STATIC, "index.html")


@app.route("/api")
def api():
    try:
        cfg = config.charger()
    except config.ConfigInvalide as e:
        log.error("Configuration invalide : %s", e)
        return jsonify(etat_mesures([]))
    etat = etat_mesures(dernieres_mesures(config.chemin_csv(cfg)))
    # Second capteur : mêmes horodatages que le principal (écrits ensemble)
    etat["capteur2"] = (etat_mesures(dernieres_mesures(config.chemin_csv2(cfg)))
                        if deux_capteurs(cfg) else None)
    return jsonify(etat)


@app.route("/api/courbe/<periode>")
def api_courbe(periode):
    """Courbes sur 24 h ou 7 jours (points moyennés)."""
    if periode not in analyse.PERIODES:
        return erreur("Période inconnue.", 404)
    try:
        cfg = config.charger()
    except config.ConfigInvalide as e:
        return erreur(f"Configuration invalide sur le NAS : {e}", 500)
    maintenant = time.time()
    return jsonify(analyse.courbe(mesures_analysees(cfg, maintenant), maintenant, periode,
                                  mesures_analysees(cfg, maintenant, capteur2=True)))


@app.route("/api/analyse")
def api_analyse():
    """Statistiques, tendance et événements récents."""
    try:
        cfg = config.charger()
    except config.ConfigInvalide as e:
        return erreur(f"Configuration invalide sur le NAS : {e}", 500)
    maintenant = time.time()
    return jsonify(analyse.analyser(mesures_analysees(cfg, maintenant), maintenant, cfg["seuils"],
                                    mesures_analysees(cfg, maintenant, capteur2=True)))


@app.route("/api/export")
def api_export():
    """Fichier CSV : moyennes par période, valeurs calculées et légende en tête."""
    precision = request.args.get("precision", "")
    if precision not in analyse.PRECISIONS:
        return erreur("Précision inconnue.", 400)
    maintenant = time.time()
    try:
        debut, fin = fenetre_export(request.args, maintenant)
    except ValueError as e:
        return erreur(str(e), 400)
    try:
        cfg = config.charger()
    except config.ConfigInvalide as e:
        return erreur(f"Configuration invalide sur le NAS : {e}", 500)
    debut_analyse = cfg["analyse"]["debut"] if request.args.get("debut_analyse") == "1" else ""
    if debut_analyse:
        debut = max(debut, datetime.fromisoformat(debut_analyse).timestamp())

    recent = debut >= maintenant - analyse.JOURS_ANALYSES * analyse.JOUR
    try:
        mesures, mesures2 = (
            analyse.depuis(cache.lire(chemin) if recent else lire_csv_complet(chemin), debut, fin)
            for cache, chemin in ((historique, config.chemin_csv(cfg)),
                                  (historique2, config.chemin_csv2(cfg))))
    except OSError as e:
        log.error("Lecture de l'historique impossible : %s", e)
        return erreur("Impossible de lire l'historique sur le NAS.", 500)
    if not deux_capteurs(cfg):
        mesures2 = []
    if not mesures and not mesures2:
        return erreur("Aucune mesure sur cette période.", 404)

    # Colonnes du second capteur seulement s'il a mesuré pendant la période
    lignes = analyse.lignes_export(mesures, analyse.PRECISIONS[precision][0],
                                   mesures2 or None)
    nom2 = config.NOM_CAPTEUR2 if mesures2 else None
    sortie = io.StringIO()
    sortie.write("\n".join(analyse.legende_export(precision, mesures + mesures2, len(lignes),
                                                    debut_analyse, datetime.now(), nom2)) + "\n")
    ecrivain = csv.writer(sortie, lineterminator="\n")
    ecrivain.writerow(analyse.colonnes_export(bool(mesures2)))
    ecrivain.writerows(lignes)
    nom = f"ploufnas_climat_{lignes[0][0][:10]}_{lignes[-1][0][:10]}_{precision}.csv"
    return Response(sortie.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{nom}"'})


@app.route("/api/systeme")
def api_systeme():
    """Dernier relevé matériel écrit par monitor_climat.py (il ne relit pas les disques)."""
    chemin = os.path.join(os.path.dirname(os.path.abspath(config.CHEMIN_CONFIG)), "systeme.json")
    releve = systeme.lire(chemin)
    if releve is None:
        return jsonify({"disponible": False})
    age = max(0, round(time.time() - releve.get("horodatage", 0)))
    return jsonify(dict(releve, disponible=True, age=age))


@app.route("/api/config", methods=["GET"])
def lire_config():
    try:
        cfg = config.charger()
    except config.ConfigInvalide as e:
        return erreur(f"Configuration invalide sur le NAS : {e}", 500)
    return jsonify(dict(config.vue_publique(cfg), version=VERSION))


@app.route("/api/config", methods=["POST"])
def enregistrer_config():
    with _verrou_config:
        try:
            cfg = config.charger()
        except config.ConfigInvalide as e:
            return erreur(f"Configuration invalide sur le NAS : {e}", 500)

        if not cfg["mot_de_passe_hash"]:
            return erreur("Aucun mot de passe n'est défini. Sur le NAS, lancez : "
                          "sudo python3 config.py --mot-de-passe", 403)
        # Requête venue d'un autre site (le navigateur l'indique) : refusée
        if request.headers.get("Sec-Fetch-Site", "same-origin") not in ("same-origin", "none"):
            return erreur("Requête refusée (origine extérieure).", 403)
        if not request.is_json:
            return erreur("Format de réglages invalide.", 400)
        refus = verifier_acces(cfg)
        if refus is not None:
            return erreur(*refus)

        try:
            nouvelle = config.valider_reglages_dashboard(request.get_json(silent=True), cfg)
        except config.ConfigInvalide as e:
            return erreur(str(e), 400)
        try:
            config.enregistrer_reglages(nouvelle)   # jamais config.json ni ntfy.json
        except OSError as e:
            log.error("Écriture des réglages impossible : %s", e)
            return erreur("Impossible d'enregistrer la configuration sur le NAS.", 500)

    log.info("Réglages enregistrés depuis %s.", request.remote_addr)
    return jsonify(dict(config.vue_publique(nouvelle), status="ok"))


def demarrer():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        cfg = config.charger()  # crée config.json au premier lancement
    except config.ConfigInvalide as e:
        log.error("Configuration invalide, valeurs par défaut utilisées : %s", e)
        cfg = config.valider_config({})
    reglages = cfg["dashboard"]

    application = app
    if reglages["derriere_proxy"]:
        from werkzeug.middleware.proxy_fix import ProxyFix
        # Un seul proxy de confiance : adresse réelle du visiteur et HTTPS d'origine
        application.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
        log.info("Mode reverse proxy : en-têtes X-Forwarded-* pris en compte.")
    if reglages["consultation_protegee"]:
        log.info("Consultation protégée par mot de passe.")

    adresse, port = reglages["adresse"], reglages["port"]
    try:
        from waitress import serve
    except ImportError:
        log.info("waitress absent : serveur intégré de Flask (apt install python3-waitress "
                 "pour un serveur de production).")
        application.run(host=adresse, port=port)
    else:
        log.info("Serveur waitress sur %s:%s.", adresse, port)
        serve(application, host=adresse, port=port, threads=8, ident="PloufNAS")


if __name__ == "__main__":
    demarrer()
