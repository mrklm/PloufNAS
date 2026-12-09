// PloufNAS — croquis de TEST du bus I2C (écran LCD + un ou deux capteurs SHT31)
//
// À quoi il sert : vérifier le câblage d'un second capteur avant de le fixer.
//   - il liste les composants présents sur le bus (attendus : 0x3F écran, 0x44 et 0x45 capteurs) ;
//   - il lit les deux capteurs toutes les 2 s et compte les erreurs de lecture ;
//   - il affiche aussi les mesures sur l'écran (N = niche, V = vide technique).
//
// Utilisation : téléversez-le, ouvrez le moniteur série à 9600 bauds, puis laissez tourner
// quelques minutes avec le câble définitif. Aucune erreur = câblage et longueur de câble bons.
//
// ⚠ Ce n'est PAS le croquis de surveillance : PloufNAS ne reçoit aucune mesure tant qu'il est
// en place. Retéléversez ensuite arduino/sht31_nas_monitor/sht31_nas_monitor.ino.
//
// Il dialogue directement avec les capteurs (sans la bibliothèque SHT31) : un défaut affiché
// ici vient du câblage, pas d'une version de bibliothèque.

#include <Wire.h>
#include <LiquidCrystal_I2C.h>

const uint8_t ADRESSE_LCD = 0x3F;      // certains écrans sont en 0x27 : voir le README
const uint8_t ADRESSE_NICHE = 0x44;    // SHT31 avec AD non connectée
const uint8_t ADRESSE_VIDE = 0x45;     // SHT31 avec AD reliée à son VIN

LiquidCrystal_I2C lcd(ADRESSE_LCD, 16, 2);
bool ecranPresent = false;

struct Capteur {
  uint8_t adresse;
  const char* nom;
  char lettre;              // pour l'écran
  unsigned long reussites;
  unsigned long echecs;
};

Capteur capteurs[] = {
  {ADRESSE_NICHE, "Niche", 'N', 0, 0},
  {ADRESSE_VIDE, "Vide technique", 'V', 0, 0},
};

unsigned long nbCycles = 0;

bool repond(uint8_t adresse) {
  Wire.beginTransmission(adresse);
  return Wire.endTransmission() == 0;
}

void afficherAdresse(uint8_t adresse) {
  Serial.print(F("0x"));
  if (adresse < 16) Serial.print('0');
  Serial.print(adresse, HEX);
}

// ------------------------------------------------------------
// Recherche des composants
// ------------------------------------------------------------
void rechercherComposants() {
  Serial.println();
  Serial.println(F("=== Composants presents sur le bus I2C ==="));
  int nb = 0;
  for (uint8_t a = 1; a < 127; a++) {
    if (!repond(a)) continue;
    nb++;
    Serial.print(F("  "));
    afficherAdresse(a);
    Serial.print(F(" : "));
    if (a == ADRESSE_LCD || a == 0x27) Serial.println(F("ecran LCD"));
    else if (a == ADRESSE_NICHE) Serial.println(F("SHT31 de la niche (AD non connectee)"));
    else if (a == ADRESSE_VIDE) Serial.println(F("SHT31 du vide technique (AD sur VIN)"));
    else Serial.println(F("composant inconnu"));
  }

  bool niche = repond(ADRESSE_NICHE);
  bool vide = repond(ADRESSE_VIDE);
  if (nb == 0) {
    Serial.println(F("  Aucun composant : verifiez GND, SDA (A4) et SCL (A5)."));
  }
  if (!niche && !vide) {
    Serial.println(F("  -> Aucun SHT31 : verifiez leur alimentation (VIN sur 3.3V) et SDA/SCL."));
  } else if (niche && !vide) {
    Serial.println(F("  -> Pas de capteur en 0x45. Soit le second capteur n'est pas branche,"));
    Serial.println(F("     soit son AD n'est pas reliee a son VIN : il est alors lui aussi en 0x44"));
    Serial.println(F("     et les deux capteurs se brouillent (erreurs de lecture ci-dessous)."));
  } else if (!niche && vide) {
    Serial.println(F("  -> Pas de capteur en 0x44 : le capteur de la niche ne repond pas,"));
    Serial.println(F("     ou son AD est reliee a VIN par erreur (les deux seraient en 0x45)."));
  } else {
    Serial.println(F("  -> Les deux capteurs repondent a des adresses differentes : OK."));
  }
  if (!repond(ADRESSE_LCD) && !repond(0x27)) {
    Serial.println(F("  (pas d'ecran LCD : il est optionnel)"));
  }
  Serial.println();
}

// ------------------------------------------------------------
// Lecture d'un SHT31
// ------------------------------------------------------------
// CRC des SHT3x : polynôme 0x31, valeur initiale 0xFF (fiche technique Sensirion)
uint8_t crc8(const uint8_t* donnees, int n) {
  uint8_t crc = 0xFF;
  for (int i = 0; i < n; i++) {
    crc ^= donnees[i];
    for (int b = 0; b < 8; b++) {
      crc = (crc & 0x80) ? (crc << 1) ^ 0x31 : crc << 1;
    }
  }
  return crc;
}

// Mesure ponctuelle, haute répétabilité, sans étirement d'horloge (commande 0x2400).
// Renvoie nullptr si tout va bien, sinon la cause de l'échec.
const __FlashStringHelper* mesurer(uint8_t adresse, float& temp, float& hum) {
  Wire.beginTransmission(adresse);
  Wire.write(0x24);
  Wire.write(0x00);
  if (Wire.endTransmission() != 0) return F("ne repond pas");
  delay(20);                                  // 15 ms maximum d'après la fiche technique
  if (Wire.requestFrom(adresse, (uint8_t)6) != 6) return F("lecture incomplete");
  uint8_t d[6];
  for (int i = 0; i < 6; i++) d[i] = Wire.read();
  if (crc8(d, 2) != d[2] || crc8(d + 3, 2) != d[5]) return F("donnees abimees (CRC)");
  uint16_t brutT = ((uint16_t)d[0] << 8) | d[1];
  uint16_t brutH = ((uint16_t)d[3] << 8) | d[4];
  temp = -45.0 + 175.0 * brutT / 65535.0;
  hum = 100.0 * brutH / 65535.0;
  return nullptr;
}

void lireCapteur(Capteur& c, int ligneEcran) {
  float temp = 0, hum = 0;
  const __FlashStringHelper* erreur = mesurer(c.adresse, temp, hum);

  Serial.print(c.nom);
  Serial.print(F(" ("));
  afficherAdresse(c.adresse);
  Serial.print(F(") : "));
  if (erreur) {
    c.echecs++;
    Serial.print(F("ERREUR, "));
    Serial.print(erreur);
  } else {
    c.reussites++;
    Serial.print(temp, 1);
    Serial.print(F(" C  "));
    Serial.print(hum, 1);
    Serial.print(F(" %"));
  }
  Serial.print(F("   [erreurs : "));
  Serial.print(c.echecs);
  Serial.print(F(" / "));
  Serial.print(c.reussites + c.echecs);
  Serial.println(F("]"));

  if (!ecranPresent) return;
  lcd.setCursor(0, ligneEcran);
  lcd.print(c.lettre);
  lcd.print(' ');
  if (erreur) {
    lcd.print(F("erreur         "));
  } else {
    lcd.print(temp, 1);
    lcd.print(F("C "));
    lcd.print(hum, 1);
    lcd.print(F("%   "));
  }
}

// ------------------------------------------------------------
void setup() {
  Serial.begin(9600);
  Wire.begin();
  Wire.setWireTimeout(25000, true);           // un échange bloqué ne fige pas la carte
  ecranPresent = repond(ADRESSE_LCD);
  if (ecranPresent) {
    lcd.init();                               // relance Wire : vitesse et délai réglés après
    lcd.backlight();
    lcd.print(F("Test I2C..."));
  }
  Wire.setClock(50000);                       // même vitesse que le croquis de surveillance
  Wire.setWireTimeout(25000, true);

  Serial.println();
  Serial.println(F("PloufNAS - test du bus I2C (croquis de TEST, pas de surveillance)"));
  rechercherComposants();
  if (ecranPresent) lcd.clear();
}

void loop() {
  lireCapteur(capteurs[0], 0);
  lireCapteur(capteurs[1], 1);
  Serial.println();

  // Nouvelle recherche toutes les 30 s environ : un capteur rebranché est vu sans redémarrer
  if (++nbCycles % 15 == 0) rechercherComposants();
  delay(2000);
}
