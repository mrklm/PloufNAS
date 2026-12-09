#include <Wire.h>
#include <LiquidCrystal_I2C.h>
#include <SHT31.h>

// Protocole série (9600 bauds), toutes les 2 s :
//   DATA,<temp>,<hum>     capteur principal (niche) : mesure valide
//   ERR,<code>            capteur principal : lecture impossible (pas une mesure pour le NAS)
//   S2,<temp>,<hum>       second capteur (vide technique), facultatif
//   S2,ERR,<code>         second capteur : absent ou lecture impossible
// Les lignes S2 sont ignorées par les anciennes versions du script du NAS.
//
// Écran : capteur principal seul (T: / H:) tant que le second n'a jamais répondu,
// puis un capteur par ligne (N = niche, V = vide technique).

LiquidCrystal_I2C lcd(0x3F, 16, 2);
SHT31 sht31;                 // capteur principal : adresse 0x44 (AD non connectée)
SHT31 sht31Vide(0x45);       // second capteur : AD reliée à son VIN

bool capteurOK = false;
bool capteur2OK = false;
bool capteur2Vu = false;     // a déjà répondu depuis le démarrage : écran à deux lignes
unsigned long dernierEssai2 = 0;
const unsigned long DELAI_ESSAI_CAPTEUR2 = 30000UL;   // ms entre deux recherches du second capteur

// Un composant I2C (capteur ou LCD) peut rester bloqué au milieu d'un échange, par
// exemple après une coupure brève de l'USB au redémarrage du NAS : il maintient SDA
// à 0 et la carte attend indéfiniment. Ce blocage survit au reset de l'Arduino, car
// le capteur et le LCD restent alimentés ; seul un débranchement le levait.
// Remède : jusqu'à 9 impulsions sur SCL pour que le composant termine son octet et
// relâche SDA, puis une condition STOP.
void libererBusI2C() {
  pinMode(SDA, INPUT_PULLUP);
  pinMode(SCL, INPUT_PULLUP);
  delayMicroseconds(10);
  for (int i = 0; i < 9 && digitalRead(SDA) == LOW; i++) {
    pinMode(SCL, OUTPUT);
    digitalWrite(SCL, LOW);
    delayMicroseconds(10);
    pinMode(SCL, INPUT_PULLUP);
    delayMicroseconds(10);
  }
  // STOP : SDA passe de 0 à 1 pendant que SCL est à 1
  pinMode(SDA, OUTPUT);
  digitalWrite(SDA, LOW);
  delayMicroseconds(10);
  pinMode(SDA, INPUT_PULLUP);
  delayMicroseconds(10);
}

// (Re)démarre le bus I2C et le LCD. lcd.init() appelle Wire.begin(), qui remet
// l'horloge à 100 kHz : la vitesse et le délai maximal se règlent donc après.
void demarrerI2C() {
  libererBusI2C();
  lcd.init();
  lcd.backlight();
  Wire.setClock(50000); // 50kHz pour la stabilité avec les clones
  // Sans délai maximal (désactivé par défaut), un échange I2C bloqué fige la carte
  // pour toujours. Nécessite le cœur Arduino AVR 1.8.3 ou plus récent.
  Wire.setWireTimeout(25000, true);
}

bool initCapteur() {
  if (sht31.begin()) {
    Serial.println("SHT31 initialise avec succes.");
    return true;
  }
  Serial.println("ERR,init");
  return false;
}

void afficherLigne(uint8_t ligne, const char* texte16) {
  lcd.setCursor(0, ligne);
  lcd.print(texte16);
}

// Erreur du capteur principal (ligne2 : 16 caractères)
void afficherErreur(const char* ligne2) {
  if (capteur2Vu) {
    afficherLigne(0, "N erreur capteur");
    return;
  }
  lcd.setCursor(0, 0);
  lcd.print("Erreur capteur !");
  lcd.setCursor(0, 1);
  lcd.print(ligne2);
}

// Une ligne par capteur : « N 18.3C  62.1%  »
void afficherCompact(uint8_t ligne, char lettre, float temp, float hum) {
  lcd.setCursor(0, ligne);
  lcd.print(lettre);
  lcd.print(' ');
  lcd.print(temp, 1);
  lcd.print("C  ");
  lcd.print(hum, 1);
  lcd.print("%   ");    // efface la fin d'une valeur précédente plus longue
}

void lireCapteur2() {
  if (!capteur2OK) {
    if (millis() - dernierEssai2 < DELAI_ESSAI_CAPTEUR2) return;
    dernierEssai2 = millis();
    capteur2OK = sht31Vide.begin();
    if (!capteur2OK) {
      Serial.println("S2,ERR,init");
      if (capteur2Vu) afficherLigne(1, "V absent        ");
      return;
    }
  }

  if (!sht31Vide.read()) {
    Serial.print("S2,ERR,read,");
    Serial.println(sht31Vide.getError());
    if (capteur2Vu) afficherLigne(1, "V erreur lecture");
    if (!sht31Vide.isConnected()) {
      capteur2OK = false;
    }
    return;
  }

  float temp = sht31Vide.getTemperature();
  float hum = sht31Vide.getHumidity();
  if (isnan(temp) || isnan(hum)) {
    Serial.println("S2,ERR,nan");
    if (capteur2Vu) afficherLigne(1, "V erreur valeur ");
    return;
  }

  if (!capteur2Vu) {
    capteur2Vu = true;
    lcd.clear();      // passage à l'affichage sur deux lignes, une par capteur
  }
  afficherCompact(1, 'V', temp, hum);

  Serial.print("S2,");
  Serial.print(temp, 1);
  Serial.print(",");
  Serial.println(hum, 1);
}

void setup() {
  Serial.begin(9600);
  demarrerI2C();

  lcd.setCursor(0, 0);
  lcd.print("Init LCD OK !");
  delay(1000);

  lcd.clear();
  lcd.setCursor(0, 0);
  lcd.print("Init SHT31...");

  capteurOK = initCapteur();
  lcd.setCursor(0, 1);
  lcd.print(capteurOK ? "Capteur OK !    " : "Echec init SHT31");
  delay(1500);
  lcd.clear();

  // Second capteur facultatif : son absence ne change rien pour le premier
  capteur2OK = sht31Vide.begin();
  dernierEssai2 = millis();
  Serial.println(capteur2OK ? "S2 : second SHT31 (0x45) initialise." : "S2,ERR,init");
}


void lireCapteurPrincipal() {
  // Capteur absent au démarrage ou perdu : on retente l'initialisation.
  if (!capteurOK) {
    // Le bus est peut-être bloqué : on le libère avant de réessayer.
    Wire.end();
    demarrerI2C();      // relance aussi l'écran, qui s'efface
    capteurOK = initCapteur();
    if (!capteurOK) {
      afficherErreur("Init impossible ");
      return;
    }
    lcd.clear();
  }

  // read() renvoie false si la lecture I2C échoue ; dans ce cas
  // getTemperature()/getHumidity() renverraient l'ancienne valeur.
  if (!sht31.read()) {
    Serial.print("ERR,read,");
    Serial.println(sht31.getError());
    afficherErreur("Lecture echouee ");
    if (!sht31.isConnected()) {
      capteurOK = false;
    }
    return;
  }

  float temp = sht31.getTemperature();
  float hum = sht31.getHumidity();

  if (isnan(temp) || isnan(hum)) {
    Serial.println("ERR,nan");
    afficherErreur("Valeur invalide ");
    return;
  }

  if (capteur2Vu) {
    afficherCompact(0, 'N', temp, hum);
  } else {
    // Un seul capteur : affichage d'origine
    lcd.setCursor(0, 0);
    lcd.print("T: ");
    lcd.print(temp, 1);
    lcd.print(" C      ");

    lcd.setCursor(0, 1);
    lcd.print("H: ");
    lcd.print(hum, 1);
    lcd.print(" %      ");
  }

  Serial.print("DATA,");
  Serial.print(temp, 1);
  Serial.print(",");
  Serial.println(hum, 1);
}

void loop() {
  lireCapteurPrincipal();
  lireCapteur2();
  delay(2000);
}
