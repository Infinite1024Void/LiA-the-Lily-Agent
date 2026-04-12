# LIA — HACS / Custom Integration Muster aus realem Code

Stand: 2026-03-30 · abgeleitet aus gelesenen `manifest.json`/`config_flow.py`-Dateien von Frigate, Meross LAN, LocalTuya, Adaptive Lighting und Magic Areas sowie aus HACS-Publikationsregeln.

## 1. Was reife Integrationen gemeinsam haben

### Manifest-Basis
- `domain`
- `name`
- `config_flow: true`
- `documentation`
- `issue_tracker`
- `version`
- sinnvolle `iot_class`
- Dependencies / after_dependencies / discovery hints wenn nötig

### Config-Flow-Basis
- Eingaben validieren bevor ein Entry erstellt wird
- Duplicate-Entries erkennen und blocken
- saubere Reconfigure-/Options-Pfade
- Discovery nicht blind vertrauen: detect → validate → dedupe → explain

## 2. Gelesene Muster

### Frigate
- `iot_class: local_push`
- harte URL-Validierung + Reachability-Check (`async_get_stats()`)
- Duplicate-Prüfung auf URL-Basis
- schlanker, klarer Config Flow

### Meross LAN
- `after_dependencies` für `mqtt`, `dhcp`, `recorder`, `persistent_notification`
- Discovery über DHCP und MQTT
- sehr tiefer Config-/Options-Flow mit Fehlerkontext
- gutes Beispiel für mehrstufiges Discovery + Bind/Diagnose

### LocalTuya
- dynamische Gerätekonfiguration
- Cloud-Setup optional, Discovery + manuelle DPS/Entitäten
- gutes Beispiel für capability-driven Flow statt starres Formular

### Adaptive Lighting
- `iot_class: calculated`
- starke Options-Validierung und Light-Entity-Selektion
- gutes Beispiel für logikgetriebene Integration ohne Hardware-Discovery

### Magic Areas
- viele `after_dependencies`
- Area-/Presence-/Template-getriebene Meta-Integration
- gutes Beispiel dafür, dass plattformübergreifende Komposition wichtig ist, aber schnell komplex wird

## 3. LiA-Learnings

1. Custom Integrations semantisch über `manifest.json` lesen, nicht nur Dateinamen.
2. `iot_class`, Dependencies und Discovery-Hints als Diagnose-Signale nutzen.
3. Duplicate-/Reconfigure-/Options-Muster sind Qualitätsmerkmale.
4. Für `calculated`-Integrationen andere Checks anwenden als für lokale Hardware-Integrationen.
5. HACS-Delivery-Disziplin ernst nehmen: öffentliche Releases, HACS Action, Hassfest (bei Integrationen).
6. Removal-Risiken ernst nehmen: archived, deleted, unmaintained, breaking, security.

## 4. Audit-Heuristiken für LIA
- fehlende `documentation`
- fehlender `issue_tracker`
- fehlende `version`
- fehlende `config_flow`
- fehlende `iot_class`
- sehr große/komplexe Dependency-Fläche
- bekannte Deprecated-API-Signale im Python-Code
