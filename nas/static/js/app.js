// PloufNAS — dashboard (chargé par static/index.html)

const THEMES = {
    "[Sombre] Midnight Garage": {"BG": "#151515", "PANEL": "#1F1F1F", "FG": "#EAEAEA", "ACCENT": "#FF9800"},
    "[Sombre] AIR-KLM Night flight": {"BG": "#0B1E2D", "PANEL": "#102A3D", "FG": "#EAF6FF", "ACCENT": "#00A1DE"},
    "[Sombre] Café Serré": {"BG": "#1B120C", "PANEL": "#2A1C14", "FG": "#F2E6D8", "ACCENT": "#C28E5C"},
    "[Sombre] Matrix Déjà Vu": {"BG": "#000A00", "PANEL": "#001F00", "FG": "#00FF66", "ACCENT": "#00FF00"},
    "[Sombre] Miami Vice 1987": {"BG": "#14002E", "PANEL": "#2B0057", "FG": "#FFF0FF", "ACCENT": "#00FFD5"},
    "[Sombre] Cyber Licorne": {"BG": "#1A0026", "PANEL": "#2E004F", "FG": "#F6E7FF", "ACCENT": "#FF2CF7"},
    "[Clair] AIR-KLM Day flight": {"BG": "#EAF6FF", "PANEL": "#D6EEF9", "FG": "#0B2A3F", "ACCENT": "#00A1DE"},
    "[Clair] Matin Brumeux": {"BG": "#E6E7E8", "PANEL": "#D4D7DB", "FG": "#1E1F22", "ACCENT": "#6B7C93"},
    "[Clair] Latte Vanille": {"BG": "#FAF6F1", "PANEL": "#EFE6DC", "FG": "#3D2E22", "ACCENT": "#D8B892"},
    "[Clair] Miellerie La Divette": {"BG": "#E6B65C", "PANEL": "#F5E6CC", "FG": "#50371A", "ACCENT": "#F2B705"},
    "[Pouêt] Chewing-gum Océan": {"BG": "#00A6C8", "PANEL": "#0083A1", "FG": "#082026", "ACCENT": "#FF4FD8"},
    "[Pouêt] Pamplemousse": {"BG": "#FF4A1C", "PANEL": "#E63B10", "FG": "#1A0B00", "ACCENT": "#00E5FF"},
    "[Pouêt] Raisin Toxique": {"BG": "#7A00FF", "PANEL": "#5B00C9", "FG": "#0F001A", "ACCENT": "#39FF14"},
    "[Pouêt] Citron qui pique": {"BG": "#FFF200", "PANEL": "#E6D800", "FG": "#1A1A00", "ACCENT": "#0066FF"},
    "[Pouêt] Barbie Apocalypse": {"BG": "#FF1493", "PANEL": "#004D40", "FG": "#E8FFF8", "ACCENT": "#FFEB3B"},
    "[Pouêt] Compagnie Créole": {"BG": "#8B3A1A", "PANEL": "#F2C94C", "FG": "#5A2E0C", "ACCENT": "#8B3A1A"}
};

let chart;
let tempColor = '#FF3B3B';
let humColor  = '#3B8BFF';
const COULEUR_PERIMEE = '#9E9E9E';   // courbes grisées quand les mesures n'arrivent plus
let mesuresAJour = true;
let horodatages = [];                // date complète de chaque point, pour l'infobulle
let motDePasse = null;          // gardé en mémoire le temps de la page uniquement
let seuils = { temp_max: 30, hum_max: 80 };
let nomsCapteurs = ['Niche', 'Vide technique'];   // remplacés par ceux du NAS
let avecCapteur2 = false;          // nombre de capteurs réglé à 2 sur le NAS ?
let configNAS = null;           // derniers réglages reçus du NAS (pour annuler les modifications)
let etatNAS = null;             // ces réglages tels que le formulaire les relit (pour comparer)
let motDePasseDefini = true;    // un mot de passe existe-t-il sur le NAS ?

// ============================================================
// PRÉFÉRENCES D'AFFICHAGE (propres à ce navigateur)
// ============================================================
const CLE_PREFS = 'ploufnas.prefs';

function lirePrefs() {
    try {
        return JSON.parse(localStorage.getItem(CLE_PREFS)) || {};
    } catch (e) {
        return {};
    }
}

function enregistrerPrefs() {
    const prefs = {
        mode: document.getElementById('modeSelector').value,
        tablette: document.getElementById('affichageTablette').checked,
        showDisks: document.getElementById('showDisks').checked,
        showCpu: document.getElementById('showCpu').checked,
        showAnalyse: document.getElementById('showAnalyse').checked,
        capteur2: document.getElementById('affichageCapteur2').value,
        periode: periode,
        themeAleatoire: document.getElementById('themeAleatoire').checked,
        theme: document.getElementById('themeSelector').value
    };
    ecrirePrefs(prefs);
}

function ecrirePrefs(prefs) {
    try {
        localStorage.setItem(CLE_PREFS, JSON.stringify(prefs));
    } catch (e) { /* navigation privée : préférences non conservées */ }
}

function appliquerPrefs() {
    const prefs = lirePrefs();
    if (prefs.mode) document.getElementById('modeSelector').value = prefs.mode;
    document.getElementById('affichageTablette').checked = prefs.tablette === true;
    if (typeof prefs.showDisks === 'boolean') document.getElementById('showDisks').checked = prefs.showDisks;
    if (typeof prefs.showCpu === 'boolean') document.getElementById('showCpu').checked = prefs.showCpu;
    if (typeof prefs.showAnalyse === 'boolean') document.getElementById('showAnalyse').checked = prefs.showAnalyse;
    if (['deux', 'stats', 'carte'].includes(prefs.capteur2)) {
        document.getElementById('affichageCapteur2').value = prefs.capteur2;
    }
    if (Object.hasOwn(PERIODES, prefs.periode)) choisirPeriode(prefs.periode);
    document.getElementById('themeAleatoire').checked = !!prefs.themeAleatoire;
    return prefs;
}

// ============================================================
// COULEURS
// ============================================================
function couleurTexte() {
    // Chart.js dessine sur un canvas : il ne comprend pas var(--fg).
    return getComputedStyle(document.documentElement).getPropertyValue('--fg').trim() || '#333';
}

function appliquerCouleursGraphique() {
    if (!chart) return;
    const fg = couleurTexte();
    // Second capteur (2 et 3) : mêmes couleurs, en pointillés
    chart.data.datasets.forEach((d, i) => {
        d.borderColor = mesuresAJour ? (i % 2 === 0 ? tempColor : humColor) : COULEUR_PERIMEE;
    });
    chart.options.plugins.legend.labels.color = fg;
    for (const axe of Object.values(chart.options.scales)) {
        axe.ticks.color = fg;
        if (axe.title) axe.title.color = fg;
    }
    chart.update();
}

function applyColors() {
    document.documentElement.style.setProperty('--temp-color', tempColor);
    document.documentElement.style.setProperty('--hum-color', humColor);
    appliquerCouleursGraphique();
}

// ============================================================
// THÈME
// ============================================================
function applyTheme(themeName) {
    const t = THEMES[themeName];
    if (!t) return;
    document.documentElement.style.setProperty('--bg', t.BG);
    document.documentElement.style.setProperty('--panel', t.PANEL);
    document.documentElement.style.setProperty('--fg', t.FG);
    document.documentElement.style.setProperty('--accent', t.ACCENT);
    appliquerCouleursGraphique();
}

// Le thème seul : les autres préférences attendent le bouton « Appliquer »
function memoriserTheme(theme) {
    ecrirePrefs({ ...lirePrefs(), theme });
}

function initThemes(prefs) {
    const selector = document.getElementById('themeSelector');
    const keys = Object.keys(THEMES);
    keys.forEach(k => {
        const opt = document.createElement('option');
        opt.value = k;
        opt.innerText = k;
        selector.appendChild(opt);
    });
    // Dernier thème utilisé ; au hasard à la première visite ou si l'option est cochée
    const theme = (!prefs.themeAleatoire && THEMES[prefs.theme])
        ? prefs.theme
        : keys[Math.floor(Math.random() * keys.length)];
    selector.value = theme;
    applyTheme(theme);
    memoriserTheme(theme);
    selector.addEventListener('change', (e) => {
        applyTheme(e.target.value);
        memoriserTheme(e.target.value);
    });
    document.getElementById('modeSelector').addEventListener('change', updateModeUI);
    document.getElementById('affichageTablette').addEventListener('change', updateModeUI);
}

// ============================================================
// COLOR PICKERS
// ============================================================
function initColorPickers() {
    const paires = [
        ['tempColor', 'tempColorText', v => { tempColor = v; }],
        ['humColor', 'humColorText', v => { humColor = v; }]
    ];
    for (const [idPicker, idTexte, affecter] of paires) {
        const picker = document.getElementById(idPicker);
        const texte = document.getElementById(idTexte);
        picker.addEventListener('input', (e) => {
            texte.value = e.target.value.toUpperCase();
            affecter(e.target.value);
            applyColors();
        });
        texte.addEventListener('change', (e) => {
            const val = e.target.value;
            if (/^#[0-9A-Fa-f]{6}$/.test(val)) {
                picker.value = val;
                affecter(val);
                applyColors();
            }
        });
    }
}

// ============================================================
// MODALE
// ============================================================
function afficherMessage(texte, type, id = 'settingsMessage') {
    const zone = document.getElementById(id);
    zone.textContent = texte || '';
    zone.className = 'message' + (type ? ' ' + type : '');
}

function openSettings() {
    afficherMessage('');
    document.getElementById('settingsModal').classList.add('active');
    updateModeUI();
    majEtatEnregistrement();
}

function closeSettings() {
    // Modifications des réglages du NAS non enregistrées : on revient aux valeurs du NAS
    if (configNAS && reglagesNASModifies()) remplirFormulaire(configNAS);
    document.getElementById('settingsModal').classList.remove('active');
}

function openHelp() {
    document.getElementById('helpModal').classList.add('active');
}

function closeHelp() {
    document.getElementById('helpModal').classList.remove('active');
}

// Seuils, alertes, couleurs ou début d'analyse différents de ceux enregistrés sur le NAS ?
function reglagesNASModifies() {
    // Réglages du NAS non chargés (NAS injoignable) : seul l'affichage peut être modifié
    if (etatNAS === null) return false;
    return JSON.stringify(lireReglagesFormulaire()) !== etatNAS;
}

// Bouton « Appliquer » : bloqué tant qu'un réglage du NAS est modifié sans mot de passe
function majEtatEnregistrement() {
    const modifie = reglagesNASModifies();
    const saisi = document.getElementById('settingsPassword').value !== '';
    const connu = saisi || !!motDePasse;
    const bouton = document.getElementById('applySettings');
    const manquant = modifie && motDePasseDefini && !connu;

    bouton.disabled = modifie && (!motDePasseDefini || !connu);
    bouton.textContent = modifie ? 'Enregistrer sur le NAS' : 'Appliquer';
    document.getElementById('passwordRow').classList.toggle('requis', manquant);

    let aide;
    if (etatNAS === null) {
        aide = 'Réglages du NAS non chargés (NAS injoignable) : seul l\'affichage peut être modifié.';
    } else if (!motDePasseDefini) {
        aide = 'Aucun mot de passe défini sur le NAS : les sections « Capteurs et alertes » et '
             + '« Mesures » ne peuvent pas être modifiées. Sur le NAS : sudo python3 config.py --mot-de-passe';
    } else if (manquant) {
        aide = 'Mot de passe obligatoire pour enregistrer ces modifications sur le NAS.';
    } else if (modifie && !saisi) {
        aide = 'Mot de passe déjà saisi sur cette page.';
    } else {
        aide = 'Nécessaire pour enregistrer les sections « Capteurs et alertes » et « Mesures » '
             + '(réglages du NAS).';
    }
    document.getElementById('passwordHint').textContent = aide;
}

async function applySettings() {
    // Date incomplète : le navigateur la rend comme vide, ce qui effacerait le réglage
    if (!document.getElementById('debutAnalyse').checkValidity()) {
        afficherMessage('Début de l\'analyse : date incomplète ou invalide.', 'erreur');
        return;
    }
    // Affichage : appliqué tout de suite, dans ce navigateur uniquement.
    updateModeUI();
    tempColor = document.getElementById('tempColor').value;
    humColor  = document.getElementById('humColor').value;
    applyColors();
    enregistrerPrefs();

    // Réglages du NAS inchangés : rien à enregistrer
    if (!reglagesNASModifies()) {
        closeSettings();
        return;
    }

    // Réglages partagés (seuils, alertes, couleurs, analyse) : enregistrés sur le NAS, mot de passe obligatoire
    const champ = document.getElementById('settingsPassword');
    if (champ.value) motDePasse = champ.value;
    if (!motDePasse || !motDePasseDefini) {
        majEtatEnregistrement();
        champ.focus();
        return;
    }
    const bouton = document.getElementById('applySettings');
    bouton.disabled = true;
    const resultat = await saveConfig();
    if (resultat.ok) {
        champ.value = '';
        closeSettings();
    } else {
        if (resultat.code === 401) {
            motDePasse = null;
            champ.value = '';
        }
        afficherMessage(resultat.message, 'erreur');
    }
    majEtatEnregistrement();
}

function updateModeUI() {
    const mode = document.getElementById('modeSelector').value;
    const fullOptions = document.getElementById('fullModeOptions');
    const tablette = document.getElementById('affichageTablette').checked;
    if (tablette !== document.body.classList.contains('tablette')) {
        document.body.classList.toggle('tablette', tablette);
        appliquerTailleGraphique();
    }

    if (mode === 'basic') {
        document.body.classList.remove('mode-full');
        fullOptions.querySelectorAll('input').forEach(i => i.disabled = true);
        fullOptions.querySelectorAll('.checkbox').forEach(c => c.classList.add('disabled'));
        document.getElementById('bottomRow').style.display = 'none';
    } else {
        document.body.classList.add('mode-full');
        fullOptions.querySelectorAll('input').forEach(i => {
            if (i.id !== 'showGpu') i.disabled = false;
        });
        fullOptions.querySelectorAll('.checkbox').forEach(c => {
            if (c.id !== 'showGpuContainer') c.classList.remove('disabled');
        });
        document.getElementById('bottomRow').style.display = 'grid';

        // Analyse
        document.body.classList.toggle('sans-analyse', !document.getElementById('showAnalyse').checked);

        // Disques
        document.getElementById('disksBlock').style.display =
            document.getElementById('showDisks').checked ? 'flex' : 'none';

        // CPU
        document.getElementById('cpuBlock').style.display =
            document.getElementById('showCpu').checked ? 'block' : 'none';

        // GPU (uniquement si coché)
        document.getElementById('gpuBlock').style.display =
            document.getElementById('showGpu').checked ? 'block' : 'none';
    }
    majAffichageCapteur2();
}

// Second capteur : dans les statistiques (A), dans sa carte (C), ou les deux
function choixCapteur2() {
    const choix = document.getElementById('affichageCapteur2').value;
    const present = !!(analyse && analyse.capteur2);
    return { stats: present && choix !== 'carte', carte: present && choix !== 'stats' };
}

function majAffichageCapteur2() {
    const analyseVisible = document.getElementById('showAnalyse').checked;
    document.body.classList.toggle('avec-carte2', analyseVisible && choixCapteur2().carte);
    if (analyse) {
        renderStats();
        renderCapteur2();
    }
    afficherVue(vueCourante);     // la carte du second capteur peut apparaître ou disparaître
}

// ============================================================
// GLISSEMENT (écran tactile, mode complet)
// ============================================================
// À l'ouverture : la page normale (vue d'ensemble). Un glissement à gauche ou à droite
// montre les fenêtres une par une, en plein écran, en boucle. Souris : rien ne change.
// Écran tactile : déclaré par le navigateur, ou constaté au premier toucher (certaines
// tablettes se déclarent « souris » : mode « version ordinateur », clavier, stylet…)
const ecranTactile = window.matchMedia('(any-pointer: coarse)');
let toucherConstate = false;
let vueCourante = 0;            // 0 : vue d'ensemble

function glissementActif() {
    return (toucherConstate || ecranTactile.matches || navigator.maxTouchPoints > 0)
        && document.body.classList.contains('mode-full');
}

function estAffiche(el) {
    return !!el && getComputedStyle(el).display !== 'none';
}

// À calculer hors de toute fenêtre agrandie (elle masque une partie des cartes)
function vuesDisponibles() {
    const vues = [{ nom: 'Vue d\'ensemble', el: null }];
    vues.push({ nom: 'Graphique', el: document.querySelector('.ambiance') });
    const [stats, evenements] = document.querySelectorAll('.top-row > .carte');
    if (estAffiche(stats)) vues.push({ nom: 'Statistiques', el: stats });
    if (estAffiche(evenements)) vues.push({ nom: 'Événements récents', el: evenements });
    const carte2 = document.getElementById('carteCapteur2');
    if (estAffiche(carte2)) vues.push({ nom: nomsCapteurs[1], el: carte2 });
    // Disques et CPU/GPU regroupés dans une seule fenêtre
    if (['disksBlock', 'cpuBlock', 'gpuBlock'].some(id => estAffiche(document.getElementById(id)))) {
        vues.push({ nom: 'Disques et CPU', el: document.getElementById('bottomRow'), groupe: true });
    }
    return vues;
}

function afficherVue(i) {
    const body = document.body;
    body.classList.remove('vue-seule');
    document.querySelectorAll('.vue-active').forEach(e => e.classList.remove('vue-active', 'vue-groupe'));
    const vues = glissementActif() ? vuesDisponibles() : [];
    vueCourante = vues.length ? ((i % vues.length) + vues.length) % vues.length : 0;
    const vue = vues[vueCourante];
    if (vue && vue.el) {
        window.scrollTo(0, 0);
        body.scrollTop = 0;             // affichage tablette : c'est le body qui défile
        const entete = document.querySelector('.header').getBoundingClientRect();
        body.style.setProperty('--haut-vue', Math.round(entete.bottom + 8) + 'px');
        body.classList.add('vue-seule');
        vue.el.classList.add('vue-active');
        if (vue.groupe) vue.el.classList.add('vue-groupe');
    }
    majPastilles(vues);
    // Glissements horizontaux pour la page, pas pour le navigateur (retour arrière…)
    body.classList.toggle('glissement', vues.length > 1);
}

function majPastilles(vues) {
    const nav = document.getElementById('pastilles');
    nav.hidden = vues.length < 2;
    nav.replaceChildren(...vues.map((v, i) => {
        const b = creer('button');
        b.type = 'button';
        b.setAttribute('aria-label', v.nom);
        b.title = v.nom;
        if (i === vueCourante) b.setAttribute('aria-current', 'true');
        b.addEventListener('click', () => afficherVue(i));
        return b;
    }));
}

let debutGlissement = null;
document.addEventListener('touchstart', (e) => {
    if (!toucherConstate) {
        toucherConstate = true;
        afficherVue(vueCourante);       // fait apparaître les pastilles
    }
    const t = e.touches[0];
    // Pas de glissement dans les fenêtres Paramètres et Aide, ni dans un champ
    debutGlissement = (e.touches.length === 1 && glissementActif()
        && !e.target.closest('.modal-overlay, input, select, textarea'))
        ? { x: t.clientX, y: t.clientY, temps: Date.now(), finX: t.clientX, finY: t.clientY } : null;
}, { passive: true });
document.addEventListener('touchmove', (e) => {
    if (!debutGlissement) return;
    debutGlissement.finX = e.touches[0].clientX;
    debutGlissement.finY = e.touches[0].clientY;
}, { passive: true });
// Certains navigateurs interrompent le toucher (touchcancel) au lieu de le terminer :
// la dernière position connue suffit
['touchend', 'touchcancel'].forEach(type => document.addEventListener(type, (e) => {
    if (!debutGlissement) return;
    const t = type === 'touchend' && e.changedTouches[0];
    if (t) {
        debutGlissement.finX = t.clientX;
        debutGlissement.finY = t.clientY;
    }
    const dx = debutGlissement.finX - debutGlissement.x;
    const dy = debutGlissement.finY - debutGlissement.y;
    const rapide = Date.now() - debutGlissement.temps < 800;
    debutGlissement = null;
    // Geste nettement horizontal : vers la gauche, fenêtre suivante
    if (rapide && Math.abs(dx) > 60 && Math.abs(dx) > 1.5 * Math.abs(dy)) {
        afficherVue(vueCourante + (dx < 0 ? 1 : -1));
    }
}, { passive: true }));
// Navigateurs anciens : addListener au lieu de addEventListener
(ecranTactile.addEventListener ? ecranTactile.addEventListener.bind(ecranTactile, 'change')
                               : ecranTactile.addListener.bind(ecranTactile))(() => afficherVue(0));
window.addEventListener('resize', () => { if (vueCourante) afficherVue(vueCourante); });

// ============================================================
// CONFIG PARTAGÉE (config.json sur le NAS)
// ============================================================
function lireReglagesFormulaire() {
    const nombre = id => parseFloat(document.getElementById(id).value);
    const entier = id => parseInt(document.getElementById(id).value, 10);
    const coche = id => document.getElementById(id).checked;
    return {
        seuils: {
            temp_max: nombre('seuilTemp'),
            hum_max: nombre('seuilHum'),
            ecart_eau_max: nombre('ecartEau')
        },
        alertes_systeme: {
            cpu:   { enabled: coche('alertCpu'),   threshold: entier('alertCpuThreshold') },
            disks: { enabled: coche('alertDisks'), threshold: entier('alertDisksThreshold') },
            smart: { enabled: coche('alertSmart') },
            absent: { enabled: coche('alertAbsent') },
            gpu:   { enabled: coche('alertGpu'),   threshold: entier('alertGpuThreshold') }
        },
        // Le sélecteur de couleur renvoie des minuscules, le NAS des majuscules
        couleurs: { temperature: tempColor.toUpperCase(), humidity: humColor.toUpperCase() },
        analyse: { debut: document.getElementById('debutAnalyse').value },
        capteurs: { nombre: entier('nombreCapteurs') }
    };
}

// Réglages propres au second capteur : visibles seulement avec 2 capteurs
function majFormulaireCapteurs() {
    const deux = document.getElementById('nombreCapteurs').value === '2';
    for (const id of ['ligneEcartEau', 'aideEcartEau', 'reglageAffichageCapteur2']) {
        document.getElementById(id).hidden = !deux;
    }
}

function remplirFormulaire(data) {
    if (data.seuils) {
        seuils = data.seuils;
        document.getElementById('seuilTemp').value = data.seuils.temp_max;
        document.getElementById('seuilHum').value = data.seuils.hum_max;
        document.getElementById('ecartEau').value = data.seuils.ecart_eau_max;
    }
    if (data.nom_capteur1 && data.nom_capteur2) {
        nomsCapteurs = [data.nom_capteur1, data.nom_capteur2];
        document.getElementById('nomCapteur1').textContent = nomsCapteurs[0];
        document.getElementById('nomCapteur2').textContent = nomsCapteurs[1];
        document.getElementById('labelEcartEau').textContent =
            `Arrivée d'eau, ${nomsCapteurs[1].toLowerCase()} :`;
        document.getElementById('titreCapteur2').textContent = nomsCapteurs[1];
        document.getElementById('titreReglageCapteur2').textContent =
            `Second capteur (${nomsCapteurs[1].toLowerCase()})`;
    }
    const a = data.alertes_systeme || {};
    alertesSysteme = a;
    if (a.cpu) {
        document.getElementById('alertCpu').checked = a.cpu.enabled;
        document.getElementById('alertCpuThreshold').value = a.cpu.threshold;
    }
    if (a.disks) {
        document.getElementById('alertDisks').checked = a.disks.enabled;
        document.getElementById('alertDisksThreshold').value = a.disks.threshold;
    }
    if (a.smart) document.getElementById('alertSmart').checked = a.smart.enabled;
    if (a.absent) document.getElementById('alertAbsent').checked = a.absent.enabled;
    if (a.gpu) {
        document.getElementById('alertGpu').checked = a.gpu.enabled;
        document.getElementById('alertGpuThreshold').value = a.gpu.threshold;
    }
    if (data.couleurs) {
        tempColor = data.couleurs.temperature || tempColor;
        humColor  = data.couleurs.humidity    || humColor;
        document.getElementById('tempColor').value = tempColor;
        document.getElementById('tempColorText').value = tempColor.toUpperCase();
        document.getElementById('humColor').value = humColor;
        document.getElementById('humColorText').value = humColor.toUpperCase();
    }
    if (data.analyse) document.getElementById('debutAnalyse').value = data.analyse.debut;
    if (data.capteurs) document.getElementById('nombreCapteurs').value = String(data.capteurs.nombre);
    majFormulaireCapteurs();
    if (typeof data.mot_de_passe_defini === 'boolean') motDePasseDefini = data.mot_de_passe_defini;
    applyColors();
    // Référence pour savoir si l'utilisateur a modifié les réglages du NAS
    if (data.seuils && data.alertes_systeme && data.couleurs) {
        configNAS = data;
        etatNAS = JSON.stringify(lireReglagesFormulaire());
    }
    majEtatEnregistrement();
}

async function saveConfig() {
    try {
        const res = await fetch('/api/config', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Authorization': 'Basic ' + btoa(unescape(encodeURIComponent(':' + motDePasse)))
            },
            body: JSON.stringify(lireReglagesFormulaire())
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
            return { ok: false, code: res.status, message: data.message || ('Erreur ' + res.status) };
        }
        remplirFormulaire(data);
        updateData();      // nombre de capteurs
        updateSysteme();   // recolore les valeurs selon les nouveaux seuils
        updateAnalyse();   // seuils et début de l'analyse
        updateCourbe();
        return { ok: true };
    } catch (e) {
        return { ok: false, code: 0, message: 'Le NAS est injoignable.' };
    }
}

async function loadConfig() {
    try {
        const res = await fetch('/api/config');
        const data = await res.json();
        if (!res.ok) {
            console.error('Erreur chargement :', data.message);
            return;
        }
        if (data.version) document.getElementById('version').textContent = 'v' + data.version;
        remplirFormulaire(data);
    } catch (e) { console.error('Erreur chargement :', e); }
}

// ============================================================
// MATÉRIEL (relevé écrit par le service de surveillance)
// ============================================================
let alertesSysteme = {};     // réglages d'alertes, pour colorer les valeurs en dépassement

function formaterTaille(octets) {
    if (!octets) return '?';
    const to = octets / 1e12;
    return to >= 1 ? to.toFixed(1).replace('.0', '') + ' To' : Math.round(octets / 1e9) + ' Go';
}

function formaterAge(secondes) {
    if (secondes < 90) return "à l'instant";
    if (secondes < 3600) return 'il y a ' + Math.round(secondes / 60) + ' min';
    return 'il y a ' + Math.round(secondes / 3600) + ' h';
}

function creer(balise, classe, texte) {
    const el = document.createElement(balise);
    if (classe) el.className = classe;
    if (texte !== undefined) el.textContent = texte;   // textContent : jamais de HTML injecté
    return el;
}

function renderDisks(releve) {
    const container = document.getElementById('disksBlock');
    container.replaceChildren();
    if (!releve.disponible) {
        container.appendChild(creer('div', 'indisponible',
            'Relevé matériel indisponible : le service de surveillance est-il démarré ?'));
        return;
    }
    const r = alertesSysteme.disks || {};
    const ancien = releve.age > 15 * 60;
    (releve.disques || []).forEach(d => {
        let badge, etatSmart;
        if (d.smart_ok === true) etatSmart = '✅ Sain';
        else if (d.smart_ok === false) etatSmart = '⚠️ Dégradé : ' + (d.problemes || []).join(', ');
        else etatSmart = 'inconnu';

        if (d.etat === 'absent') badge = '⚠️ absent';
        else if (d.etat === 'veille') badge = d.temp != null ? '💤 ' + d.temp + ' °C' : '💤 veille';
        else if (d.temp != null) badge = d.temp + ' °C';
        else badge = '-- °C';

        const lignes = [
            'Modèle : ' + (d.modele || '?'),
            'N° série : ' + (d.serie || '?'),
            'Capacité : ' + formaterTaille(d.taille),
            'Type : ' + d.type + (d.connexion ? ' (' + d.connexion.toUpperCase() + ')' : ''),
            'État SMART : ' + etatSmart,
            'Température : ' + (d.temp != null ? d.temp + ' °C' : 'inconnue'),
            'Emplacement : /dev/' + d.nom
        ];
        if (d.heures != null) lignes.push('Fonctionnement : ' + d.heures.toLocaleString('fr-FR') + ' h');
        if (d.etat === 'veille') lignes.push('En veille : dernière valeur connue, le disque n\'est pas réveillé');
        if (d.etat === 'indisponible') lignes.push('Lecture impossible' + (d.message ? ' : ' + d.message : ''));
        if (d.etat === 'absent') lignes.push('⚠️ Disque introuvable depuis ' +
            new Date(d.absent_depuis * 1000).toLocaleString('fr-FR') + ' (dernières valeurs connues)');
        if (ancien) lignes.push('⚠️ Relevé ' + formaterAge(releve.age));

        const enAlerte = d.smart_ok === false || d.etat === 'absent' || (d.echecs || 0) >= 2
            || (r.enabled && d.temp != null && d.etat === 'actif' && d.temp > r.threshold);
        const div = creer('div', 'disk' + (d.etat !== 'actif' || ancien ? ' inactif' : ''));
        div.title = lignes.join('\n');
        const img = creer('img');
        img.src = 'static/img/DD.png';
        img.alt = d.nom;
        img.onerror = () => { img.style.display = 'none'; };
        div.append(img, creer('div', 'name', d.type + ' ' + d.nom),
                   creer('div', 'temp' + (enAlerte ? ' alerte' : ''), badge));
        container.appendChild(div);
    });
}

function renderSystem(releve) {
    const bloc = document.getElementById('cpuBlock');
    const temp = document.getElementById('cpuTemp');
    const cpu = releve.disponible ? (releve.cpu || {}) : {};
    temp.textContent = cpu.temp != null ? cpu.temp + ' °C' : '-- °C';
    const r = alertesSysteme.cpu || {};
    temp.classList.toggle('alerte', !!(r.enabled && cpu.temp != null && cpu.temp > r.threshold));
    bloc.title = releve.disponible ? [
        'Modèle : ' + (cpu.modele || '?'),
        'Threads : ' + (cpu.threads || '?'),
        'Fréquence : ' + (cpu.frequence_mhz ? (cpu.frequence_mhz / 1000).toFixed(2) + ' GHz' : '?'),
        'Température : ' + (cpu.temp != null ? cpu.temp + ' °C' : 'inconnue'),
        'Charge : ' + (cpu.charge != null ? cpu.charge + ' %' : '?'),
        'Relevé : ' + formaterAge(releve.age)
    ].join('\n') : 'Relevé matériel indisponible';

    document.getElementById('gpuTemp').textContent = '-- °C';
    document.getElementById('gpuBlock').classList.add('disabled');
    document.getElementById('gpuBlock').title = 'Aucun GPU compatible détecté';
}

async function updateSysteme() {
    let releve = { disponible: false };
    try {
        const res = await fetch('/api/systeme');
        releve = await res.json();
    } catch (e) { console.error('Erreur relevé matériel :', e); }
    renderDisks(releve);
    renderSystem(releve);
}

// ============================================================
// GRAPHIQUE
// ============================================================
// "2026-11-27 14:16:05" → "27/11/2026 14:16:05" (heure du NAS, sans conversion)
function formaterHorodatage(t, separateur = ' ') {
    const [date, heure] = t.split(' ');
    const [a, m, j] = date.split('-');
    return `${j}/${m}/${a}${separateur}${heure}`;
}

function formaterDuree(s) {
    if (s < 3600) return Math.max(1, Math.floor(s / 60)) + ' min';
    if (s < 86400) return Math.floor(s / 3600) + ' h';
    const n = Math.floor(s / 86400);
    return n + (n > 1 ? ' jours' : ' jour');
}

function afficherEtatMesures(etat) {
    const message = document.getElementById('etatMesures');
    const ancienEtat = mesuresAJour;
    mesuresAJour = etat.a_jour;
    document.querySelector('.ambiance').classList.toggle('mesures-perimees', !mesuresAJour);
    if (mesuresAJour) {
        message.hidden = true;
    } else {
        const mesures = etat.mesures;
        if (mesures.length === 0) {
            message.textContent = 'Aucune mesure reçue pour le moment.';
        } else if (etat.age == null) {
            message.textContent = 'Aucune mesure récente reçue.';
        } else {
            const t = mesures[mesures.length - 1].time;
            const depuis = etat.meme_jour ? t.split(' ')[1] : 'le ' + formaterHorodatage(t, ' à ');
            message.textContent = `Aucune mesure reçue depuis ${depuis} (il y a ${formaterDuree(etat.age)})`;
        }
        message.hidden = false;
    }
    if (ancienEtat !== mesuresAJour) appliquerCouleursGraphique();
}

function formaterNombre(v) {
    return v.toLocaleString('fr-FR', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
}

// "30min" : dernières mesures brutes ; "24h" et "7j" : moyennes calculées par le NAS
const PERIODES = {
    '30min': { nom: '30 min', etiquette: t => t.split(' ')[1], precision: '' },
    '24h':   { nom: '24 h', etiquette: t => t.slice(11, 16), precision: ' (moyenne sur 10 min)' },
    '7j':    { nom: '7 jours', etiquette: t => `${t.slice(8, 10)}/${t.slice(5, 7)} ${t.slice(11, 13)} h`,
               precision: ' (moyenne sur 1 h)' }
};
let periode = '30min';
let periodeAffichee = null;
let analyse = null;                  // dernière analyse reçue du NAS

function choisirPeriode(p) {
    periode = p;
    document.querySelectorAll('#periodes button').forEach(b => {
        b.setAttribute('aria-pressed', String(b.dataset.periode === p));
    });
    if (analyse) {                   // les statistiques suivent la période du graphique
        renderStats();
        renderCapteur2();
    }
}

// Second capteur : affiché si le nombre de capteurs réglé est 2 (null sinon),
// grisé s'il n'envoie rien
function afficherCapteur2(etat2) {
    avecCapteur2 = !!etat2;
    document.getElementById('valeurs2').hidden = !avecCapteur2;
    document.getElementById('nomCapteur1').hidden = !avecCapteur2;
    if (!avecCapteur2) return;
    const mesures = etat2.mesures || [];
    const last = mesures[mesures.length - 1];
    document.getElementById('temp2').innerText = (last ? formaterNombre(last.temp) : '--') + ' °C';
    document.getElementById('hum2').innerText = (last ? formaterNombre(last.hum) : '--') + ' %';
    document.getElementById('valeurs2').classList.toggle('perime', !etat2.a_jour);
}

async function updateData() {
    const res = await fetch('/api');
    const etat = await res.json();
    const data = etat.mesures;
    afficherEtatMesures(etat);
    afficherCapteur2(etat.capteur2);
    if (data.length === 0) return;
    const last = data[data.length - 1];
    document.getElementById('temp').innerText = formaterNombre(last.temp) + ' °C';
    document.getElementById('hum').innerText = formaterNombre(last.hum) + ' %';
    if (periode === '30min') {
        // Les deux capteurs sont enregistrés avec le même horodatage
        const parHeure = new Map(((etat.capteur2 && etat.capteur2.mesures) || []).map(m => [m.time, m]));
        dessinerCourbes(data.map(d => {
            const m2 = parHeure.get(d.time);
            return Object.assign({}, d, { temp2: m2 ? m2.temp : null, hum2: m2 ? m2.hum : null });
        }));
    }
}

async function updateCourbe() {
    if (periode === '30min') return;      // tracée par updateData
    const demandee = periode;
    let points = [];
    try {
        const res = await fetch('/api/courbe/' + demandee);
        if (!res.ok) throw new Error('Erreur ' + res.status);
        points = await res.json();
    } catch (e) {
        console.error('Erreur courbes :', e);
        if (periodeAffichee === demandee) return;   // on garde les courbes déjà affichées
    }
    if (demandee === periode) dessinerCourbes(points);   // sinon, période changée entre-temps
}

function dessinerCourbes(data) {
    periodeAffichee = periode;
    const { etiquette, precision } = PERIODES[periode];
    horodatages = data.map(d => formaterHorodatage(d.time) + precision);
    tempsCourbe = data.map(d => d.time);
    const labels = data.map(d => etiquette(d.time));
    const series = ['temp', 'hum', 'temp2', 'hum2'].map(cle => data.map(d => d[cle] ?? null));
    const rayon = periode === '30min' ? 2 : 1;

    if (chart) {
        chart.data.labels = labels;
        chart.data.datasets.forEach((d, i) => {
            d.data = series[i];
            d.pointRadius = rayon;
        });
        nommerCourbes();
        chart.update();
    } else {
        const fg = couleurTexte();
        let ctx = document.getElementById('myChart').getContext('2d');
        chart = new Chart(ctx, {
            type: 'line',
            data: {
                labels: labels,
                datasets: [0, 1, 2, 3].map(i => ({
                    data: series[i],
                    borderColor: mesuresAJour ? (i % 2 === 0 ? tempColor : humColor) : COULEUR_PERIMEE,
                    backgroundColor: 'rgba(0,0,0,0)',
                    borderDash: i >= 2 ? [6, 4] : [],     // second capteur en pointillés
                    yAxisID: i % 2 === 0 ? 'y' : 'y1',
                    tension: 0.3, pointRadius: rayon
                }))
            },
            plugins: [zonesOuvertures],
            options: {
                responsive: true,
                maintainAspectRatio: false,
                interaction: { mode: 'index', intersect: false },
                plugins: {
                    // Courbes sans aucun point (pas de second capteur) : absentes de la légende
                    legend: { labels: { color: fg, boxWidth: 15, font: { size: 11 },
                        filter: (item, d) => d.datasets[item.datasetIndex].data.some(v => v != null) } },
                    tooltip: { callbacks: {
                        title: items => items.length ? horodatages[items[0].dataIndex] : ''
                    } }
                },
                scales: {
                    y:  { type: 'linear', display: true, position: 'left',  suggestedMin: 15, suggestedMax: 35,
                          title: { display: true, text: 'Temp (°C)', color: fg, font: { size: 10 } },
                          ticks: { color: fg, font: { size: 10 } } },
                    y1: { type: 'linear', display: true, position: 'right', suggestedMin: 20, suggestedMax: 80,
                          title: { display: true, text: 'Hum (%)', color: fg, font: { size: 10 } },
                          grid: { drawOnChartArea: false },
                          ticks: { color: fg, font: { size: 10 } } },
                    x:  { ticks: { color: fg, maxRotation: 45, font: { size: 9 } } }
                }
            }
        });
        nommerCourbes();
        appliquerTailleGraphique();
        chart.update();
    }
}

// Textes du graphique (dessinés sur un canvas, ils ne suivent pas le CSS) : à la taille
// de la page, agrandie en affichage tablette
function appliquerTailleGraphique() {
    if (!chart) return;
    const k = parseFloat(getComputedStyle(document.body).fontSize) / 13;
    const o = chart.options;
    o.plugins.legend.labels.font.size = Math.round(11 * k);
    o.plugins.legend.labels.boxWidth = Math.round(15 * k);
    for (const axe of [o.scales.y, o.scales.y1]) {
        axe.title.font.size = Math.round(10 * k);
        axe.ticks.font.size = Math.round(10 * k);
    }
    o.scales.x.ticks.font.size = Math.round(9 * k);
    chart.update('none');
}
// Tablette : la taille des textes suit la largeur de l'écran (rotation)
window.addEventListener('resize', () => {
    if (document.body.classList.contains('tablette')) appliquerTailleGraphique();
});

// Ouvertures de porte : zone grisée derrière les courbes, de la couleur du texte du thème.
// Un point couvre de son heure jusqu'au point suivant (moyennes de 10 min ou d'une heure).
let tempsCourbe = [];
const zonesOuvertures = {
    id: 'zonesOuvertures',
    beforeDatasetsDraw(c) {
        const liste = (analyse && analyse.ouvertures) || [];
        if (!liste.length || tempsCourbe.length < 2) return;
        const x = c.scales.x, zone = c.chartArea, n = tempsCourbe.length;
        const dedans = tempsCourbe.map((t, i) => liste.some(o =>
            (o.fin === null || t <= o.fin) && (i === n - 1 || tempsCourbe[i + 1] > o.debut)));
        const bord = i => i < 0 ? zone.left : i >= n ? zone.right
            : x.getPixelForValue(i);
        const ctx = c.ctx;
        ctx.save();
        ctx.fillStyle = couleurTexte();
        ctx.globalAlpha = 0.12;
        for (let i = 0; i < n; i++) {
            if (!dedans[i]) continue;
            let j = i;
            while (j + 1 < n && dedans[j + 1]) j++;
            const g = Math.max(zone.left, (bord(i - 1) + bord(i)) / 2);
            const d = Math.min(zone.right, (bord(j) + bord(j + 1)) / 2);
            ctx.fillRect(g, zone.top, d - g, zone.bottom - zone.top);
            i = j;
        }
        ctx.restore();
    }
};

// Noms de la légende : celui du capteur n'apparaît que s'il y en a deux
function nommerCourbes() {
    const deux = chart.data.datasets[2].data.some(v => v != null)
              || chart.data.datasets[3].data.some(v => v != null);
    chart.data.datasets.forEach((d, i) => {
        const nom = deux ? ' ' + nomsCapteurs[i < 2 ? 0 : 1].toLowerCase() : '';
        d.label = (i % 2 === 0 ? 'Température' : 'Humidité') + nom + (i % 2 === 0 ? ' (°C)' : ' (%)');
    });
}

// ============================================================
// ANALYSE (calculée par le NAS à partir du CSV)
// ============================================================
function formaterDureePrecise(s) {      // \u00a0 : espace insécable
    const min = Math.max(1, Math.round(s / 60));
    if (min < 60) return min + '\u00a0min';
    const h = Math.floor(min / 60);
    if (h < 24) return h + '\u00a0h' + (min % 60 ? '\u00a0' + String(min % 60).padStart(2, '0') : '');
    return Math.floor(h / 24) + '\u00a0j' + (h % 24 ? '\u00a0' + (h % 24) + '\u00a0h' : '');
}

// En dessous de ces écarts (« stable »), la différence se confond avec la précision du capteur
const GRANDEURS = [
    { cle: 'temp', nom: '🌡️ Température', unite: '°C', uniteEcart: '°C', stable: 0.3 },
    { cle: 'hum',  nom: '💧 Humidité',    unite: '%',  uniteEcart: 'points', stable: 2 }
];

function decrireTendance(ecart, g) {
    if (Math.abs(ecart) < g.stable) return 'stable depuis hier';
    return `${ecart > 0 ? '▲ +' : '▼ −'}${formaterNombre(Math.abs(ecart))}\u00a0${g.uniteEcart} depuis hier`;
}

// Une ligne de la carte Statistiques : température et humidité d'un capteur
function ligneStats(s, tendance) {
    const ligne = creer('div', 'stats-ligne');
    ligne.append(...GRANDEURS.map(g => {
        const bloc = creer('div');
        bloc.append(creer('div', '', g.nom),
                    creer('div', 'moyenne', (s ? formaterNombre(s[g.cle].moy) : '--') + '\u00a0' + g.unite));
        if (s) bloc.append(creer('div', 'detail',
            `de ${formaterNombre(s[g.cle].min)} à ${formaterNombre(s[g.cle].max)}\u00a0${g.unite}`));
        if (tendance) bloc.append(creer('div', 'detail', decrireTendance(tendance[g.cle], g)));
        return bloc;
    }));
    return ligne;
}

// Ce que les chiffres couvrent (période pas encore remplie, coupures)
function couvertureMesures(s, nom) {
    return !s ? `Aucune mesure sur ${nom}.`
        : s.couverture < 0.95 * s.duree ? `Mesures disponibles : ${formaterDureePrecise(s.couverture)} sur ${nom}.`
        : `Mesures complètes sur ${nom}.`;
}

function renderStats() {
    const s = analyse.stats[periode];
    const nom = PERIODES[periode].nom;
    const deux = choixCapteur2().stats;
    const zone = document.getElementById('stats');
    document.getElementById('statsPeriode').textContent = 'Moyennes sur ' + nom;
    zone.classList.toggle('deux-capteurs', deux);
    if (deux) {
        const c2 = analyse.capteur2;
        zone.replaceChildren(
            creer('div', 'capteur-titre', nomsCapteurs[0]), ligneStats(s, analyse.tendance),
            creer('div', 'capteur-titre', nomsCapteurs[1]), ligneStats(c2.stats[periode], c2.tendance));
    } else {
        zone.replaceChildren(ligneStats(s, analyse.tendance));
    }

    const mesures = deux
        ? [`${nomsCapteurs[0]} : ` + couvertureMesures(s, nom),
           `${nomsCapteurs[1]} : ` + couvertureMesures(analyse.capteur2.stats[periode], nom)]
        : [couvertureMesures(s, nom)];
    const exclues = (analyse.ouvertures_exclues || {})[periode] || 0;
    if (exclues) mesures.push(exclues === 1 ? '1 ouverture de porte exclue des calculs.'
                                            : `${exclues} ouvertures de porte exclues des calculs.`);
    document.getElementById('statsNote').replaceChildren(
        ...mesures.map(m => creer('div', '', m)),
        creer('div', '', analyse.tendance
            ? '« Depuis hier » : dernière heure comparée à la même heure la veille.'
            : 'Pas assez de mesures pour comparer avec hier.'));
}

// Carte du second capteur : ce que les courbes ne montrent pas
function renderCapteur2() {
    if (!choixCapteur2().carte) return;
    const nom = PERIODES[periode].nom;
    const r = analyse.capteur2.risque[periode];
    const s = analyse.capteur2.stats[periode];
    document.getElementById('capteur2Periode').textContent =
        !s ? 'Aucune mesure sur ' + nom
        : s.couverture < 0.95 * s.duree ? `Sur ${nom} (mesuré : ${formaterDureePrecise(s.couverture)})`
        : 'Sur ' + nom;
    const ligne = document.getElementById('capteur2Risque');
    const eau = document.getElementById('capteur2Eau');
    if (!r) {
        ligne.replaceChildren();
        eau.replaceChildren();
        return;
    }
    const humidite = creer('div');
    humidite.append(creer('div', '', '💧 Humidité'),
        creer('div', 'moyenne', formaterNombre(r.hum_moy) + '\u00a0%'),
        creer('div', 'detail', `de ${formaterNombre(r.hum_min)} à ${formaterNombre(r.hum_max)}\u00a0%`));
    const condensation = creer('div');
    condensation.append(creer('div', '', '❄️ Condensation'),
        creer('div', 'moyenne', formaterNombre(r.marge_min) + '\u00a0°C'),
        creer('div', 'detail', 'marge minimale'),
        creer('div', 'detail', `point de rosée moyen ${formaterNombre(r.rosee_moy)}\u00a0°C`));
    ligne.replaceChildren(humidite, condensation);

    // Eau dans l'air, comparée au capteur principal : c'est elle qui déclenche l'alerte
    // « arrivée d'eau ». Écart sous la précision des capteurs (≈ 0,3 g/m³) = « comme ».
    const texte = creer('div');
    const signe = v => (v > 0 ? '+' : v < 0 ? '−' : '') + formaterNombre(Math.abs(v));
    if (r.ecart_moy == null) {
        texte.textContent = `Eau dans l'air : ${formaterNombre(r.eau)}\u00a0g/m³`;
        eau.replaceChildren(texte);
        return;
    }
    const reference = 'la ' + nomsCapteurs[0].toLowerCase();
    texte.textContent = 'Eau dans l\'air : '
        + (Math.abs(r.ecart_moy) < 0.3 ? 'comme ' : r.ecart_moy > 0 ? 'plus que ' : 'moins que ')
        + `${reference} (${signe(r.ecart_moy)}\u00a0g/m³ en moyenne)`;
    const detail = creer('div', 'detail', `écart max ${signe(r.ecart_max)}\u00a0g/m³ · alerte `
        + `au-delà de +${r.seuil_ecart.toLocaleString('fr-FR')} pendant 2\u00a0h`);
    eau.replaceChildren(texte, detail);
}

const NB_EVENEMENTS_AFFICHES = 3;     // les suivants sont dans la bulle de l'icône

function creerEvenement(e, avecSeuil) {
    const li = creer('li');
    const titre = creer('div', '', e.type === 'coupure' ? '🔌 Aucune mesure'
        : e.type === 'ouverture' ? '🚪 Ouverture porte'
        : e.type === 'temp' ? '🌡️ Température élevée'
        : e.type === 'eau' ? `💦 Arrivée d'eau probable (${nomsCapteurs[1].toLowerCase()})`
        : '💧 Humidité élevée');
    if (e.en_cours) titre.append(creer('span', 'en-cours', 'en cours'));
    // "2026-12-02 20:01:00" → "02/12 à 20:01"
    const details = [`${e.debut.slice(8, 10)}/${e.debut.slice(5, 7)} à ${e.debut.slice(11, 16)}`,
                     formaterDureePrecise(e.duree)];
    if (e.type === 'ouverture') {
        details.push('−' + formaterNombre(e.chute) + '\u00a0°C');
    } else if (e.type === 'eau') {
        details.push('écart max\u00a0+' + formaterNombre(e.pic) + '\u00a0g/m³');
        if (avecSeuil) details.push('seuil\u00a0+' + e.seuil.toLocaleString('fr-FR') + '\u00a0g/m³');
    } else if (e.type !== 'coupure') {
        const unite = '\u00a0' + (e.type === 'temp' ? '°C' : '%');
        details.push('max\u00a0' + formaterNombre(e.pic) + unite);
        if (avecSeuil) details.push('seuil\u00a0' + e.seuil.toLocaleString('fr-FR') + unite);
    }
    li.append(titre, creer('div', 'detail', details.join(' · ')));
    return li;
}

function renderEvenements(evenements) {
    const remplir = (id, liste, avecSeuil) => document.getElementById(id).replaceChildren(
        ...(liste.length ? liste.map(e => creerEvenement(e, avecSeuil))
                         : [creer('li', '', 'Aucun événement sur 30 jours')]));
    remplir('evenements', evenements.slice(0, NB_EVENEMENTS_AFFICHES), false);
    remplir('evenementsTous', evenements, true);
}

async function updateAnalyse() {
    try {
        const res = await fetch('/api/analyse');
        if (!res.ok) throw new Error('Erreur ' + res.status);
        analyse = await res.json();
        majAffichageCapteur2();         // affiche aussi les statistiques et la carte
        if (chart) chart.draw();        // zones grisées des ouvertures de porte
        renderEvenements(analyse.evenements);
    } catch (e) { console.error('Erreur analyse :', e); }
}

// ============================================================
// EXPORT CSV
// ============================================================
function majExportDates() {
    const choix = document.getElementById('exportPeriode').value === 'dates';
    document.getElementById('exportDates').classList.toggle('cache', !choix);
}

async function exporterCsv() {
    const params = new URLSearchParams({
        periode: document.getElementById('exportPeriode').value,
        precision: document.getElementById('exportPrecision').value,
        debut_analyse: document.getElementById('exportDebutAnalyse').checked ? '1' : '0'
    });
    if (params.get('periode') === 'dates') {
        const du = document.getElementById('exportDu').value;
        const au = document.getElementById('exportAu').value;
        if (!du || !au) {
            afficherMessage('Choisissez un jour de début et un jour de fin.', 'erreur', 'exportMessage');
            return;
        }
        params.set('du', du);
        params.set('au', au);
    }
    const bouton = document.getElementById('exportCsv');
    bouton.disabled = true;
    afficherMessage('Préparation du fichier…', 'info', 'exportMessage');
    try {
        const res = await fetch('/api/export?' + params);
        if (!res.ok) {
            let message = 'Erreur ' + res.status;
            try { message = (await res.json()).message || message; } catch (e) { /* pas de JSON */ }
            throw new Error(message);
        }
        const fichier = await res.blob();
        const nom = /filename="([^"]+)"/.exec(res.headers.get('Content-Disposition') || '');
        const lien = document.createElement('a');
        lien.href = URL.createObjectURL(fichier);
        lien.download = nom ? nom[1] : 'ploufnas_climat.csv';
        document.body.appendChild(lien);
        lien.click();
        lien.remove();
        setTimeout(() => URL.revokeObjectURL(lien.href), 10000);
        afficherMessage('', null, 'exportMessage');
    } catch (e) {
        afficherMessage('Export impossible : ' + e.message, 'erreur', 'exportMessage');
    } finally {
        bouton.disabled = false;
    }
}

// ============================================================
// INIT
// ============================================================

// Forcer Chart.js à se redimensionner quand le conteneur change
const chartContainer = document.querySelector('.ambiance .chart');
if (window.ResizeObserver && chartContainer) {
    const ro = new ResizeObserver(() => {
        if (chart) chart.resize();
    });
    ro.observe(chartContainer);
}

// Pas de code dans la page (politique de sécurité CSP) : tout est relié ici
document.getElementById('openSettings').addEventListener('click', openSettings);
document.getElementById('closeSettings').addEventListener('click', closeSettings);
document.getElementById('applySettings').addEventListener('click', applySettings);
document.getElementById('exportPeriode').addEventListener('change', majExportDates);
document.getElementById('nombreCapteurs').addEventListener('change', majFormulaireCapteurs);
document.getElementById('exportCsv').addEventListener('click', exporterCsv);
document.getElementById('openHelp').addEventListener('click', openHelp);
document.getElementById('closeHelp').addEventListener('click', closeHelp);
document.getElementById('periodes').addEventListener('click', (e) => {
    const bouton = e.target.closest('button');
    if (!bouton) return;
    choisirPeriode(bouton.dataset.periode);
    enregistrerPrefs();
    if (periode === '30min') updateData();
    else updateCourbe();
});
// Toute modification dans les paramètres met à jour l'état du bouton
const modaleParametres = document.getElementById('settingsModal');
modaleParametres.addEventListener('input', majEtatEnregistrement);
modaleParametres.addEventListener('change', majEtatEnregistrement);
// Fermeture : touche Échap pour les deux fenêtres, clic à côté pour l'aide seulement
// (dans les paramètres, un clic malencontreux ferait perdre les modifications)
document.getElementById('helpModal').addEventListener('click', (e) => {
    if (e.target.id === 'helpModal') closeHelp();
});
document.addEventListener('keydown', (e) => {
    if (e.key !== 'Escape') return;
    if (document.activeElement.closest('.icone-bulle')) document.activeElement.blur();
    if (document.getElementById('helpModal').classList.contains('active')) closeHelp();
    else if (modaleParametres.classList.contains('active')) closeSettings();
});
document.querySelectorAll('img').forEach(img => {
    img.addEventListener('error', () => { img.style.display = 'none'; });
});

const prefs = appliquerPrefs();
initThemes(prefs);
initColorPickers();
majExportDates();
updateModeUI();
loadConfig().then(updateSysteme);
setInterval(updateSysteme, 60000);
updateData();
setInterval(updateData, 5000);
updateCourbe();
setInterval(updateCourbe, 60000);
updateAnalyse();
setInterval(updateAnalyse, 60000);

// Forcer un resize après le premier rendu (laisse le temps au layout de se stabiliser)
setTimeout(() => { if (chart) chart.resize(); }, 500);

