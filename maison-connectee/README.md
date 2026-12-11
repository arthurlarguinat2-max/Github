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
| **MQTT / Zigbee2MQTT** | **tous les appareils Zigbee** (Ikea, Aqara, Sonoff, Lidl…), ESPHome | allumer, luminosité, couleur, capteurs (température, humidité, porte, mouvement, fuite…) |
| **Wake-on-LAN** | PC, NAS, console | allumer à distance, savoir s'il est allumé |
| **HTTP générique** | tout appareil pilotable par une URL | allumer / éteindre, boutons personnalisés |

Le scan identifie aussi (sans les piloter) : Chromecast, Sonos, Apple TV, iPhone, imprimantes, caméras,
NAS, Freebox/Livebox, TV Samsung/LG/Sony, prises Tuya, Home Assistant…

> **Appareils « cloud » (Tuya/Smart Life, Alexa, Google Home…)** : ils n'ont souvent pas d'API locale.
> La solution la plus fiable est de les reflasher (Tasmota/ESPHome) ou de passer par un dongle Zigbee
> + Zigbee2MQTT, qui couvre des milliers de modèles.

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

1. **Découverte → Scanner le réseau** : la liste de tout ce qui est connecté s'affiche. Les appareils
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
| POST | `/api/devices/<id>/command` | `{"action": "on"}`, `{"action": "brightness", "params": {"value": 40}}`, `color`, `toggle`, `wake` |
| POST | `/api/scenes/<id>/run` | lance une scène |
| POST/GET | `/api/scan` | lance un scan / lit le résultat |
| GET/POST/PUT/DELETE | `/api/devices`, `/api/scenes`, `/api/rules` | gestion |

## Sécurité

- Tout reste chez toi : aucune donnée ne sort du réseau local.
- L'accès est protégé par un jeton aléatoire stocké dans `data/maison.json` (fichier en lecture seule
  pour ton utilisateur ; il contient aussi les mots de passe des appareils, ne le partage pas).
- N'ouvre **pas** le port 8080 sur Internet. Pour piloter la maison de l'extérieur, utilise un VPN
  (WireGuard sur ta box, Tailscale…).

## Ajouter une marque

Crée un fichier dans `maison/drivers/` avec une classe héritant de `Driver` (`state()`, `command()`,
et éventuellement `probe()` pour la détection automatique), puis ajoute-la à `DRIVERS` dans
`maison/drivers/__init__.py`. Les tests : `python3 -m unittest discover -s tests`.
