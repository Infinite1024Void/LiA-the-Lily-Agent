# LIA — Cleanup Detail-Referenz
<!-- Tiered Loading: wird geladen bei Cleanup-Aufgaben -->

## Entity-Registry Cleanup

**Reihenfolge:** Automation-Leichen → bekannte Duplikate → nie-gültig (Recorder-DB) → restored=true Helpers → Devices → Dateisystem → Stale Helpers → Grauzone manuell

**Regeln:**
- `last_changed` ist wertlos für Stale-Detection (HA-Restart überschreibt). Nur Recorder-DB `states` Tabelle ist valide.
- REST DELETE entfernt nur State, nicht Registry-Eintrag. Nur WebSocket `config/entity_registry/remove`.
- `restored: true` + nirgends in YAML referenziert = sicher löschbar.
- Fritz/ZHA/ESPHome blockieren programmatisches Device-Removal → nur über HA-UI.
- hci0 Bluetooth Radio ist kein Orphan — aktive Hardware ohne eigene Entities.
- coordinator_backup.json (Z2M) nie löschen.
- Recorder-DB (home-assistant_v2.db) nie purgen ohne explizite Anweisung.
- Taster-History (button.*) nie aus Recorder excluden — wertvoll für FSM-Entwicklung.
- `pip install --break-system-packages` immer mitgeben (PEP 668).
- Erst Entities löschen, dann Device. Nach Device-Removal immer Entity-Folgescan.
- HmIP RCV-50/Glasdisplay/rssi_peer sind strukturell unavailable — kein Cleanup.

## lia cleanup — offizieller Workflow

**Sicherer Ablauf (einziger offizieller Pfad):**
1. `lia cleanup all` — Komplett-Scan (read-only)
2. Kandidatenliste prüfen — Nutzer entscheidet
3. `lia cleanup apply` — Bestätigte Kandidaten in Trash verschieben, ha core check, Auto-Rollback bei Fehler
4. `lia cleanup trash list` — Papierkorb prüfen
5. `lia cleanup trash restore <SID>` — Falls nötig: wiederherstellen
6. `lia cleanup trash empty <SID>` — Erst nach Verifikation: permanent löschen
7. Ergebnis in system-info.md dokumentieren

**Regeln:**
- Strukturelle HmIP-Entities ignorieren (Phase 0 Filter)
- Fritz/ZHA/ESPHome Devices: nur Hinweis, User löscht über UI
- Nie Recorder-DB purgen, nie coordinator_backup.json löschen
- Nie Taster-History excluden (FSM-Entwicklungsdaten)

> **Hinweis:** `tools/cleanup/lia_orphan_detect.py` und `tools/cleanup/lia_registry_cleanup.py` sind interne Backend-Tools. Nicht direkt aufrufen — immer über `lia cleanup` arbeiten. Der CLI-Pfad bietet Session-Tracking, Manifest, Trash und Auto-Rollback.
