# Release Template Structure — EN Naming Convention

> Definiert die Ordnerstruktur fuer Templates im Release-Paket.
> DE → EN Mapping fuer v0.7.3+

## Ordner-Mapping

| DE (Tools/templates/) | EN (Release/templates/) | Patterns |
|----------------------|------------------------|----------|
| anwesenheit/ | presence/ | House Mode, Room Occupancy, Welcome/Goodbye, Circadian |
| batterie/ | battery/ | Low Battery, Contact Left Open, Offline Detect |
| cover/ | cover/ | (bleibt EN) Shading FSM, Schedule, Rain/Wind, Frost |
| energie/ | energy/ | PV Excess, Power Anomaly, EV Charge, Battery Dispatch, Tarif |
| geraete/ | appliance/ | Appliance FSM, 3D Printer, Fridge/Freezer, Smart Start PV |
| gesundheit/ | health/ | Medication Reminder |
| heizung/ | heating/ | Radiator FSM, FBH Predictive, FBH Cooling, Experiment, Boiler |
| helper/ | helper/ | (bleibt EN) Dewpoint, AH, Comfort, Thermal Inertia, etc. |
| kalender/ | calendar/ | Muellabfuhr, Calendar Notify |
| klima/ | climate/ | Comfort FSM, IR Climate Tracker |
| licht/ | lighting/ | Motion Light, Adaptive Brightness, Media Dim, etc. |
| logik/ | logic/ | House Mode Reactor, Entity Sync, Scene Toggle |
| lueftung/ | ventilation/ | Basement Dewpoint, Humidity Fan, Garden Irrigation |
| medien/ | media/ | TTS Doorbell |
| notification/ | notification/ | (bleibt EN) Actionable, Camera, Zone |
| remote/ | remote/ | (bleibt EN) Button Universal |
| sicherheit/ | security/ | Alarm FSM, Water Leak, Smoke/Fire, Flood Shutoff, Lock Night |
| system/ | system/ | (bleibt EN) Update Notify, HA Health, Sensor Watchdog, etc. |
| fsm_domains/ | fsm-standard/ | Heating, Cover, Appliance, Alarm, Occupancy, Ventilation, Energy FSMs |

## Dateinamen-Konvention (EN)

Dateien behalten ihre technischen EN-Namen. Nur Ordner werden umbenannt.

Beispiel:
- `heizung/heizung_l1_radiator_fsm.yaml` → `heating/heizung_l1_radiator_fsm.yaml`
- Oder komplett EN: `heating/heating_l1_radiator_fsm.yaml`

**Entscheidung:** Dateinamen bleiben DE (zu viel Aufwand fuer Umbenennung, 
PATTERN_INDEX referenziert die DE-Namen, alle Muster haben DE-interne IDs).
Nur ORDNER werden EN.

## Release-Paket Struktur

```
Release/v0.7.3/
├── templates/
│   ├── presence/          (7 patterns)
│   ├── battery/           (3 patterns)
│   ├── cover/             (7 patterns + 1 card)
│   ├── energy/            (5 patterns)
│   ├── appliance/         (7 patterns + 1 card)
│   ├── health/            (1 pattern)
│   ├── heating/           (12 patterns + 1 card)
│   ├── helper/            (12+ patterns)
│   ├── calendar/          (2 patterns)
│   ├── climate/           (2 patterns)
│   ├── lighting/          (12 patterns + 1 card)
│   ├── logic/             (3 patterns)
│   ├── ventilation/       (5 patterns + 1 card)
│   ├── media/             (1 pattern)
│   ├── notification/      (3 patterns)
│   ├── remote/            (1 pattern)
│   ├── security/          (7 patterns + 1 card)
│   ├── system/            (7+ patterns)
│   └── fsm-standard/      (FSM v1.1 Spec + Domain FSMs)
├── tools/
│   └── data/
│       └── PATTERN_INDEX.json
├── docs/
│   └── CLAUDE_PATTERNS.md  (Pattern-First Rule)
└── ...
```

## Integration Steps

1. Erstelle EN-Ordner unter Release/v0.7.3/templates/
2. Kopiere alle Patterns mit DE-Dateinamen
3. Kopiere fsm_domains/ → fsm-standard/
4. Kopiere FSM_STANDARD_PATCH_v1.1.md → fsm-standard/
5. Aktualisiere PATTERN_INDEX.json Pfade
6. QUALITY_STATUS.md aktualisieren
7. CLAUDE_PATTERNS.md (Pattern-First Rule) erstellen
