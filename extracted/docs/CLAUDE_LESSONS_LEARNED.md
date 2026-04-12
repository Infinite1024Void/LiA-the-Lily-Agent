<!-- lily-agent · Tiered Loading · wird von lia context automatisch geladen -->
# Lessons Learned (Session-Updates)

**L-TZ-01:** Timezone vor Stuck-Timer-Diagnose prüfen.
`finishes_at` in UTC — Europe/Berlin im Winter UTC+1, Sommer UTC+2.
Vor Diagnose fragen: "Wie spät ist es bei dir?" oder `{{ now().strftime('%H:%M %Z') }}` prüfen.
Stuck-Timer und falsche Zeitzone sehen identisch aus.

**L-ER-01:** Entity-Registry Cleanup braucht WebSocket, nicht REST.
`DELETE /api/states/entity_id` → nur State weg, Registry-Eintrag bleibt.
Für echtes Löschen: WebSocket + `config/entity_registry/remove` (siehe oben).

**L-ER-02:** Entity-Registry Orphan-Cleanup — nie blind alle `unavailable` löschen.
Kategorisierung zuerst: Automations nicht in automations.yaml → sicher. Integrations-Entities → prüfen ob Integration aktiv + Gerät erreichbar (Fritz, Cast, Miele können temporär unavailable sein). Dreame/Bambu nach FW-Update → Entities oft umbenannt, nicht weg. Immer in Batches, nie alles auf einmal.
Reihenfolge: 1. Automation-Leichen · 2. Integration-Entities mit Verifikation · 3. Nie Alles-löschen ohne Prüfung.

**L-FSM-01:** D-07 Recovery startet pro Zustand ALLE relevanten Timer neu.
Nicht nur den „nächsten" Timer wiederherstellen. Wenn ein Zustand im Normalbetrieb mehrere aktive Timer hat,
müssen nach Restart alle wieder gestartet werden — sonst Drift, Deadlocks oder fehlende Timeouts.

**L-FSM-02:** `event.*` braucht mehr Schutz als `state`-Trigger.
`not_from: [unavailable, unknown]` hilft bei `state`-Triggern, aber nicht bei `event.*`.
Wenn eine Source-Entity existiert, Freshness-Guard ergänzen (z.B. `last_changed < 3s`).
`last_changed` ist dafür brauchbar — aber NICHT für Stale-Detection über Restart hinweg.

**L-FSM-03:** Single Writer gilt auch aktorseitig.
Nicht nur mehrere Writer auf `input_select` sind kritisch. Auch fremde Automationen auf demselben
`light`/`switch`/`cover` müssen explizit mit der FSM koordiniert werden.

**L-FSM-04:** `no_motion` → OFF ohne `for:` ist fast immer zu aggressiv.
Kurze Sensoraussetzer oder Messrauschen erzeugen sonst sichtbares Flattern.
Mindestens eine Grace-/`for:`-Phase ist Pflicht.

**L-SC-01:** Szene kurz an und sofort wieder aus → zuerst Szene-Snapshot prüfen.
Bevor FSM-Logik verdächtigt wird: gespeicherten Szeneninhalt prüfen.
Fehlerhafte Snapshots (z.B. Licht versehentlich mit AUS/0% gespeichert) sehen wie FSM-Bugs aus.

**L-CC-01:** `.claude/` ist kein regulärer Arbeitsbereich für LIA.
Keine Direktzugriffe auf `.claude/` oder `.claude-global/`.
Nur kuratierte Export-/Collect-Pfade verwenden, damit keine internen Claude-Arbeitsdaten in LIA-Wissen landen.

**L-GR-01:** mmWave Grace-Bug (Kueche).
FP2/LD2410 bleiben durchgehend `on` — kein neuer off→on Uebergang. Grace laeuft ab → COOLDOWN,
obwohl Person noch im Raum. Fix: grace_expired MUSS Sensor-State re-checken (AP-GR).
Bei PIR (HmIP-SMI/SPI, Hue SML) nicht noetig — off→on alle Totzeit-Sekunden.

**L-DT-01:** Double-Toggle (Wohnzimmer).
Zwei Automationen steuern denselben Aktor gegenlaefig → Ping-Pong.
Vor jedem Aktor-Write: grep nach entity_id in automations.yaml.
Fix: Single-Writer-Regel auch auf Aktor-Ebene (AP-SR).

**L-RS-01:** Restart-unsafe Automationen.
delay: und for: >60s gehen bei HA-Restart verloren — Zustand weg, Kette bricht.
Heizkreis mit delay: statt timer → Heizung laeuft endlos nach Restart.
ComingHome 6er-Kette mit delay: → nach Restart nie komplett.
Fix: timer.* fuer alle Timeouts >2s. Automations-Ketten auf restart-safety pruefen.

**L-DUP-01:** Duplikat-Trigger (Rollladen/Flur).
Selbe Entity + selbe Transition in >1 Automation → beide feuern.
Bei jeder neuen Automation: grep nach Trigger-Entity in automations.yaml.

**L-HT-01:** HmIP Taster-Tausch Reihenfolge.
Immer: 1. CCU-Name pruefen 2. HW-Adresse aus CCU lesen (JSON-RPC)
3. Central Links per CCU Interface.addLink 4. Integration reload
5. Echte Entity-IDs pruefen (nicht raten!) 6. Dann Automations anpassen
7. device_id aus Device Registry lesen 8. Test 9. Alte Entities aufraeumen.
create_central_links Check unzuverlaessig — einfach ausfuehren.

**L-NUT-01:** USV-Addon Restart.
NUT-Addon verliert USB-Handle nach HA-Restart → "Poll UPS failed" Endlosloop.
Fix: Addon-Watchdog aktivieren (Supervisor API /addons/{slug}/options, watchdog: true).
Gilt fuer alle USB-abhaengigen Addons (Zigbee-Sticks, ConBee, SkyConnect).

**L-SOL-01:** Solar-Wechselrichter Nacht-Unavailable.
Measurement-Entities (Power/Current/Voltage/Freq/Temp/PF/Efficiency) werden nachts unavailable.
Fix: Template-Sensor wrappen → `0` statt unavailable. yieldday: wrappen OHNE state_class
(visuell 0, kein Energy-Dashboard-Impact). Kumulative Sensoren (yieldtotal, gas_total)
NICHT wrappen — 0 verfaelscht Energy-Dashboard-Differenzrechnung.

**L-LOG-01:** Activity Log (`lia-activity.jsonl`) protokolliert alle Tool-Aufrufe strukturiert. Session-Mitschriften werden bei Session-Start persistent kopiert.
log() in core.sh wird von keinem anderen Command aufgerufen. Dispatcher loggt nicht.
Fix: Dispatcher loggt jeden Aufruf mit 1 Zeile.

**L-CHR-01:** chronicler.sh crashed als shell_command.
shell_command laeuft im HA-Container. chronicler.sh braucht python3 + SUPERVISOR_TOKEN.
Crash → system-snapshot.json nie aktualisiert → lia context liest veralteten Snapshot.
Fix: chronicler.sh auf HA-Container-Kompatibilitaet pruefen (python3 Pfad, Token-Zugriff).

**L-LED-01:** OPTIMISTIC_ROLLBACK Spam bei HmIP LED-Steuerung.
CCU bestaetigt LED-Wert nicht in 30s → Rollback-Warning. LEDs funktionieren trotzdem.
Log-Noise versteckt echte Fehler.
Fix-Optionen: put_paramset rx_mode:WAKEUP, fire_and_forget, Integration-Timeout erhoehen.

**L-CAST-01:** script.alles_ausschalten bricht bei Chromecast media_stop ab.
Cast-Geraete offline → media_stop Error → Script stoppt komplett.
Pattern: Schicht-3-Aktionen (Media, LED, Telegram) in kritischen Scripts mit
continue_on_error: true wenn der Kernprozess nicht davon abhaengen soll.

*CLAUDE_LESSONS_LEARNED.md · lily-agent · SmarthomeLily · GPL v3*
