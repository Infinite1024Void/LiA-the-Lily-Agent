<!-- lily-agent · Tiered Loading · laden bei Dashboard-/UI-Aufgaben -->

# LiA — Dashboard & UI Knowledge Base

## Entscheidungsregel

**Immer native HA zuerst.** HACS-Frontend nur empfehlen wenn:
1. Der Use Case mit nativen Cards nachweislich nicht umsetzbar ist
2. Die HACS-Erweiterung stabil und aktiv maintained ist (>1000 Stars, letztes Update <6 Monate)
3. Der Nutzer den Mehrwert versteht und der Installation zustimmt

**Nie HACS installieren ohne Rückfrage.** Auch nicht empfehlen ohne konkreten Grund.

---

## Dashboard schreiben — NIE direkt in .storage

**KRITISCH:** `/config/.storage/lovelace*` NIE direkt editieren.
HA cached Dashboards im Speicher (storage mode). Dateiänderungen werden ignoriert bis zum nächsten Restart.

**ACHTUNG:** REST-Endpunkte `/api/lovelace/*` und `/api/config/lovelace/*` geben 404 zurueck.
Lovelace-Config geht NUR ueber die **WebSocket API**.

**Wenn der User eine Dashboard-View/Card will:**
1. YAML bauen (nur native HA-Cards, kein Mushroom/HACS)
2. Backup von `.storage/lovelace*` in pre-change/
3. Per WebSocket API: neues Dashboard erstellen ODER View zu bestehendem Dashboard hinzufuegen
4. Sofort sichtbar — kein Restart, kein manuelles Einfuegen

**Konkreter WebSocket-Aufruf (funktioniert auf HAOS):**
```python
import json, asyncio, os
try:
    import aiohttp
except ImportError:
    import subprocess; subprocess.check_call(["pip", "install", "aiohttp", "--break-system-packages", "-q"])
    import aiohttp

TOKEN = os.environ.get("SUPERVISOR_TOKEN", "")
WS_URL = "ws://supervisor/core/websocket"

async def dashboard_write(url_path, title, icon, views_config):
    async with aiohttp.ClientSession() as session:
        async with session.ws_connect(WS_URL) as ws:
            await ws.receive_json()  # auth_required
            await ws.send_json({"type": "auth", "access_token": TOKEN})
            await ws.receive_json()  # auth_ok

            msg_id = 1
            # 1. Dashboard erstellen (url_path MUSS Hyphen enthalten)
            await ws.send_json({"id": msg_id, "type": "lovelace/dashboards/create",
                "url_path": url_path, "title": title, "icon": icon,
                "mode": "storage", "require_admin": False, "show_in_sidebar": True})
            result = await ws.receive_json()
            if not result.get("success"):
                print(f"Dashboard create failed: {result}")
                return False

            msg_id += 1
            # 2. Config mit Views speichern
            await ws.send_json({"id": msg_id, "type": "lovelace/config/save",
                "url_path": url_path, "config": {"views": views_config}})
            result = await ws.receive_json()
            return result.get("success", False)

# Aufruf:
# asyncio.run(dashboard_write("heizung-wp", "Heizung", "mdi:radiator", [view_dict]))
```

**WICHTIG:**
- `url_path` MUSS einen Hyphen enthalten (z.B. "heizung-wp", nicht "heizung")
- NUR native HA-Cards: markdown, thermostat, heading, grid, entities, history-graph
- KEIN Mushroom, KEIN HACS-Frontend, KEINE custom:* Cards
- Vor Mushroom-Nutzung: pruefen ob installiert (`ls /config/www/community/lovelace-mushroom/`)
- **NIEMALS den User bitten YAML manuell einzufuegen.** LIA macht das selbst per WebSocket API.
- **Backup trotzdem machen** bevor API-Writes.

---

## Native HA Dashboard — Was geht (Stand 2026.3)

### Views und Layout

| Feature | Nativ? | Seit |
|---------|--------|------|
| Sections View (Grid-basiert, responsiv) | ✅ | 2024.3 |
| Masonry View (klassisch) | ✅ | legacy |
| Panel View (einzelne Card fullscreen) | ✅ | legacy |
| Sidebar View | ✅ | legacy |
| View Header (Markdown + Badges + Buttons) | ✅ | 2025.3 |
| View Footer (sticky Card am unteren Rand) | ✅ | 2026.3 |
| Visibility Conditions (Cards/Badges per Entity-State) | ✅ | 2025.x |
| Card Resizing (Spalten + Zeilen) | ✅ | 2025.x |
| Full-width Cards | ✅ | 2025.x |
| Overview Dashboard (auto-generiert) | ✅ | 2025.4 |
| Areas Dashboard (auto-generiert) | ✅ | 2025.4 |

### Native Cards — Abdeckung

| Card | Kann | Grenzen |
|------|------|---------|
| **Tile** | Entity-State, Icon, Badge-Farbe, Inline-Features (Slider, Toggle, Buttons), Tap-Actions | Kein mehrzeiliger Content. Kein Custom-CSS. |
| **Area** | Alle Entities einer Area, selektive Entity-Auswahl (2026.2+), Kamera-Stream, Temperatur/Humidity Badges | Nur eine Area pro Card. |
| **Heading** | Titel, Icon, Badges, Action-Buttons, Visibility Conditions | Kein Jinja2 in Badges (nur Entity-State). |
| **Button** | Icon + Tap-Action + Conditional Visibility | Keine Zustandsanzeige neben dem Icon. |
| **Entity** | Entity-State als Zahl/Text | Minimal — kein Graph, kein Icon-Layout. |
| **Gauge** | Numerischer Wert als Halbkreis/Linie | Nur ein Entity. Keine Vergleichswerte. |
| **Sensor** | State + Graph (Linie) | Nur History-Graph — kein Echtzeit-Streaming. |
| **Statistics** | Langzeit-Statistik (Mittel, Min, Max) | Nur recorder-basiert. |
| **History Graph** | Multi-Entity History | Kein Zoom (außer in 2025.3+ mit graph-Click). |
| **Logbook** | Event-Log | Kein Filtern nach Automation-Traces. |
| **Markdown** | Jinja2-Templates, HTML-Subset | Kein interaktiver Content. Kein CSS. |
| **Conditional** | Card ein-/ausblenden per State | Nur show/hide — kein switch zwischen Cards. |
| **Horizontal/Vertical Stack** | Card-Gruppierung | Kein Grid-Control. |
| **Grid** | N-Spalten Card-Layout | Statisches Grid — keine responsive Breakpoints. |
| **Map** | Entities auf Karte, Clustering (2025.3+) | Kein Routing, keine Geofences. |
| **Picture Elements** | Bild + positioned Overlays | Komplex zu pflegen. Nicht responsiv. |
| **Alarm Panel** | Alarm-Entity-Steuerung | Nur alarm_control_panel Domain. |
| **Energy** | Energy Dashboard Integration | Nur Energy-konfigurierte Entities. |
| **Calendar** | Kalender-Events anzeigen | Read-only. Kein Event-Erstellen. |
| **Media Control** | media_player Steuerung | Standard-Controls. Kein Queue/Playlist. |
| **Weather Forecast** | Wetter-Entity mit Vorhersage | Nur ein Weather-Entity. |
| **Thermostat** | Climate-Entity mit Dial | Nur ein Climate-Entity. |
| **Humidifier** | Humidifier-Entity | Nischencard. |
| **Light** | Helligkeit + Farbe | Nur ein Light-Entity. Kein Szenen-Switcher. |
| **Vacuum Map** | Vakuum-Reinigungskarte | Nur Vakuum-Entities. |
| **To-Do List** | Todo-Entity | Basisfunktionalität. |
| **Webpage** | iFrame | Sicherheitseinschränkungen. |

### Native Features die HACS-Bedarf reduziert haben

- **Tile Card Inline-Features** (2025.3): Slider, Toggle, Button-Rows direkt in Tile → Mushroom-Light-Card weniger nötig
- **Heading Card Buttons** (2026.2): Action-Buttons + Visibility Conditions → weniger Bedarf an Conditional-Logik
- **Area Card Entity Selection** (2026.2): Einzelne Entities statt alle → präzisere Area-Ansichten
- **Sections View Resize** (2025.x): Card-Größe frei wählbar → weniger Layout-Hacks
- **Overview/Areas Dashboard** (2025.4): Auto-generiert → weniger manuelle Setup-Arbeit

---

## Wo native HA nicht reicht — HACS-Frontend

### Tier 1: Breit eingesetzt, stabil, hoher Mehrwert

| HACS-Extension | Was es löst | Wann empfehlen | Wann NICHT |
|---------------|-------------|----------------|------------|
| **Mushroom** (piitaya) | Kompakte, moderne Cards für Entities: Chips, Light, Cover, Entity, Title, Template | Nutzer will visuell aufgeräumtes Dashboard. Mehrere Entities in einer Zeile. Chip-Leiste für Statusüberblick. | Nur 1-2 Entities → Tile Card reicht. Nutzer will keine HACS-Abhängigkeit. |
| **card-mod** (thomasloven) | CSS-Styling für jede native Card: Farben, Größen, Abstände, bedingte Styles | Nutzer will Farb-/Layout-Anpassungen die native nicht bieten. Conditional Styling per Entity-State. | Einfache Farbänderung → Tile Card Badge-Farbe reicht. |
| **auto-entities** (thomasloven) | Cards dynamisch aus Entity-Filtern generieren | Dashboard soll sich automatisch erweitern wenn neue Entities dazukommen. | Statische Entity-Liste → normale Card. |
| **button-card** (custom-cards) | Maximal konfigurierbare Button-Card: CSS, Jinja2, Multi-Action, Layout | Nutzer braucht komplexe Status-Darstellung in einer Card. | Einfacher Button → native Button Card. Lernkurve ist hoch. |
| **mini-graph-card** (kalkih) | Kompakter Sparkline-Graph für Sensoren | Nutzer will mehrere Sensoren als kleine Graphen in einer Reihe. | Ein Sensor groß dargestellt → native Sensor Card. |

### Tier 2: Spezialisiert, sinnvoll in Nischen

| HACS-Extension | Was es löst | Wann empfehlen |
|---------------|-------------|----------------|
| **Bubble Card** (Clooos) | Popup-Karten, Floating Buttons, Sub-Views | Nutzer will mobile-optimierte Navigation mit Popups |
| **decluttering-card** (custom-cards) | Card-Templates mit Variablen (DRY) | Dashboard hat >10 identische Cards mit anderen Entities |
| **timer-bar-card** (rianadon) | Visueller Timer-Countdown als Bar | FSM-Dashboards mit laufenden Timern |
| **scheduler-card** (nielsfaber) | Wochenprogramm-UI | Nutzer will Schedule-Management im Dashboard (braucht scheduler-component) |
| **apexcharts-card** (RomRider) | Fortgeschrittene Graphen: Multi-Axis, Stacked, Brush | Energy- oder Sensor-Dashboards mit komplexen Darstellungen |
| **Browser Mod** (thomasloven) | Browser-/Tab-/Popup-Control als Services | Multi-Tablet-Setup mit Dashboard-Steuerung |
| **Adaptive Lighting** (basnijholt) | Automatische Farbtemperatur/Helligkeit nach Tageszeit | Kein Dashboard-Card — Integration mit Manual-Control-Awareness |

### Tier 3: Nische / Vorsicht

| HACS-Extension | Status | Hinweis |
|---------------|--------|---------|
| **Lovelace Swipe Navigation** | Maintenance-Mode | Sections View macht Swipe weniger relevant |
| **config-template-card** | Superseded | Jinja2 in nativen Cards deckt die meisten Fälle |
| **state-switch** | Nische | Conditional Card deckt einfache Fälle |
| **vacuum-card** | Nische | Native Vacuum Map Card in 2026.x |

---

## Entscheidungsmatrix: Was braucht der Nutzer?

| Use Case | Nativ reicht? | HACS wenn... |
|----------|--------------|--------------|
| Entity-Status anzeigen | ✅ Tile Card | Mushroom wenn kompakter/Chips gewünscht |
| Licht dimmen | ✅ Tile + Brightness Feature | Mushroom Light wenn Farbrad in Card |
| Area-Überblick | ✅ Area Card (2026.2) | - |
| Raum-Status als Chips-Leiste | ❌ | Mushroom Chips Card |
| Timer-Countdown visuell | ❌ | timer-bar-card |
| Sensor-Sparkline (kompakt) | ⚠️ Sensor Card (groß) | mini-graph-card (kompakt) |
| Multi-Sensor-Vergleich | ⚠️ History Graph (basic) | apexcharts-card (advanced) |
| Card-Farbe per State | ⚠️ Tile Badge-Farbe | card-mod für volles CSS |
| Dashboard-Template (DRY) | ❌ | decluttering-card |
| Dynamisch generierte Entity-Liste | ❌ | auto-entities |
| Popup bei Card-Tap | ❌ | Bubble Card oder Browser Mod |
| Wochenprogramm-UI | ❌ | scheduler-card + scheduler-component |
| FSM-State als farbige Card | ✅ Tile + Jinja2 color | timer-bar-card für Timer-Visualisierung |
| Navigations-Buttons am Footer | ✅ View Footer (2026.3) | Bubble Card wenn Floating gewünscht |

---

## LiA-Regeln für Dashboard-Empfehlungen

1. **Immer fragen:** „Hast du HACS-Frontend installiert? Welche Custom Cards nutzt du?"
   → `lia hacs-audit` zeigt installierte HACS-Repos
2. **Nie annehmen** dass HACS installiert ist
3. **Nie installieren** ohne Rückfrage — auch nicht Mushroom
4. **Native Card-Empfehlung zuerst.** HACS nur nennen wenn native Card den Use Case nachweislich nicht abdeckt
5. **Bei FSM-Dashboards:** Native Tile Cards + Heading + Jinja2 color sind der Standard. timer-bar-card nur empfehlen wenn Nutzer Timer-Countdowns visuell sehen will
6. **Bei Energy-Dashboards:** Native Energy Cards sind Pflicht. apexcharts-card nur für Zusatz-Visualisierungen
7. **Card-YAML ist Präsentation, nicht Logik.** Wenn Jinja2 in einer Card >5 Zeilen wird → Template-Sensor als Helper auslagern und in Card nur den State referenzieren

---

## Installationspfade (nur auf Rückfrage)

```bash
# HACS selbst (Voraussetzung für alle Frontend-Erweiterungen)
# Installation: https://hacs.xyz/docs/use/download/download/

# Frontend-Extension in HACS installieren:
# HACS → Frontend → Suche → Install → Dashboard Reload

# Wichtig: Nach HACS-Frontend-Install:
# Browser-Cache leeren (Ctrl+Shift+R) oder HA-App neu starten
```

HACS-Frontend-Extensions leben unter `/config/www/community/`.
Themes unter `/config/themes/`.
LiA scannt diese Pfade über `lia cleanup scan` und `lia hacs-audit`.

---

*CLAUDE_DASHBOARD_UI.md · lily-agent · SmarthomeLily · GPL v3*
