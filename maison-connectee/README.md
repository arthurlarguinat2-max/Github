# 🏠 Maison connectée

Un serveur domotique léger, **100 % local** (pas de cloud, pas de compte) qui :

- **scanne ton réseau** et trouve tous les appareils connectés (box, PC, TV, enceintes, prises, ampoules…) ;
- **reconnaît tout seul** les appareils pilotables et te propose de les ajouter en un clic ;
- les regroupe sur **un seul tableau de bord** (téléphone, tablette, ordinateur), rangés par pièce ;
- lance des **scènes** (« Soirée film », « Je pars ») et des **automatismes** (à 7 h 30 en semaine, quand la
  température dépasse 25 °C, quand une porte s'ouvre…).

Aucune dépendance obligatoire : il suffit de Python 3.9 ou plus récent.

## Appareils pris en charge

| Pilote | Appareils | Ce qu'on peut faire |
|---|---|---|
| **Shelly** | prises, relais, modules (Gen1, Gen2, Plus, Pro) | allumer / éteindre, consommation |
| **Tasmota** | prises, ampoules, relais flashés Tasmota | allumer, luminosité, couleur |
| **WLED** | rubans et lampes LED (ESP8266/ESP32) | allumer, luminosité, couleur |
| **Philips Hue** | toutes les ampoules du pont Hue | allumer, luminosité, couleur |
| **Smart Life / Tuya** | ampoules, prises, rubans Smart Life, Tuya, Lidl Home, Calex, Konyks… | allumer, luminosité, couleur, consommation (via le cloud Tuya) |
| **Télé Samsung** | Smart TV Samsung 2016 et après | allumer, éteindre, télécommande, volume, chaînes, Netflix/YouTube/Prime/Disney+ |
| **MQTT / Zigbee2MQTT** | **tous les appareils Zigbee** (Ikea, Aqara, Sonoff, Lidl…), ESPHome | allumer, luminosité, couleur, capteurs (température, humidité, porte, mouvement, fuite…) |
| **Wake-on-LAN** | PC, NAS, console | allumer à distance, savoir s'il est allumé |
| **HTTP générique** | tout appareil pilotable par une URL | allumer / éteindre, boutons personnalisés |

Le scan identifie aussi (sans les piloter) : Chromecast, Sonos, Apple TV, iPhone, imprimantes, caméras,
NAS, Freebox/Livebox, TV Samsung/LG/Sony, prises Tuya, Home Assistant…

### Ampoules Smart Life / Tuya : connexion du compte (une seule fois)

Ces ampoules chiffrent leurs échanges locaux avec une clé que seul le cloud Tuya connaît : la maison
passe donc par l'**API cloud officielle de Tuya** (gratuite, il faut Internet). Tout se fait dans Safari :

1. Crée un compte sur **platform.tuya.com**.
2. *Cloud → Development → Create Cloud Project* : secteur « Smart Home », centre de données
   **Central Europe** (pour un compte Smart Life créé en France).
3. Note l'**Access ID** et l'**Access Secret** (onglet *Overview*).
4. Onglet *Devices → Link App Account* : un QR code s'affiche ; scanne-le avec l'app **Smart Life**
   (onglet Moi → icône de scan). Avec seulement un iPad : capture d'écran du QR code, puis cherche une
   icône « photo / album » dans l'écran de scan de Smart Life ; à défaut, un téléphone emprunté sur
   lequel tu te connectes à **ton** compte Smart Life (et tu te déconnectes ensuite).
5. Dans la maison : **Découverte → Connecter Smart Life**, colle les deux codes → les ampoules arrivent,
   avec luminosité et couleur si elles les gèrent.

Bon à savoir : l'abonnement gratuit « IoT Core » de Tuya est à renouveler (gratuitement) tous les
6 mois sur le site ; la maison affiche un message clair quand il a expiré. Pour rester dans le quota
gratuit, l'état des ampoules est relu toutes les 5 minutes (et aussitôt après chaque commande) :
un changement fait depuis l'app Smart Life peut donc mettre jusqu'à 5 minutes à apparaître.

### Télé Samsung

Elle est trouvée par **Découverte → Scanner le réseau** (télé allumée). À la première commande, la télé
affiche « Autoriser Maison ? » : choisis **Autoriser** (une seule fois). Pour pouvoir l'**allumer** quand
elle est éteinte, active sur la télé : *Réglages → Général → Réseau → Réglages experts →
Allumer avec mobile*. La carte de la télé propose Netflix, YouTube, Prime Video, Disney+, Spotify et une
télécommande (volume, chaînes, flèches, OK, retour, accueil, source…), utilisables aussi dans les scènes
(« Soirée Netflix » : télé sur Netflix + ampoules en couleur tamisée).

**La télé ne se connecte pas ?** Dans a-Shell, tape `python3 -m maison tv` (ou
`python3 -m maison tv 192.168.1.42` avec l'adresse de la télé : *Réglages → Général → Réseau → État du
réseau → Paramètres IP*). L'assistant cherche la télé, demande l'autorisation, l'ajoute au tableau de bord
et, en cas d'échec, explique précisément quoi régler (VPN, accès au réseau local d'a-Shell, réglages de la télé).

> **Autres appareils « cloud » (Alexa, Google Home…)** : sans API locale, la solution la plus fiable
> est de passer par un dongle Zigbee + Zigbee2MQTT, qui couvre des milliers de modèles.

## Tu n'as que l'iPad ? Installation sans ordinateur

Le serveur peut tourner **sur l'iPad lui-même** (il n'utilise que Python, sans rien d'autre).

**Option A — Pythonista 3** (App Store, payant, recommandé) : le tableau de bord s'ouvre en plein
écran dans l'app et l'iPad ne se met plus en veille.

1. Installe Pythonista 3, ouvre la **console** (glisser depuis la droite) et colle cette ligne :
   ```python
   import urllib.request; exec(urllib.request.urlopen("https://raw.githubusercontent.com/arthurlarguinat2-max/Github/claude/amazing-hawking-xl1l8v/maison-connectee/installer_ipad.py").read())
   ```
2. Dans la liste des fichiers, ouvre `maison-connectee/ipad.py` et touche **▶**.
3. Accepte l'accès au **réseau local** quand iOS le demande (sinon : Réglages → Pythonista → Réseau local).

**Option B — a-Shell** (App Store, gratuit) :

1. Colle ces commandes dans a-Shell :
   ```sh
   python3 -c 'import urllib.request; exec(urllib.request.urlopen("https://raw.githubusercontent.com/arthurlarguinat2-max/Github/claude/amazing-hawking-xl1l8v/maison-connectee/installer_ipad.py").read())'
   cd ~/Documents/maison-connectee && python3 ipad.py
   ```
2. Ouvre **Safari en écran partagé** (Split View) à côté d'a-Shell, sur l'adresse `http://localhost:8080/?token=…` affichée.

Pour mettre à jour plus tard, relance simplement la ligne d'installation (tes appareils sont conservés).

**Limites, à connaître :** iOS met en pause une app qui n'est plus à l'écran. Le tableau de bord et les
automatismes ne fonctionnent donc **que tant que l'app est ouverte** (avec Pythonista, l'iPad posé
sur son support et branché fait une très bonne tablette murale). iOS peut aussi bloquer la découverte
UPnP et le Wake-on-LAN. Pour une maison qui tourne 24 h/24, il faut une petite machine toujours allumée :
un **vieux téléphone Android** avec l'app Termux (gratuit, s'installe sans ordinateur), ou un
Raspberry Pi (voir ci-dessous).

## Installation (Raspberry Pi, PC ou NAS restant allumé)

```bash
git clone https://github.com/arthurlarguinat2-max/Github.git
cd Github/maison-connectee
pip install -r requirements.txt      # facultatif : seulement pour MQTT / Zigbee
python3 -m maison serve
```

Le terminal affiche :

```
Maison connectée 1.0.0
  Tableau de bord : http://192.168.1.20:8080/
  Code iPad/tél.  : 482913  (à saisir sur la page, change après usage)
  Lien direct     : http://192.168.1.20:8080/?token=…
```

Démarrage automatique au boot (Raspberry Pi) : voir [`deploy/maison.service`](deploy/maison.service).

Avec Docker : `docker compose up -d` (le mode réseau `host` est nécessaire pour la découverte).

## Piloter la maison depuis l'iPad (ou l'iPhone)

1. L'iPad doit être sur **le même Wi-Fi** que le serveur.
2. Dans Safari, ouvre l'adresse du tableau de bord (ex. `http://192.168.1.20:8080`).
3. Saisis le **code à 6 chiffres** affiché par le serveur. L'iPad reste connecté ensuite.
4. **Partager → « Sur l'écran d'accueil »** : la maison devient une app en plein écran, avec son icône.

Pour connecter un autre appareil plus tard, pas besoin du terminal : sur un appareil déjà connecté,
touche **📱 Connecter un appareil**, un nouveau code s'affiche. Le code ne sert qu'une fois, et la
connexion par code se bloque 5 minutes après 5 essais faux.

Sur iPad, l'écran s'organise comme une tablette murale : menu et grande horloge à gauche, boutons de
scènes en haut, appareils rangés par pièce avec **Tout allumer / Tout éteindre** pour chaque pièce, et
un bouton **Tout éteindre** pour toute la maison. Astuce « écran mural » : Réglages de l'iPad →
Luminosité et affichage → Verrouillage automatique : Jamais, et Accès guidé pour bloquer l'app.

> Pour une adresse qui ne change pas, réserve une IP fixe au serveur dans les réglages de ta box
> (« bail DHCP statique »).

## Utilisation

1. **Découverte → Scanner et tout ajouter** : tout ce qui est connecté au Wi-Fi est ajouté au tableau de
   bord en un geste (les appareils simplement présents, comme les téléphones, vont dans la pièce « Réseau »).
   **Scanner seulement** permet de choisir un par un : Les appareils
   reconnus ont une étiquette orange et un bouton **Ajouter**.
   - Pont **Hue** : bouton **Appairer**, appuie sur le bouton du pont puis valide → toutes les ampoules sont ajoutées.
   - **PC / NAS** : **Ajouter (allumage réseau)** pour l'allumer à distance (activer le Wake-on-LAN dans son BIOS).
2. **Appareils** : interrupteurs, luminosité, couleur, valeurs des capteurs, filtre par pièce.
3. **Scènes** : une liste d'actions lancées d'un coup.
4. **Automatismes** : lancer une scène à une heure précise (jours au choix) ou quand une valeur change
   (ex. `temperature > 25`, `contact = false`, `online = false`).

Zigbee : installe [Zigbee2MQTT](https://www.zigbee2mqtt.io/) avec un dongle USB, puis ajoute chaque
appareil avec le pilote **MQTT / Zigbee2MQTT** en indiquant l'IP du serveur MQTT et son nom Zigbee.

En ligne de commande :

```bash
python3 -m maison scan                         # liste les appareils du réseau
python3 -m maison scan --subnet 192.168.0.0/24
python3 -m maison token                        # réaffiche le jeton
```

## API

Toutes les routes `/api/*` demandent l'en-tête `Authorization: Bearer <jeton>` — pratique pour les
**Raccourcis iPhone** (action « Obtenir le contenu de l'URL ») :

| Méthode | Route | Rôle |
|---|---|---|
| GET | `/api/devices` | appareils + dernier état |
| POST | `/api/group` | `{"action": "off", "room": "Salon"}` (sans `room` : toute la maison) |
| POST | `/api/devices/<id>/command` | `{"action": "on"}`, `{"action": "brightness", "params": {"value": 40}}`, `color`, `toggle`, `wake`, `{"action": "key", "params": {"name": "vol_up"}}`, `{"action": "app", "params": {"id": "netflix"}}` |
| POST | `/api/tuya/import` | `{"region": "eu", "access_id": "…", "access_secret": "…"}` |
| POST | `/api/scenes/<id>/run` | lance une scène |
| POST/GET | `/api/scan` | lance un scan / lit le résultat |
| GET/POST/PUT/DELETE | `/api/devices`, `/api/scenes`, `/api/rules` | gestion |

## Sécurité

- Tout reste chez toi : aucune donnée ne sort du réseau local, sauf les commandes des appareils
  Smart Life, qui passent obligatoirement par le cloud Tuya.
- L'accès est protégé par un jeton aléatoire stocké dans `data/maison.json` (fichier en lecture seule
  pour ton utilisateur ; il contient aussi les mots de passe des appareils, ne le partage pas).
- N'ouvre **pas** le port 8080 sur Internet. Pour piloter la maison de l'extérieur, utilise un VPN
  (WireGuard sur ta box, Tailscale…).

## Ajouter une marque

Crée un fichier dans `maison/drivers/` avec une classe héritant de `Driver` (`state()`, `command()`,
et éventuellement `probe()` pour la détection automatique), puis ajoute-la à `DRIVERS` dans
`maison/drivers/__init__.py`. Les tests : `python3 -m unittest discover -s tests`.
