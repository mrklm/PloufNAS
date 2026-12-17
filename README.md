# <img src="assets/ploufnas.png" alt="" height="40"> PloufNAS

> [!NOTE]
> ✅ **Version 1.6.0 — stable.** Validée en conditions réelles sur OpenMediaVault 8 (Debian 13) : capteur SHT31 sur Arduino, second SHT31 facultatif (vide technique), processeur Intel Core i3, RAID de 5 disques WD Red et SSD système. Alertes climat, matériel (CPU, disques, SMART, alerte si un disque n'est plus détecté), redémarrage du NAS et mise à jour depuis les versions précédentes testés. Dashboard testé sur ordinateur, téléphone et tablette (glissement entre les fenêtres).
>
> PloufNAS surveille votre NAS ; il ne remplace pas une **sauvegarde** de vos données. La détection du GPU n’est pas encore disponible.

Un NAS, comme tout ordinateur, possède des capteurs de température mais pas de capteur d'humidité !

C'est pourquoi je vous propose un système complet et robuste de surveillance de la température et de l'humidité, connecté à un NAS OpenMediaVault (OMV). Ce projet combine un capteur SHT31 (et un second en option, pour un autre endroit) branché sur une carte Arduino, un stockage sécurisé sur RAID et un tableau de bord web personnalisé avec thèmes dynamiques et alertes push via serveur de notification ntfy (ici déployé avec Docker).

![License](https://img.shields.io/badge/License-GPLv3-blue)

## Sommaire

1. [Aperçu](#-aperçu-du-projet) · [Fonctionnalités](#-fonctionnalités) · [Comment ça marche](#-comment-ça-marche)
2. [Matériel et câblage](#-matériel-et-câblage)
3. [Installation](#-installation) — pas à pas, de l'Arduino aux services systemd
4. [Utilisation](#-utilisation) — le dashboard et les notifications
5. [Mettre à jour PloufNAS](#-mettre-à-jour-ploufnas)
6. [Configuration](#-configuration) — seuils, alertes, options, réglages avancés
7. [Sécurité](#-sécurité) — dashboard sans root, jeton ntfy, accès depuis l'extérieur
8. [Dépannage](#-dépannage)
9. [Fonctionnement détaillé](#-fonctionnement-détaillé) · [Développement](#-développement) · [Licence](#-licence)

---

## 📸 Aperçu du projet

<table>
  <tr>
    <td align="center"><img src="assets/1.jpeg" alt="SHT31" width="300"/><br><i>Capteur SHT31</i></td>
    <td align="center"><img src="assets/2.jpg" alt="NAS" width="300"/><br><i>NAS</i></td>
    <td align="center"><img src="assets/3.jpg" alt="Prototype" width="300"/><br><i>Prototype</i></td>
  </tr>
  <tr>
    <td align="center" colspan="1"><img src="assets/4.png" alt="Interface Basique" width="300"/><br><i>Interface Web Basique</i></td>
    <td align="center" colspan="2"><img src="assets/5.png" alt="Interface Avancée" width="600"/><br><i>Interface Web Avancée</i></td>
  </tr>
</table>

---

## ✨ Fonctionnalités

**Mesures**
- **Acquisition fiable** : lecture du capteur SHT31 (température + humidité) via Arduino.
- **Second capteur (optionnel)** : un autre SHT31 sur les mêmes fils, pour surveiller un second endroit (par exemple un vide technique derrière une isolation).
- **Stockage robuste** : enregistrement continu des données dans un fichier CSV sur le volume de stockage.
- **Surveillance matérielle** : température et charge du CPU, température et état SMART de chaque disque. Les disques en veille ne sont jamais réveillés.

**Alertes**
- **Alertes push** : notifications en temps réel via **ntfy** (auto-hébergé) si les seuils de température ou d'humidité sont dépassés, ou si le CPU ou un disque pose problème.
- **Alerte "pas de données"** : notification si aucune donnée n'est reçue depuis plus de 15 minutes (capteur débranché, service planté…).

**Dashboard**
- **Dashboard Web** : interface légère en Flask + Chart.js (servie en local, fonctionne sans Internet), accessible sur tout le réseau local.
- **Analyse des mesures** : courbes sur 30 min, 24 h ou 7 jours, minimum / moyenne / maximum, comparaison avec la veille et derniers événements (seuils dépassés, ouvertures de porte, coupures de mesures).
- **Ouvertures de porte détectées** : une chute brusque de température est signalée comme ouverture probable, grisée sur le graphique et exclue des statistiques.
- **Export CSV** : mesures téléchargeables depuis les paramètres (période et précision au choix), avec l'humidité absolue et le point de rosée calculés, et une légende en tête du fichier.
- **Réglages depuis le navigateur** : seuils d'alerte modifiables dans le dashboard (protégés par mot de passe), appliqués sans redémarrage.
- **Mesures périmées signalées** : au bout de 5 minutes sans nouvelle mesure, le dashboard grise les valeurs et les courbes, entoure le bloc d'un liseré rouge et indique depuis quand aucune mesure n'est arrivée.
- **Thèmes personnalisés** : 16 thèmes intégrés (Sombres, Clairs, et "Pouêt-Pouêt") ; le dernier choisi est conservé, ou tiré au hasard à chaque chargement (option).

**Fiabilité**
- **Relance automatique de l'Arduino** : un Arduino qui ne répond plus est redémarré à distance par le NAS, et le croquis débloque lui-même le bus I2C (capteur et LCD) : plus besoin de débrancher la carte après un redémarrage du NAS.
- **Démarrage automatique** : gestion via `systemd` pour une exécution en arrière-plan au démarrage du NAS.

---

## 🧭 Comment ça marche

```
SHT31 (+ SHT31 n°2) + LCD ──I2C── Arduino ──USB── NAS
                                     ├─ monitor_climat.py (root)   lit le port série, écrit climat.csv
                                     │                              (et vide.csv), systeme.json (CPU, disques),
                                     │                              envoie les alertes à ntfy
                                     ├─ ntfy (Docker)              relaie les alertes vers le téléphone
                                     └─ dashboard.py (ploufnas)    affiche climat.csv et systeme.json
                                                                    dans le navigateur
```

- L'Arduino envoie une ligne `DATA,<temp>,<hum>` toutes les 2 secondes (et `S2,<temp>,<hum>` pour le second capteur) ; le collecteur `monitor_climat.py` en écrit une par minute dans le CSV.
- Le dashboard ne parle jamais au matériel : il lit seulement les fichiers écrits par le collecteur.
- Tous les fichiers sont dans un dossier partagé `monitoring`, sur le volume de stockage du NAS.

---

## 🧰 Matériel et câblage

- 1x Arduino (Uno, Nano ou compatible)
- 1x Capteur de température et d'humidité **SHT31** (interface I2C)
- 1x Second capteur SHT31 (**optionnel**, voir [Second capteur](#second-capteur-optionnel)) : un autre endroit à surveiller, par exemple derrière une isolation
- 1x Écran LCD I2C 16x2 (**optionnel** : affiche la température et l'humidité sur place, une ligne par capteur s'il y en a deux, pratique quand on est à côté du NAS)
- 1x Câble USB **de données** (Attention : beaucoup de câbles USB ne font que la charge !)
- 1x NAS sous OpenMediaVault (OMV) avec un dossier partagé configuré

### Avec un Arduino Uno

![Câblage sur Arduino Uno R3 : capteur SHT31 et écran LCD I2C](assets/cablage.svg)

Sur l'Uno R3, les broches **SDA** et **SCL** (à côté d'AREF) sont reliées à **A4** et **A5** : le capteur et l'écran ont donc chacun leurs broches, sans fil à dédoubler.

> 💡 **Fils en Y sur A4 et A5** : c'est équivalent, ce sont les mêmes signaux. Un montage déjà fait ainsi n'a pas à être modifié, et c'est la solution si votre carte n'a pas les broches SDA et SCL.

### Avec un Arduino Nano

![Brochage de l'Arduino Nano : broches utilisées par PloufNAS](assets/brochage-nano.svg)

Le Nano n'a qu'une broche A4 et une broche A5 : les fils SDA du capteur et de l'écran vont tous les deux sur A4, et leurs fils SCL sur A5 (plaque d'essai, ou fils dédoublés).

### Correspondance des broches

| Composant | Broche | Arduino Uno R3 | Arduino Nano |
| :--- | :--- | :--- | :--- |
| **SHT31** | VIN | 3.3V | 3V3 |
| | GND | GND | GND |
| | SCL (marquée `SCL/T` sur la carte) | A5 | A5 |
| | SDA (marquée `SAA/RH` sur la carte) | A4 | A4 |
| **LCD I2C** (optionnel) | GND | GND | GND |
| | VCC | 5V | 5V |
| | SDA | SDA (ou A4) | A4 |
| | SCL | SCL (ou A5) | A5 |

- Fiez-vous aux **inscriptions de vos cartes** plutôt qu'à la position des broches : leur ordre peut changer d'un fabricant à l'autre, surtout sur le module I2C de l'écran.
- Les broches AD et AL du SHT31 restent non connectées : le capteur garde son adresse I2C par défaut, `0x44`.
- **Sans écran**, ne branchez que le SHT31 : le croquis reste le même, il n'y a rien à modifier.
- L'écran est attendu à l'adresse `0x3F`. S'il reste vide (certains modules sont en `0x27`), changez l'adresse dans `LiquidCrystal_I2C lcd(0x3F, 16, 2);` en haut du croquis.
### Second capteur (optionnel)

Un second SHT31 se branche **sur les mêmes fils** que le premier (bus I2C partagé), à une condition : il doit avoir une autre adresse. Reliez sa broche **AD à son propre VIN** (3,3 V, jamais 5 V) : il passe en `0x45`, le premier reste en `0x44`.

![Câblage sur Arduino Uno R3 : deux capteurs SHT31 et écran LCD I2C](assets/cablage-deux-capteurs.svg)

Sur le schéma, les points marquent les jonctions : chaque fil du second capteur rejoint celui du premier (3.3V, GND, SCL, SDA). En pratique, la jonction se fait où c'est le plus commode : sur les broches de l'Arduino, sur le premier capteur ou dans un domino.

| Composant | Broche | Arduino Uno R3 | Arduino Nano |
| :--- | :--- | :--- | :--- |
| **SHT31 n°2** | VIN | 3.3V (avec le premier capteur) | 3V3 |
| | GND | GND | GND |
| | SCL (`SCL/T`) | SCL ou A5 | A5 |
| | SDA (`SAA/RH`) | SDA ou A4 | A4 |
| | **AD** | **VIN de ce capteur** | **VIN de ce capteur** |

- **Activer** : **⚙️ Paramètres → Capteurs et alertes → Nombre de capteurs : 2** (mot de passe), ou `capteurs.nombre` dans `reglages/reglages.json`. PloufNAS ne devine pas ce qui est branché : c'est ce réglage qui décide de l'affichage et des alertes. Une installation qui avait déjà un `vide.csv` avant ce réglage passe automatiquement à 2.
- **Câble** : jusqu'à 3 m environ (le bus tourne à 50 kHz). Utilisez des paires torsadées, par exemple un câble Ethernet : SCL avec GND sur une paire, SDA avec VIN sur une autre.
- **Nom** : il s'appelle « Vide technique » dans PloufNAS, et le premier « Niche » (`NOM_CAPTEUR2` et `NOM_CAPTEUR1` dans `config.py`).
- **Écran** : tant que le second capteur n'a jamais répondu, l'affichage reste celui d'origine (`T:` / `H:`). Dès qu'il répond, une ligne par capteur : `N 18.3C  62.1%` puis `V 12.2C  81.0%`.
- **Mesures** : enregistrées dans `vide.csv`, au même format et à côté de `climat.csv` (toujours, même réglé à 1 capteur : rien n'est perdu si vous repassez à 2). Avec 2 capteurs, elles s'affichent dans le dashboard (valeurs encadrées en pointillés, courbes en pointillés) et s'ajoutent à l'export CSV.
- **Alertes** (avec 2 capteurs) : **arrivée d'eau probable**, quand l'air du vide technique contient plus d'eau que celui de la niche (humidité absolue) de plus de `seuils.ecart_eau_max` (1,5 g/m³ par défaut) pendant 2 heures d'affilée : fuite ou infiltration. Et plus aucune mesure de ce capteur depuis 15 minutes, y compris s'il n'a jamais répondu.
- **Pourquoi pas un seuil d'humidité ?** Le vide technique est plus froid que la niche, donc son humidité relative est naturellement haute (78 à 85 % mesurés en décembre, pour 12 °C) sans qu'il y ait de problème. Mais la quantité d'eau dans l'air est la même que dans la niche (écart observé : −0,7 à +0,3 g/m³) : les deux respirent le même air. Un écart durable signale donc une source d'eau propre au vide technique. Durée et marge de retour (0,3 g/m³) : `DUREE_ECART_EAU` et `HYSTERESIS_ECART_EAU` en haut de `analyse.py`.
- **Retirer le second capteur** : repassez à 1 capteur. Il disparaît du dashboard, de l'export et des alertes ; `vide.csv` reste sur le NAS.
- **Sans second capteur** (1 capteur, réglage par défaut), rien ne change : le croquis le cherche toutes les 30 secondes sans gêner le premier.

- **Tester le câblage** : le croquis `arduino/test_i2c/test_i2c.ino` liste les composants présents sur le bus I2C et lit les capteurs en `0x44` et `0x45` toutes les 2 secondes, en comptant les erreurs (moniteur série à 9600 bauds). C'est un croquis de test : PloufNAS ne reçoit aucune mesure tant qu'il est en place, retéléversez ensuite `sht31_nas_monitor.ino`.

---

## 💻 Installation

Comptez une heure environ. L'étape 1 se fait sur votre ordinateur, toutes les autres **en SSH sur le NAS**. Testez chaque étape avant de passer à la suivante.

### 1. Arduino

Sur votre ordinateur, avec l'IDE Arduino :

1. Installez les bibliothèques suivantes via le gestionnaire de bibliothèques :
   - `LiquidCrystal I2C` (par Frank de Brabander)
   - `SHT31` (par Rob Tillaart)
2. Téléversez le code situé dans `arduino/sht31_nas_monitor/sht31_nas_monitor.ino` (cœur **Arduino AVR Boards 1.8.3** ou plus récent, à vérifier dans le gestionnaire de cartes).
3. Ouvrez le moniteur série à **9600 bauds** pour vérifier que les données `DATA,Temp,Hum` s'affichent.

Branchez ensuite l'Arduino sur un port USB du NAS (n'importe lequel).

### 2. Dossier partagé et dépôt

1. Dans l'interface OMV, créez un dossier partagé nommé `monitoring` sur votre volume de stockage principal.
2. En SSH sur le NAS, trouvez l'UUID de ce volume :

   ```bash
   lsblk -f
   ```

   Repérez la ligne correspondant à votre disque/RAID, et copiez la valeur dans la colonne `UUID`. Placez-la dans deux variables : les commandes suivantes les utilisent pour éviter les erreurs de copie.

   ```bash
   UUID=collez-ici-votre-uuid
   MON=/srv/dev-disk-by-uuid-$UUID/monitoring
   ls -d "${MON:?}"   # doit afficher le dossier, sinon l'UUID est faux
   ```

   > 💡 Les variables sont perdues si vous fermez la session SSH : redéfinissez-les avant de reprendre.

3. Récupérez PloufNAS dans votre dossier personnel :

   ```bash
   sudo apt update && sudo apt install -y git
   git clone https://github.com/mrklm/PloufNAS.git ~/PloufNAS
   ```

### 3. Dépendances

```bash
sudo apt install -y python3 python3-serial python3-flask python3-requests python3-waitress smartmontools curl
```

> 💡 N'utilisez pas `sudo pip3 install` : depuis OMV 7 (Debian 12), pip refuse d'installer des paquets dans le Python système (erreur `externally-managed-environment`). Les paquets `python3-*` de Debian font la même chose proprement et sont mis à jour avec le système.

> 💡 Les services utilisent `/usr/bin/python3` (Python système, pas de venv). La surveillance tourne en `root`, car elle lit le port série et l'état SMART des disques. Le dashboard, seul service accessible par le réseau, tourne sous un compte dédié sans droits (étape 8).

### 4. Port série fixe (règle udev)

Pour que l'Arduino soit toujours joignable à la même adresse (`/dev/arduino_nas`), même si son nom (`/dev/ttyUSB0`…) change au redémarrage :

```bash
sudo cp ~/PloufNAS/nas/99-arduino-nas.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules
sudo udevadm trigger
ls -l /dev/arduino_nas
```

→ La dernière commande doit afficher un lien vers `ttyUSB0` (ou `ttyACM0`).

> 💡 Si le lien n'apparaît pas, débranchez/rebranchez l'Arduino et relancez `sudo udevadm trigger`.

> ⚠️ Les règles CH340 et FTDI reconnaissent n'importe quel appareil équipé de ces puces (un onduleur USB, par exemple). Si un autre appareil USB-série est branché sur le NAS, restreignez la règle au numéro de série de votre carte : la marche à suivre est décrite en tête du fichier `nas/99-arduino-nas.rules`.

### 5. ntfy (alertes push)

Le projet utilise **ntfy** pour l'envoi des notifications. Nous allons l'auto-héberger sur le NAS via Docker.

**5.1 — Docker sur OMV.** Dans l'interface web OMV :

1. **Système → omv-extras** : cochez le dépôt **Docker repo**, enregistrez.
2. **Système → Plugins** : installez `openmediavault-compose`.
3. **Services → Compose → Paramètres** :
   - **Compose Files** : sélectionnez un dossier partagé (ex. `docker-compose`)
   - **Data** : sélectionnez un dossier partagé (ex. `docker-data`)
   - **Docker storage** : sélectionnez un dossier partagé (ex. `docker`)
   - Enregistrez et appliquez.

> 💡 Il faut **trois dossiers partagés distincts** pour que le plugin Compose fonctionne correctement.

**5.2 — Conteneur ntfy.** Allez dans **Services → Compose → Fichiers → Ajouter** :

- **Nom** : `ntfy`
- **Contenu** :

```yaml
services:
  ntfy:
    image: binwiederhier/ntfy
    container_name: ntfy
    command: serve
    environment:
      - TZ=Europe/Paris
    volumes:
      - CHANGE_TO_COMPOSE_DATA_PATH/ntfy/cache:/var/cache/ntfy
      - CHANGE_TO_COMPOSE_DATA_PATH/ntfy/config:/etc/ntfy
    ports:
      - "8080:80"
    restart: unless-stopped
```

Enregistrez, puis allez dans **Services → Compose → Services** et démarrez `ntfy`.

**5.3 — Téléphone.**

1. Installez l'application **ntfy** :
   - [Android (Play Store)](https://play.google.com/store/apps/details?id=io.heckel.ntfy)
   - [Android (F-Droid)](https://f-droid.org/packages/io.heckel.ntfy/)
   - [iOS (App Store)](https://apps.apple.com/app/ntfy/id1625396347)
2. Dans l'app, ajoutez un serveur personnalisé : `http://IP-DU-NAS:8080`
3. Abonnez-vous à un topic, par exemple `mon-nas-climat-alerte`.

> ⚠️ **IMPORTANT — Choisissez votre propre topic !**
>
> Le topic ntfy fait office de **mot de passe** : quiconque connaît son nom peut lire et écrire dedans (si vous n'activez pas l'authentification).
>
> Utilisez un nom **long, unique et difficile à deviner**, par exemple :
> ```bash
> echo "mon-nas-climat-$(openssl rand -hex 6)"
> # → ex: mon-nas-climat-a7f3k9x2m4p8
> ```
>
> Ne réutilisez **jamais** un nom de topic trouvé dans un tuto ou un exemple public.
>
> Pour aller plus loin (serveur ntfy accessible depuis Internet), protégez ntfy par un **jeton** : voir [Protéger ntfy par un jeton](#protéger-ntfy-par-un-jeton-facultatif).

**5.4 — Test de la chaîne.** Depuis le NAS :

```bash
curl -d "Test alerte climat" http://localhost:8080/VOTRE-TOPIC
```

→ La notification doit apparaître sur le téléphone en quelques secondes.

### 6. Scripts et configuration

**Copiez les scripts et l'interface web** dans le dossier `monitoring` :

```bash
# Scripts + dossier static/ (page web, styles, icônes, Chart.js)
sudo cp -r ~/PloufNAS/nas/*.py ~/PloufNAS/nas/static "${MON:?}/"

# Vérifier
ls -la "${MON:?}" "${MON:?}/static"
```

**Créez la configuration.** Les réglages sont répartis en trois fichiers, pour que le dashboard n'ait accès qu'au strict nécessaire (voir [Dashboard sans root](#dashboard-sans-root)) :

| Fichier | Contenu | Accès du dashboard |
|---|---|---|
| `config.json` | port série, fichier CSV, empreinte du mot de passe, section `dashboard` | lecture |
| `ntfy.json` | adresse ntfy (avec votre topic) et jeton | aucun |
| `reglages/reglages.json` | seuils, alertes, couleurs, début de l'analyse et nombre de capteurs | lecture et écriture |

Les chemins sont relatifs au dossier `monitoring` : vous n'avez pas à y recopier l'UUID.

```bash
cd "${MON:?}"
sudo python3 config.py --init         # crée les trois fichiers avec les valeurs par défaut
sudo nano ntfy.json                   # remplacez VOTRE-TOPIC dans "ntfy_url"
sudo python3 config.py --mot-de-passe # mot de passe pour enregistrer les réglages depuis le dashboard
sudo python3 config.py --verifier     # contrôle la configuration et l'affiche
```

Contenu de `ntfy.json` :

```json
{
    "ntfy_url": "http://localhost:8080/VOTRE-TOPIC",
    "ntfy_jeton": ""
}
```

> 🔒 Le mot de passe lui-même n'est jamais enregistré, seulement son empreinte. Les trois fichiers sont exclus du dépôt Git.

### 7. Test manuel

**Testez toujours à la main avant d'activer les services** — sinon vous déboguez à l'aveugle.

```bash
cd "${MON:?}"

# Terminal 1 : collecteur (lecture série → CSV + alertes ntfy)
sudo python3 monitor_climat.py

# Terminal 2 : dashboard Flask
sudo python3 dashboard.py
```

→ Vous devez recevoir une notification `[OK] Monitoring climatique demarre` sur le téléphone.
→ Puis depuis un navigateur du réseau : `http://IP-DU-NAS:5000`

Si tout fonctionne, arrêtez les deux scripts (Ctrl+C) et passez à l'étape 8. Sinon, inspectez les erreurs affichées.

### 8. Droits et services systemd

**8.1 — Compte du dashboard et droits des fichiers :**

```bash
# OMV : un dossier partagé reçoit des ACL qui le rendent modifiable par les utilisateurs
# du NAS (le « + » dans ls -l). Ils pourraient alors modifier les scripts exécutés en root.
# Sauvegarde des ACL, puis seul root peut écrire (la lecture reste possible pour tous).
sudo sh -c 'getfacl -R -p "$0" > /root/monitoring-acl.sauvegarde' "${MON:?}"
sudo setfacl -R -b "${MON:?}"
sudo chown -R root:root "${MON:?}" && sudo chmod g-s "${MON:?}" && sudo chmod -R go-w "${MON:?}"

# Compte système sans mot de passe ni connexion possible
sudo useradd --system --no-create-home --shell /usr/sbin/nologin ploufnas

# Le dashboard lit config.json, écrit dans reglages/, et ne peut pas lire ntfy.json
sudo mkdir -p "${MON:?}/reglages"
sudo chown -R ploufnas:ploufnas "${MON:?}/reglages" && sudo chmod 750 "${MON:?}/reglages"
sudo chgrp ploufnas "${MON:?}/config.json" && sudo chmod 640 "${MON:?}/config.json"
sudo chmod 600 "${MON:?}/ntfy.json"

# Vérification : « OK » puis « refusé », et aucun « + » dans la liste
sudo -u ploufnas test -r "${MON:?}/config.json" && echo OK
sudo -u ploufnas test -r "${MON:?}/ntfy.json" || echo refusé
ls -la "${MON:?}"
```

> 💡 Pour annuler le retrait des ACL : `sudo setfacl --restore=/root/monitoring-acl.sauvegarde`. Pour donner accès aux données depuis le réseau, partagez-les en **lecture seule** (privilèges du dossier partagé dans OMV), jamais en écriture.

**8.2 — Services.** Les fichiers sont fournis dans `nas/`. Il faut les copier dans `/etc/systemd/system/` puis y remplacer `VOTRE_UUID` :

```bash
sudo cp ~/PloufNAS/nas/monitor-climat.service /etc/systemd/system/
sudo cp ~/PloufNAS/nas/dashboard-climat.service /etc/systemd/system/
sudo sed -i "s/VOTRE_UUID/$UUID/g" /etc/systemd/system/monitor-climat.service \
                                    /etc/systemd/system/dashboard-climat.service

# Vérifier qu'il ne reste aucun VOTRE_UUID (la commande ne doit rien afficher)
grep VOTRE_UUID /etc/systemd/system/*-climat.service

# Recharger systemd, puis activer + démarrer
sudo systemctl daemon-reload
sudo systemctl enable --now monitor-climat.service
sudo systemctl enable --now dashboard-climat.service

# Vérifier l'état
systemctl status monitor-climat.service
systemctl status dashboard-climat.service

# Logs en direct
journalctl -u monitor-climat.service -f
journalctl -u dashboard-climat.service -f
```

### 9. Vérification

Checklist après installation :

- [ ] Le fichier CSV se remplit bien (1 ligne/minute)
- [ ] Le dashboard affiche les données (`http://IP-DU-NAS:5000`)
- [ ] Les valeurs changent si on souffle sur le capteur
- [ ] Après `sudo reboot`, les deux services redémarrent seuls et les mesures reviennent sans débrancher l'Arduino
- [ ] La notification de démarrage `[OK]` arrive sur le téléphone
- [ ] L'alerte humidité > 80 % se déclenche (souffler sur le capteur)
- [ ] L'alerte température > 30 °C se déclenche (si testable)
- [ ] En mode complet, le CPU et chaque disque affichent leur température (survol : modèle, SMART, heures de fonctionnement)

---

## 📊 Utilisation

### Le dashboard

Depuis un navigateur sur le réseau local :

```
http://IP-DU-NAS:5000
```

Pour trouver l'IP du NAS : `hostname -I`.

Le bouton **?**, à droite de **⚙️ Paramètres**, ouvre une aide résumée du dashboard (affichage, alertes, paramètres, dépannage).

**⚙️ Paramètres** est découpé en sections repliables :

| Section | Contenu | Enregistré |
|---|---|---|
| **Affichage** | mode, affichage tablette, composants, affichage du second capteur, thème | dans ce navigateur, sans mot de passe |
| **Capteurs et alertes** | nombre de capteurs (1 ou 2), seuils climat, alertes système | sur le NAS, mot de passe |
| **Mesures** | couleurs du graphique, début de l'analyse | sur le NAS, mot de passe |
| **Export CSV** | téléchargement des mesures | rien (lecture seule) |

**Affichage tablette** (case dans **Affichage**, à cocher sur la tablette seulement) : pour une tablette posée en paysage. La page occupe toute la hauteur de l'écran, le graphique prend la place libre, et textes, icônes et boutons grandissent avec la largeur de l'écran (boutons d'au moins 48 px, paramètres plus faciles à toucher). Téléphones et ordinateurs, où la case reste décochée, ne changent pas.

**Glissement** (écran tactile, mode complet, sans réglage) : la page s'ouvre normalement (vue d'ensemble). Glissez à gauche ou à droite pour voir les fenêtres une par une en plein écran : Graphique, Statistiques, Événements récents, Vide technique, puis Disques et CPU (regroupés), et retour à la vue d'ensemble (en boucle). Les pastilles en bas indiquent la position ; touchez-en une pour y aller directement. Seules les fenêtres affichées (selon les composants choisis) font partie de la boucle. À la souris, rien ne change.

Ce que signifie l'affichage :

| Affichage | Signification |
|---|---|
| Valeur sur fond rouge | au-dessus du seuil d'alerte |
| Valeurs encadrées en pointillés, courbes en pointillés | [second capteur](#second-capteur-optionnel) |
| Zone grisée sur le graphique | ouverture de porte probable (voir plus bas) |
| Liseré rouge, valeurs et courbes grisées, « Aucune mesure reçue depuis… » | plus aucune mesure depuis 5 minutes : la date n'est indiquée que si la dernière mesure n'est pas du jour même. Tout redevient normal dès la mesure suivante |
| Disque 💤 | en veille : PloufNAS ne le réveille pas et montre sa dernière valeur connue |
| Disque ⚠️ absent | le disque n'est plus vu par le système |

Le survol des courbes affiche la date et l'heure de chaque mesure.

**Période du graphique** : 30 min (mesures brutes), 24 h (moyennes sur 10 min) ou 7 jours (moyennes sur 1 h). Une coupure de mesures apparaît comme un trou dans les courbes.

**Analyse** (mode complet, calculée à partir de `climat.csv`, et de `vide.csv` pour le second capteur) :

- **Statistiques** : moyenne, minimum et maximum sur la période choisie pour le graphique, et écart « depuis hier » (moyenne de la dernière heure, comparée à la même heure la veille). « Stable » : écart inférieur à 0,3 °C ou à 2 points d'humidité. Placez le curseur sur l'icône (ou touchez-la) pour voir la durée réellement mesurée.
- **Événements récents** : les 3 derniers des 30 derniers jours ; placez le curseur sur l'icône (ou touchez-la) pour voir les 10 derniers. Ce sont les dépassements de seuil (recherchés avec les seuils **actuels**) et les coupures de plus de 15 minutes sans mesure.

**Ouverture porte** : une chute brusque de la température de la niche (au moins 0,8 °C en 5 minutes) signale une ouverture probable de la porte ou de la trappe. Sur l'historique réel, seules les visites dans la cave atteignent ce seuil : environ −2 °C, puis retour à la normale en 45 à 60 minutes. L'ouverture dure jusqu'au retour à 0,3 °C de la température d'avant (2 h au plus). Elle apparaît dans **Événements récents** (durée et chute de température) et en zone grisée sur le graphique. Les mesures prises pendant ce temps restent dans le CSV et sur les courbes, mais sont **exclues des statistiques** (des deux capteurs) ; la bulle des Statistiques indique combien d'ouvertures ont été exclues. Les alertes ne changent pas. Réglages en haut de `analyse.py` : `CHUTE_OUVERTURE`, `FENETRE_CHUTE`, `RETOUR_OUVERTURE`, `DUREE_MAX_OUVERTURE`.

**Second capteur** (s'il est [branché](#second-capteur-optionnel)) : ses valeurs s'affichent avec celles de la niche dans les **Statistiques**, et une carte **Vide technique** dans la rangée du bas résume, sur la période du graphique :

- **Humidité** : moyenne, plus basse et plus haute.
- **Condensation** : la plus petite marge entre la température et le point de rosée (0 °C = condensation), et le point de rosée moyen.
- **Eau dans l'air** : écart moyen d'humidité absolue avec la niche (« comme », « plus que » ou « moins que », à 0,3 g/m³ près, la précision du capteur), écart maximal et seuil d'alerte. Plus d'eau que dans la niche : elle vient d'ailleurs (fuite, infiltration, mur).

Les arrivées d'eau probables (écart au-dessus du seuil pendant 2 h) apparaissent aussi dans **Événements récents**. **⚙️ Paramètres → Affichage → Second capteur** choisit l'affichage : statistiques et carte (par défaut), statistiques seulement ou carte seulement (propre à chaque navigateur).

Après un déplacement du capteur, réglez **⚙️ Paramètres → Mesures → Ignorer avant le** : les mesures plus anciennes ne comptent plus dans l'analyse ni dans les courbes 24 h et 7 jours, mais restent dans le CSV.

**Export des données** (⚙️ Paramètres, sans mot de passe) : télécharge un fichier CSV standard (virgule comme séparateur, point décimal, UTF-8).

- **Période** : 24 h, 7 jours, 30 jours, tout l'historique ou deux dates au choix ; la case « Ignorer les mesures avant le début de l'analyse » (cochée par défaut) applique la date réglée ci-dessus.
- **Précision** : chaque mesure (1 min), ou moyennes par 10 min (par défaut), par heure ou par jour, en heure locale du NAS. Une période sans mesure n'a pas de ligne.
- **Colonnes** : `date`, `temperature_c`, `humidite_pct`, `humidite_absolue_g_m3` et `point_de_rosee_c`, puis les mêmes préfixées par `vide_` si le [second capteur](#second-capteur-optionnel) a mesuré pendant la période, et enfin `ouverture` (1 si la période contient une ouverture de porte probable : filtrez sur 0 pour retrouver les mesures utilisées par les statistiques). Les deux dernières sont calculées à partir de la température et de l'humidité (formule de Magnus) : l'humidité absolue montre si de l'eau entre dans l'air, le point de rosée indique le risque de condensation.
- **Légende** : les lignes en tête du fichier, qui commencent par `#`, expliquent son contenu, sa lecture et l'interprétation des valeurs. Elles ne contiennent aucune virgule, pour rester dans la première colonne d'un tableur ; pandas les ignore avec `comment="#"`.

Dans **⚙️ Paramètres**, l'affichage (mode, composants, thème) est propre à chaque navigateur et se modifie librement. Les seuils, les alertes, les couleurs et le début de l'analyse sont enregistrés sur le NAS : dès que l'un d'eux est modifié, le bouton devient **Enregistrer sur le NAS** et reste grisé tant que le mot de passe n'est pas saisi. Fermer le panneau sans enregistrer annule ces modifications.

**Optionnel** — accès depuis l'extérieur : voir [Accès depuis l'extérieur](#accès-depuis-lextérieur) (VPN recommandé, ou reverse proxy HTTPS). ⚠️ **N'exposez jamais le dashboard directement sur Internet**.

### Les notifications

| Notification | Quand |
|---|---|
| `[OK] Monitoring climatique demarre` | au démarrage du collecteur (retentée tant que ntfy n'est pas joignable) |
| `[ALERTE] Temperature NAS` / `[ALERTE] Humidite NAS` | une mesure dépasse le seuil |
| `[URGENT] Plus de donnees du capteur` | aucune mesure valide depuis 15 minutes |
| `[ALERTE] Arrivee d'eau probable dans le vide technique` | [second capteur](#second-capteur-optionnel) : son air contient plus d'eau que celui de la niche, au-delà de `seuils.ecart_eau_max`, depuis 2 h |
| `[URGENT] Plus de donnees du vide technique` | second capteur (réglé à 2 capteurs) : aucune mesure depuis 15 minutes |
| `[URGENT] Ecriture CSV impossible` | le fichier CSV ne peut plus être écrit (volume non monté…) |
| CPU, disques, SMART, disque qui n'est plus détecté | voir [Alertes système](#alertes-système) |
| `[URGENT] Erreur du script monitoring` | le collecteur s'arrête sur une erreur inattendue (systemd le relance) |

Chaque alerte est suivie d'une notification de retour à la normale quand le problème disparaît.

---

## 🔄 Mettre à jour PloufNAS

### Procédure courante

En SSH sur le NAS (`UUID` et `MON` : voir l'[étape 2](#2-dossier-partagé-et-dépôt)) :

```bash
UUID=collez-ici-votre-uuid
MON=/srv/dev-disk-by-uuid-$UUID/monitoring

# 1. Récupérer la nouvelle version
cd ~/PloufNAS && git pull --ff-only

# 2. Copier les scripts et la page web (les droits des fichiers existants sont conservés)
sudo cp nas/*.py "${MON:?}/"
sudo cp -r nas/static/. "${MON:?}/static/"

# 3. Redémarrer les services et vérifier
sudo systemctl restart monitor-climat dashboard-climat
systemctl is-active monitor-climat dashboard-climat
journalctl -u monitor-climat -n 5 --no-pager
```

Rechargez ensuite le dashboard avec **Ctrl+F5**, sinon le navigateur garde l'ancienne page en cache.

> 💡 Consultez le [CHANGELOG](CHANGELOG.md) avant de mettre à jour : il signale les versions qui demandent une étape de plus, comme un nouveau croquis à téléverser sur l'Arduino (depuis votre ordinateur, comme à l'[étape 1](#1-arduino)) ou une procédure particulière (ci-dessous).

### Passer à la 1.3.0 depuis une version 0.5.0 ou plus récente

La 1.3.0 fait tourner le dashboard sans root (voir [Dashboard sans root](#dashboard-sans-root)) et répartit la configuration en trois fichiers.

```bash
UUID=collez-ici-votre-uuid
MON=/srv/dev-disk-by-uuid-$UUID/monitoring
cd ~/PloufNAS && git pull
sudo cp nas/*.py "${MON:?}/" && sudo cp -r nas/static/. "${MON:?}/static/"

# Répartition automatique de config.json en trois fichiers (vos réglages sont conservés)
sudo systemctl restart monitor-climat
ls "${MON:?}/ntfy.json" "${MON:?}/reglages/reglages.json"
```

Puis suivez l'[étape 8](#8-droits-et-services-systemd) : ACL d'OMV, création du compte et droits (8.1), copie du nouveau `dashboard-climat.service` avec remplacement de l'UUID (8.2), et enfin `sudo systemctl daemon-reload && sudo systemctl restart dashboard-climat`.

### Mise à jour depuis une version 0.4.0 ou plus ancienne

Jusqu'à la version 0.4.0, le dashboard était généré par `setup_dashboard.py` et les réglages étaient écrits dans `monitor_climat.py`. Depuis la 0.5.0, ils sont dans des fichiers de configuration. En SSH sur le NAS :

```bash
UUID=collez-ici-votre-uuid
MON=/srv/dev-disk-by-uuid-$UUID/monitoring
ls -d $MON                                    # doit afficher le dossier

# 1. Récupérer la nouvelle version du dépôt
cd ~/PloufNAS && git pull

# 2. Noter votre topic ntfy actuel (il sera à reporter dans ntfy.json)
grep NTFY_URL $MON/monitor_climat.py

# 3. Arrêter les services et sauvegarder le dossier (dont l'historique climat.csv)
sudo systemctl stop monitor-climat dashboard-climat
sudo cp -a $MON $MON.sauvegarde-$(date +%F)

# 4. Dépendances (sans effet si elles sont déjà installées)
sudo apt update
sudo apt install -y python3-serial python3-flask python3-requests python3-waitress smartmontools

# 5. Supprimer les fichiers des anciennes versions
#    (alertes.json est conservé : ses réglages sont repris automatiquement)
# ${MON:?} : la commande est refusée si MON n'est pas défini (au lieu de viser /)
sudo rm -f "${MON:?}"/setup_dashboard.py "${MON:?}"/index.html
sudo rm -rf "${MON:?}"/assets "${MON:?}"/__pycache__

# 6. Copier la nouvelle version, puis créer la configuration
sudo cp -r ~/PloufNAS/nas/*.py ~/PloufNAS/nas/static "${MON:?}/"
cd $MON
sudo python3 config.py --init
sudo nano ntfy.json                   # reportez le topic noté à l'étape 2 dans "ntfy_url"
sudo python3 config.py --mot-de-passe
sudo python3 config.py --verifier

# 7. Règle udev (l'ancien fichier pouvait s'appeler 99-arduino-nas.rules.rb)
ls /etc/udev/rules.d/ | grep -i arduino
sudo rm -f /etc/udev/rules.d/99-arduino-nas.rules.rb
sudo cp ~/PloufNAS/nas/99-arduino-nas.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules && sudo udevadm trigger
ls -l /dev/arduino_nas

# 8. Compte du dashboard et droits des fichiers (voir l'étape 8.1 de l'installation)
# OMV : un dossier partagé reçoit des ACL qui le rendent modifiable par les utilisateurs
# du NAS (le « + » dans ls -l). Ils pourraient alors modifier les scripts exécutés en root.
# Sauvegarde des ACL, puis seul root peut écrire (la lecture reste possible pour tous).
sudo sh -c 'getfacl -R -p "$0" > /root/monitoring-acl.sauvegarde' "${MON:?}"
sudo setfacl -R -b "${MON:?}"
sudo chown -R root:root "${MON:?}" && sudo chmod g-s "${MON:?}" && sudo chmod -R go-w "${MON:?}"
sudo useradd --system --no-create-home --shell /usr/sbin/nologin ploufnas
sudo mkdir -p "${MON:?}/reglages"
sudo chown -R ploufnas:ploufnas "${MON:?}/reglages" && sudo chmod 750 "${MON:?}/reglages"
sudo chgrp ploufnas "${MON:?}/config.json" && sudo chmod 640 "${MON:?}/config.json"
sudo chmod 600 "${MON:?}/ntfy.json"

# 9. Services systemd
sudo cp ~/PloufNAS/nas/monitor-climat.service ~/PloufNAS/nas/dashboard-climat.service /etc/systemd/system/
sudo sed -i "s/VOTRE_UUID/$UUID/g" /etc/systemd/system/monitor-climat.service \
                                    /etc/systemd/system/dashboard-climat.service
grep VOTRE_UUID /etc/systemd/system/*-climat.service   # ne doit rien afficher
sudo systemctl daemon-reload
sudo systemctl enable --now monitor-climat dashboard-climat

# 10. Vérifier
systemctl status monitor-climat dashboard-climat --no-pager
journalctl -u monitor-climat -n 20 --no-pager
```

Une fois que tout fonctionne, vous pouvez supprimer `$MON/alertes.json` et, après quelques jours, la sauvegarde `$MON.sauvegarde-*`.

> 💡 Téléversez aussi le croquis Arduino actuel (`arduino/sht31_nas_monitor/sht31_nas_monitor.ino`) : il signale les erreurs de lecture du capteur et débloque lui-même le bus I2C. La surveillance fonctionne aussi avec l'ancien.

---

## 📝 Configuration

### Seuils et fichiers

Les seuils se règlent dans le panneau **⚙️ Paramètres** du dashboard (section « Capteurs et alertes », mot de passe requis) ou dans `reglages/reglages.json`. Ils sont pris en compte **sans redémarrer** le service : `monitor_climat.py` relit les fichiers de configuration dès qu'ils changent. Une configuration invalide est ignorée (l'ancienne reste active) et signalée dans `journalctl`.

Paramètres (`seuils.*`, `analyse.*` et `capteurs.*` dans `reglages/reglages.json`, `ntfy_*` dans `ntfy.json`, les autres dans `config.json`) :

| Paramètre | Description | Valeur par défaut |
|---|---|---|
| `seuils.temp_max` | Seuil de température (°C) | `30.0` |
| `seuils.hum_max` | Seuil d'humidité (%) | `80.0` |
| `seuils.temp_hysteresis` | Écart sous le seuil avant le retour à la normale (température) | `1.0` (°C) |
| `seuils.hum_hysteresis` | Écart sous le seuil avant le retour à la normale (humidité) | `2.0` (%) |
| `seuils.ecart_eau_max` | Arrivée d'eau probable dans le vide technique ([second capteur](#second-capteur-optionnel)) : écart d'humidité absolue avec la niche, pendant 2 h (g/m³) | `1.5` |
| `capteurs.nombre` | `1` ou `2` : le [second capteur](#second-capteur-optionnel) est affiché et surveillé seulement avec `2` | `1` (`2` si `vide.csv` existait déjà) |
| `analyse.debut` | Les mesures antérieures sont ignorées par l'analyse (`AAAA-MM-JJTHH:MM`, heure du NAS) | vide (tout l'historique) |
| `ntfy_url` | URL ntfy + topic | `http://localhost:8080/VOTRE-TOPIC` |
| `ntfy_jeton` | Jeton d'accès ntfy, à enregistrer avec `sudo python3 config.py --jeton-ntfy` (facultatif) | vide (pas d'authentification) |
| `port_serie` | Port série de l'Arduino | `/dev/arduino_nas` |
| `fichier_csv` | Historique (relatif au dossier `monitoring`, ou chemin absolu) | `climat.csv` |

### Alertes système

Panneau ⚙️ Paramètres → « Capteurs et alertes », ou `alertes_systeme` dans `reglages/reglages.json` :

| Alerte | Déclenchement | Retour à la normale |
|---|---|---|
| Température CPU | au-dessus du seuil (75 °C par défaut) | 3 °C sous le seuil |
| Température disques | un disque au-dessus du seuil (50 °C par défaut) | 2 °C sous le seuil |
| État SMART dégradé | auto-diagnostic SMART en échec, ou secteurs réalloués / en attente / irrécupérables | plus aucune anomalie |
| Disque qui n'est plus détecté ou ne répond plus (`[URGENT] Disque disparu ou muet`) | un disque connu n'est plus listé par le système, ou ne répond plus à SMART deux relevés de suite (~10 min) | le disque répond de nouveau |

Le fonctionnement des relevés (veille des disques, disque retiré volontairement) est détaillé dans [Surveillance des disques](#surveillance-des-disques).

### Options du dashboard

Section `dashboard` de `config.json`. Elles se règlent uniquement dans le fichier (jamais depuis le navigateur), puis `sudo systemctl restart dashboard-climat`.

| Option | Rôle | Par défaut |
|---|---|---|
| `adresse` | Adresse d'écoute. `127.0.0.1` : accessible seulement depuis le NAS (derrière un reverse proxy installé sur le NAS) | `0.0.0.0` (tout le réseau) |
| `port` | Port d'écoute | `5000` |
| `consultation_protegee` | `true` : le mot de passe est demandé dès l'ouverture du dashboard (fenêtre du navigateur, nom d'utilisateur libre) | `false` |
| `derriere_proxy` | `true` : le dashboard est derrière un reverse proxy, dont il prend en compte les en-têtes `X-Forwarded-*` (adresse réelle du visiteur, pour le blocage des mots de passe faux) | `false` |

> ⚠️ Le mot de passe circule en clair en HTTP. Si le dashboard est accessible hors de votre réseau, il doit l'être **uniquement en HTTPS** (reverse proxy) ou **via un VPN**, avec `consultation_protegee` à `true`. Ne mettez `derriere_proxy` à `true` que si un proxy est réellement devant le dashboard : sinon un visiteur pourrait se faire passer pour une autre adresse et contourner le blocage.

Le dashboard utilise le serveur de production **waitress** s'il est installé (`sudo apt install python3-waitress`), sinon le serveur intégré de Flask, réservé à un usage en réseau local.

### Réglages avancés

En haut de `monitor_climat.py` (redémarrage du service nécessaire) :

| Paramètre | Description | Valeur par défaut |
|---|---|---|
| `DELAI_SANS_DONNEES` | Délai avant alerte "pas de données" | `15 * 60` (15 min) |
| `INTERVALLE_LECTURE` | Fréquence de lecture du port série | `5` (secondes) |
| `INTERVALLE_ECRITURE` | Fréquence d'écriture dans le CSV | `60` (secondes) |
| `DELAI_RECONNEXION` | Délai entre deux tentatives d'ouverture du port série | `10` (secondes) |
| `DELAI_RELANCE_ARDUINO` | Silence de l'Arduino (port ouvert, aucune ligne) avant de le redémarrer par le signal DTR | `60` (secondes) |
| `DELAI_RELANCE_ARDUINO_MAX` | Écart maximal entre deux redémarrages : le délai double à chaque essai sans effet | `30 * 60` (30 min) |
| `INTERVALLE_SYSTEME` | Fréquence du relevé matériel (les disques : `INTERVALLE_DISQUES` de `systeme.py`, 5 min) | `60` (secondes) |

En haut de `dashboard.py` (redémarrage de `dashboard-climat` nécessaire) : `DELAI_MESURES_A_JOUR`, délai sans nouvelle mesure avant que le dashboard la signale comme périmée (`5 * 60`, 5 min).

En haut de `analyse.py` (même redémarrage) : `DELAI_COUPURE` (durée sans mesure signalée comme une coupure, 15 min), `NB_EVENEMENTS` (10) et `JOURS_ANALYSES` (30).

---

## 🔐 Sécurité

- ❌ Ne **jamais** exposer Flask ou ntfy directement sur Internet : passez par un VPN ou un reverse proxy HTTPS ([Accès depuis l'extérieur](#accès-depuis-lextérieur))
- ✅ L'enregistrement des réglages depuis le dashboard est protégé par **mot de passe** (empreinte PBKDF2 dans `config.json`). Par défaut, la consultation reste ouverte au réseau local. Pour ntfy, activez son authentification si besoin ([jeton](#protéger-ntfy-par-un-jeton-facultatif)).
- ✅ Après **5 mots de passe incorrects en 15 minutes**, l'adresse IP concernée est bloquée jusqu'à la fin de ce délai.
- ✅ La page applique une politique de sécurité stricte (CSP : aucun script extérieur ni en ligne, pas d'affichage dans un cadre) et les réglages ne peuvent pas être envoyés depuis un autre site.
- ✅ Restreindre l'accès au **LAN** via pare-feu
- ✅ Le dashboard tourne sous un compte dédié **sans droits**, dans un service systemd durci : il ne peut ni lire l'adresse ntfy et son jeton, ni modifier les scripts ; il n'écrit que les seuils, alertes, couleurs et début de l'analyse (voir [Dashboard sans root](#dashboard-sans-root))
- ✅ Choisir un **nom de topic ntfy long et aléatoire** (il fait office de mot de passe)
- ✅ Garder le système à jour (`sudo apt update && sudo apt upgrade`)

### Dashboard sans root

Le dashboard est le seul service accessible par le réseau : s'il présentait une faille, il ne faudrait pas qu'elle donne la main sur le NAS. Depuis la 1.3.0 :

- il tourne sous le compte système `ploufnas`, sans mot de passe ni shell, dans un service systemd durci (système en lecture seule, aucun privilège possible) ;
- il **lit** `config.json` (groupe `ploufnas`, droits `640`) pour vérifier le mot de passe, mais ne peut pas le modifier ;
- il ne peut **pas lire** `ntfy.json` : impossible pour un attaquant d'envoyer de fausses notifications sur votre téléphone ;
- il n'**écrit** que dans `reglages/`, et seuls les seuils, alertes, couleurs et début de l'analyse y sont lus, toujours validés : un fichier falsifié ne peut rien faire d'autre que changer ces réglages.

Pour passer à ce fonctionnement depuis une version plus ancienne : voir [Passer à la 1.3.0](#passer-à-la-130-depuis-une-version-050-ou-plus-récente).

### Protéger ntfy par un jeton (facultatif)

Sans authentification, quiconque connaît le nom du topic peut lire vos alertes ou en envoyer de fausses. En réseau local, un topic long et aléatoire suffit. Si votre serveur ntfy est **accessible depuis Internet**, activez son authentification : PloufNAS envoie alors ses notifications avec un **jeton**, et le téléphone se connecte avec son propre compte.

**1. Activer l'authentification de ntfy.** Dans le fichier Compose de ntfy (**Services → Compose → Fichiers**), ajoutez deux variables et un volume pour la base des utilisateurs :

```yaml
    environment:
      - TZ=Europe/Paris
      - NTFY_AUTH_FILE=/var/lib/ntfy/user.db
      - NTFY_AUTH_DEFAULT_ACCESS=deny-all
    volumes:
      - CHANGE_TO_COMPOSE_DATA_PATH/ntfy/cache:/var/cache/ntfy
      - CHANGE_TO_COMPOSE_DATA_PATH/ntfy/config:/etc/ntfy
      - CHANGE_TO_COMPOSE_DATA_PATH/ntfy/lib:/var/lib/ntfy
```

Enregistrez, puis cliquez sur **Up** sur la ligne `ntfy` : le conteneur est recréé avec les nouveaux réglages (un simple redémarrage ne suffit pas). Vérifiez avec `sudo docker exec ntfy ntfy user list` : la ligne `no access to any (other) topics` confirme l'activation. À partir de là, plus personne ne peut lire ni écrire sans compte : les notifications sont suspendues jusqu'à l'étape 3.

**2. Créer les comptes et le jeton** (en SSH sur le NAS, remplacez `VOTRE-TOPIC`) :

```bash
# Compte utilisé par PloufNAS : il peut seulement publier.
# Son mot de passe, tiré au hasard, ne sert jamais (PloufNAS utilise le jeton).
sudo docker exec -e NTFY_PASSWORD="$(openssl rand -hex 16)" ntfy ntfy user add ploufnas
sudo docker exec ntfy ntfy access ploufnas VOTRE-TOPIC write-only
sudo docker exec ntfy ntfy token add ploufnas        # affiche un jeton tk_…

# Compte du téléphone : il peut seulement lire.
# Le mot de passe n'est écrit qu'une fois, dans P ; history -c l'efface de l'historique.
P='MotDePasseTelephone'; history -c
sudo docker exec -e NTFY_PASSWORD="$P" ntfy ntfy user add telephone
sudo docker exec ntfy ntfy access telephone VOTRE-TOPIC read-only
# Vérification : doit afficher les messages du topic, et non « unauthorized »
curl -s -u "telephone:$P" "http://localhost:8080/VOTRE-TOPIC/json?poll=1&since=1h"; unset P
```

> 💡 La variable `NTFY_PASSWORD` évite la saisie interactive de ntfy, qui échoue souvent quand la commande est collée (la touche Entrée en trop envoie un mot de passe vide). Pour changer un mot de passe plus tard : `ntfy user change-pass` au lieu de `ntfy user add`.

**3. Enregistrer le jeton dans PloufNAS**, puis vérifier :

```bash
cd "${MON:?}"                            # MON : voir l'étape 2 de l'installation
sudo python3 config.py --jeton-ntfy      # collez le jeton tk_… affiché à l'étape 2
sudo systemctl restart monitor-climat    # envoie la notification de démarrage
journalctl -u monitor-climat -n 5 --no-pager
```

Le jeton est pris en compte sans redémarrage ; le redémarrage sert seulement à envoyer une notification de test. Il est conservé dans `ntfy.json` (lisible par `root` uniquement) et n'est jamais transmis au navigateur.

**4. Connecter le téléphone.** Dans l'application ntfy : **Paramètres → Gérer les utilisateurs → Ajouter**, indiquez l'adresse du serveur et le compte `telephone`. La notification de démarrage doit apparaître.

> ⚠️ L'adresse du serveur doit être **exactement** celle de l'abonnement au topic, au caractère près : `http://IP-DU-NAS:8080` et `http://IP-DU-NAS:8080/` sont deux serveurs différents pour l'application, qui affiche alors une erreur 401/403. L'adresse d'un compte ne se modifie pas : supprimez-le et ajoutez-le de nouveau.
>
> Si un jeton a été divulgué : `ntfy token add ploufnas`, `sudo python3 config.py --jeton-ntfy` avec le nouveau, puis `ntfy token remove ploufnas tk_ancien`. Attention : `ntfy token list` affiche les jetons **en entier** ; pour vérifier sans les montrer, comptez-les avec `sudo docker exec ntfy ntfy token list ploufnas | grep -c tk_`.

> ⚠️ Hors du réseau local, `ntfy_url` doit commencer par `https://` : en HTTP, le jeton circule en clair. PloufNAS le signale au démarrage dans `journalctl`.
>
> Pour revenir sans authentification : retirez les deux variables `NTFY_AUTH_*` du fichier Compose et mettez `"ntfy_jeton": ""` dans `ntfy.json`.

### Accès depuis l'extérieur

Par défaut, PloufNAS n'est accessible que sur votre réseau local, et c'est le plus sûr. Pour consulter le dashboard ou recevoir les alertes hors de chez vous, **n'ouvrez jamais** les ports 5000 (dashboard) ou 8080 (ntfy) sur votre box : passez par un **VPN** (recommandé) ou par un **reverse proxy HTTPS**.

| | VPN (Tailscale, WireGuard) | Reverse proxy HTTPS (Caddy) |
|---|---|---|
| Ce qui est visible sur Internet | rien | le dashboard et ntfy, protégés par mot de passe |
| Nom de domaine, ouverture de ports | non (Tailscale) | oui (domaine, ports 80 et 443) |
| Sur le téléphone | l'application VPN doit être active | rien de plus |
| Difficulté | faible | moyenne |

#### Option 1 — VPN avec Tailscale (recommandé)

Tailscale crée un réseau privé chiffré entre vos appareils, sans ouvrir de port sur la box.

```bash
# Sur le NAS
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up            # affiche un lien : ouvrez-le pour connecter le NAS à votre compte
tailscale ip -4              # adresse du NAS sur le réseau Tailscale (100.x.y.z)
```

Installez ensuite l'application **Tailscale** sur le téléphone, avec le même compte. Le dashboard est alors accessible partout à l'adresse `http://100.x.y.z:5000`.

> 💡 **ntfy** : dans l'application, abonnez-vous au topic sur le serveur `http://100.x.y.z:8080`, l'adresse Tailscale, plutôt que sur l'adresse locale. Elle fonctionne à la maison comme à l'extérieur, et vous évite deux abonnements. Si l'authentification ntfy est active, le compte `telephone` doit être déclaré pour cette même adresse.

Alternative sans compte extérieur : **WireGuard**, à installer sur le NAS (plugin `openmediavault-wireguard` d'omv-extras, s'il est disponible pour votre version d'OMV). Il faut alors ouvrir **un seul** port UDP sur la box, celui du VPN.

#### Option 2 — Reverse proxy HTTPS avec Caddy

À réserver aux cas où un VPN n'est pas possible. Il faut un nom de domaine (par exemple `nas.example.org` et `ntfy.example.org`) qui pointe vers votre adresse IP publique, et rediriger les ports **80 et 443** de la box vers le NAS. Caddy obtient et renouvelle seul les certificats HTTPS.

**1. Libérer les ports 80 et 443.** L'interface web d'OMV les utilise : changez son port dans **Système → Workbench** (par exemple 8000), puis reconnectez-vous sur `http://IP-DU-NAS:8000`.

**2. Réserver le dashboard et ntfy au proxy.** Dans `config.json`, section `dashboard` :

```json
"dashboard": {
    "adresse": "127.0.0.1",
    "port": 5000,
    "consultation_protegee": true,
    "derriere_proxy": true
}
```

puis `sudo systemctl restart dashboard-climat`. Dans le fichier Compose de ntfy, remplacez `"8080:80"` par `"127.0.0.1:8080:80"`, ajoutez `NTFY_BASE_URL=https://ntfy.example.org` et `NTFY_BEHIND_PROXY=true` aux variables d'environnement, **activez l'authentification** ([jeton](#protéger-ntfy-par-un-jeton-facultatif)), puis cliquez sur **Up**. `ntfy_url` (dans `ntfy.json`) peut rester sur `http://localhost:8080/…` : la surveillance publie depuis le NAS lui-même.

**3. Créer le conteneur Caddy** (Services → Compose → Fichiers) :

```yaml
services:
  caddy:
    image: caddy:2
    container_name: caddy
    network_mode: host          # pour joindre 127.0.0.1:5000 et 127.0.0.1:8080
    volumes:
      - CHANGE_TO_COMPOSE_DATA_PATH/caddy/Caddyfile:/etc/caddy/Caddyfile:ro
      - CHANGE_TO_COMPOSE_DATA_PATH/caddy/data:/data
    restart: unless-stopped
```

avec ce fichier `Caddyfile` :

```
nas.example.org {
    reverse_proxy 127.0.0.1:5000
}
ntfy.example.org {
    reverse_proxy 127.0.0.1:8080
}
```

**4. Vérifier depuis l'extérieur** (téléphone en 4G, Wi-Fi coupé) : `https://nas.example.org` doit demander le mot de passe, et `http://VOTRE-IP-PUBLIQUE:5000` ne doit **pas** répondre. Dans l'application ntfy, abonnez-vous sur `https://ntfy.example.org` avec le compte `telephone`.

> ⚠️ Avec un reverse proxy, le dashboard est visible de tout Internet : choisissez un mot de passe long, gardez le système à jour, et n'exposez **jamais** l'interface d'OMV de la même façon. Après 5 mots de passe faux, une adresse est bloquée 15 minutes ; cela ne remplace pas un VPN.

---

## 🔧 Dépannage

Premier réflexe : `journalctl -u monitor-climat -n 50 --no-pager` (collecteur) ou `journalctl -u dashboard-climat -n 50 --no-pager` (dashboard).

**Arduino et capteur**

| Symptôme | Piste à explorer |
|---|---|
| Port série absent | Vérifiez `ls -l /dev/arduino_nas`, `/dev/ttyUSB*` / `/dev/ttyACM*`, `lsusb`, `dmesg \| tail` ; règle udev : [étape 4](#4-port-série-fixe-règle-udev) |
| Plus aucune mesure alors que le port est ouvert (souvent après un redémarrage du NAS) | Le collecteur redémarre l'Arduino tout seul (« L'Arduino ne répond plus » dans `journalctl -u monitor-climat`). Si rien ne revient : débranchez et rebranchez le câble USB de l'Arduino |
| « L'Arduino signale une erreur de lecture du capteur » | Le SHT31 ne répond pas : vérifiez son câblage (SDA/SCL, 3.3V) |
| Données illisibles | Baudrate 9600 ? Droits série (`dialout`) ? |
| Second capteur absent du dashboard | Nombre de capteurs réglé à 2 (**⚙️ Paramètres → Capteurs et alertes**) ? |
| Second capteur affiché « -- » ou grisé, absent de l'écran | Pont AD → VIN fait sur **ce** capteur ? Câblage (mêmes fils que le premier) ? Le croquis `arduino/test_i2c` doit voir `0x44` et `0x45` ([Second capteur](#second-capteur-optionnel)) |
| Valeurs du second capteur encadrées mais grisées | Il ne répond plus : câble trop long ou mal serré, pont AD défait. L'alerte `[URGENT] Plus de donnees du vide technique` part au bout de 15 minutes |
| CSV vide | `journalctl -u monitor-climat -n 50` |

**Notifications**

| Symptôme | Piste à explorer |
|---|---|
| Notification ntfy non reçue | Vérifiez que le conteneur tourne : `docker ps \| grep ntfy`, puis testez avec `curl` ([étape 5.4](#5-ntfy-alertes-push)). Seuils non dépassés : aucune alerte n'est envoyée, c'est normal |
| ntfy inaccessible | Testez `curl http://localhost:8080/v1/health` sur le NAS |
| `ntfy a refusé la notification (HTTP 401)` ou `(HTTP 403)` | Le serveur ntfy exige un jeton, ou refuse celui de `ntfy.json` : voir [Protéger ntfy par un jeton](#protéger-ntfy-par-un-jeton-facultatif) |

**Dashboard**

| Symptôme | Piste à explorer |
|---|---|
| Dashboard inaccessible | Bonne IP ? Pare-feu OMV ? Port 5000 ouvert ? |
| Liseré rouge, « Aucune mesure reçue depuis… » | Le collecteur ne reçoit plus de mesures : voir « Arduino et capteur » ci-dessus |
| « Mot de passe incorrect » / « Aucun mot de passe n'est défini » | Sur le NAS : `cd $MON && sudo python3 config.py --mot-de-passe` |
| « Configuration du NAS illisible ou invalide » | Droits des fichiers à revoir ([étape 8.1](#8-droits-et-services-systemd)), ou fichier abîmé : `sudo python3 config.py --verifier` et `journalctl -u dashboard-climat -n 20` |
| Mode complet : « Relevé matériel indisponible » | Le relevé est fait par `monitor-climat` : vérifiez qu'il tourne (`systemctl is-active monitor-climat`). Le premier relevé arrive 30 s après son démarrage |
| Images ou graphique absents, ou ancienne page après une mise à jour | Le dossier `monitoring/static/` est incomplet : recopiez `nas/static` ([étape 6](#6-scripts-et-configuration)), puis Ctrl+F5 |
| Thème ne change pas | Videz le cache navigateur (Ctrl+F5) |
| « Ouverture porte » sans que personne ne soit venu, ou une visite non détectée | Ajustez `CHUTE_OUVERTURE` (0,8 °C par défaut) en haut de `analyse.py`, puis redémarrez `dashboard-climat` |

**Disques**

| Symptôme | Piste à explorer |
|---|---|
| Disque affiché `-- °C` ou « Lecture impossible » | Testez `sudo smartctl -j -H -A /dev/sdX` ; installez `smartmontools` si la commande est absente |
| Disque affiché ⚠️ absent | Il n'est plus vu par le système : vérifiez câble, alimentation et `cat /proc/mdstat`. Retiré volontairement : `sudo systemctl restart monitor-climat` pour l'oublier |
| Disque affiché 💤 | Il est en veille : PloufNAS ne le réveille pas et montre sa dernière valeur connue |

**Services et installation**

| Symptôme | Piste à explorer |
|---|---|
| Service ne démarre pas | `journalctl -u <monitor-climat\|dashboard-climat> -xe` |
| `Configuration invalide` dans les logs | `sudo python3 config.py --verifier` indique la valeur en cause |
| Erreur "UUID not found" | Vérifiez que `VOTRE_UUID` a bien été remplacé ([étape 8.2](#8-droits-et-services-systemd)) |
| Service bloqué au démarrage (`Dependency failed`) | Le volume n'est pas monté ou l'UUID est faux : `grep RequiresMountsFor /etc/systemd/system/*-climat.service` puis `ls /srv/` |
| `dashboard.py` introuvable, ou `No module named 'analyse'` | Recopiez tous les scripts `nas/*.py` et le dossier `nas/static/` dans `monitoring` ([étape 6](#6-scripts-et-configuration)) |
| Erreur `externally-managed-environment` | N'utilisez pas `pip3` : installez les paquets `python3-*` avec `apt` ([étape 3](#3-dépendances)) |

---

## 🔬 Fonctionnement détaillé

### Logique anti-spam

Le script n'envoie une notification **qu'aux transitions** :
- Normal → Alerte : 1 notification
- Alerte → Normal : 1 notification (retour à la normale)
- Alerte → Alerte : aucune notification (pas de spam)
- Le retour à la normale n'a lieu que sous `seuil - hystérésis` (ex. 78 % pour un seuil à 80 %), pour éviter les rafales quand la valeur oscille autour du seuil.
- Si l'envoi d'une notification échoue (ntfy indisponible), l'état n'est pas modifié : la notification est retentée au cycle suivant.

### Robustesse

- L'alerte « pas de données » est active dès le démarrage : un capteur muet dès le départ est aussi signalé.
- Un Arduino débranché ne fait plus planter le service : le port est rouvert automatiquement, et l'absence de données déclenche l'alerte au bout de `DELAI_SANS_DONNEES`.
- Arduino figé (port ouvert, mais plus aucune ligne) : le collecteur le redémarre par le signal DTR, comme le bouton reset, au bout de `DELAI_RELANCE_ARDUINO`, puis avec un écart doublé à chaque essai. Chaque essai est noté dans `journalctl` (« L'Arduino ne répond plus »).
- Bus I2C bloqué (le capteur ou le LCD peut rester coincé au milieu d'un échange, par exemple après une micro-coupure de l'USB) : le croquis limite chaque échange à 25 ms au lieu d'attendre indéfiniment, et libère le bus au démarrage et après une perte du capteur.
- Le dashboard signale les mesures périmées au bout de 5 minutes (`DELAI_MESURES_A_JOUR` dans `dashboard.py`). L'âge de la dernière mesure est calculé par le NAS, avec l'horloge qui a horodaté le CSV.
- Les lignes série tronquées ou les valeurs hors plage sont ignorées.
- L'Arduino envoie `ERR,...` quand la lecture du SHT31 échoue. Ces lignes ne comptent pas comme des mesures.
- Le second capteur envoie ses propres lignes (`S2,<temp>,<hum>` ou `S2,ERR,...`), ignorées par les versions précédentes du collecteur : le croquis et le NAS peuvent être mis à jour dans n'importe quel ordre.
- Si le CSV ne peut pas être écrit (volume non monté...), une notification unique est envoyée et les alertes restent actives.
- Les préférences d'affichage (mode, composants, période du graphique, affichage du second capteur, dernier thème choisi) sont propres à chaque navigateur ; les seuils, alertes, couleurs et début de l'analyse sont enregistrés sur le NAS.

### Surveillance des disques

Le CPU est relevé chaque minute, les disques toutes les 5 minutes avec `smartctl -n standby` : **un disque en veille n'est jamais réveillé**, il garde sa dernière valeur connue et n'est pas pris en compte pour les alertes tant qu'il dort. Les disques sont identifiés par leur n° de série (le nom `/dev/sdX` peut changer au redémarrage, sans fausse alerte).

**Disque qui n'est plus détecté** : le service se souvient des disques du dernier relevé (`systeme.json`). Un disque qui ne revient pas après un redémarrage du NAS est donc signalé dès le démarrage. Si vous retirez un disque **volontairement**, l'alerte part une fois ; le disque est oublié au redémarrage suivant du service (`sudo systemctl restart monitor-climat`). Le relevé est écrit dans `systeme.json`, que le dashboard lit sans interroger les disques.

---

## 🧑‍💻 Développement

**Tests** (depuis la racine du dépôt, sans matériel) :

```bash
python3 -m unittest discover -s tests
```

Les tests du dashboard sont ignorés si Flask n'est pas installé sur la machine.

**Format du fichier CSV** :

```csv
Date et Heure,Temperature_C,Humidite_Pct
2026-09-17 19:15:00,22.4,47.2
2026-09-17 19:16:00,22.5,47.0
```

**Protocole série** (9600 bauds, une ligne toutes les 2 s) : `DATA,<temp>,<hum>` pour une mesure valide, `ERR,<code>` quand la lecture est impossible.

> ⚠️ Les **titres** des notifications ntfy ne doivent contenir que de l'ASCII (ils passent dans un en-tête HTTP, encodé en latin-1 : erreur `latin-1 codec can't encode` sinon). Les emojis sont acceptés dans le **corps** du message.

**Contribution** : les PR sont bienvenues ! Ouvrez d'abord une *issue* pour discuter de votre idée avant de coder.

---

## 📜 Licence

Ce projet est placé sous licence **GNU General Public License v3.0** — voir le fichier [`LICENSE`](./LICENSE).

### 💡 Pourquoi ce projet est-il sous licence libre ?

Ce projet s'inscrit dans la philosophie du logiciel libre, promue par des associations comme [April](https://www.april.org/).

Le partage des connaissances et des outils est essentiel pour une société numérique plus juste et transparente.

---

## 🙏 Remerciements

- [Rob Tillaart](https://github.com/RobTillaart/SHT31) pour la bibliothèque `SHT31`
- [Frank de Brabander](https://github.com/johnrickman/LiquidCrystal_I2C) pour `LiquidCrystal I2C`
- [binwiederhier](https://github.com/binwiederhier/ntfy) pour **ntfy**
- La communauté OpenMediaVault pour la documentation
