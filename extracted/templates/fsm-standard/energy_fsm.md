# FSM Domain K.7 — Energie/PV

> Normative Erweiterung des HA-FSM Engineering Standard v0.9.2
> Domain: PV-Ueberschuss, Lastmanagement, Preisoptimierung

## Zustandsmodell

```
States: NO_EXCESS, LOW_EXCESS, MED_EXCESS, HIGH_EXCESS
Safe State: NO_EXCESS
```

## Entscheidungslogik

```
Grid Export (negativ = Einspeisung):
  NO_EXCESS:   Export < min_threshold (z.B. 200W)
  LOW_EXCESS:  min_threshold <= Export < med_threshold (z.B. 200-1000W)
  MED_EXCESS:  med_threshold <= Export < high_threshold (z.B. 1000-3000W)
  HIGH_EXCESS: Export >= high_threshold (z.B. > 3000W)
```

## Geraete-Priorisierung

```
Prioritaetskette (hoechste zuerst):
  1. Warmwasser-Heizstab (200-3000W) — minimale Verschwendung, speichert Energie
  2. Waermepumpe SG-Ready (1000-5000W) — grosser Verbraucher, hoher Nutzen
  3. Wallbox (1400-11000W) — grosser Verbraucher, flexibel
  4. Spuelmaschine (1000-2000W) — wartend, nicht zeitkritisch
  5. Waschmaschine (500-2000W) — wartend, nicht zeitkritisch
  6. Trockner (1000-3000W) — nur wenn genuegend Ueberschuss

Einschaltregel:
  Geraet N einschalten WENN:
    Ueberschuss > Mindestleistung(N) + Hysterese
    UND Mindestlaufzeit des vorherigen Einschaltens abgelaufen

Ausschaltregel:
  Geraet N ausschalten WENN:
    Ueberschuss < Ausschaltschwelle(N)  (typ. 50W unter Mindestleistung)
    UND Mindestlaufzeit seit Einschalten erreicht (typ. 5min)
  → In UMGEKEHRTER Prioritaet ausschalten (niedrigste Prio zuerst)
```

## Uebergangstabelle

| Zustand \ Event | excess_rises | excess_falls | device_available | device_unavailable |
|-----------------|-------------|-------------|-----------------|-------------------|
| **NO_EXCESS** | LOW/MED/HIGH | — | — | — |
| **LOW_EXCESS** | MED/HIGH | NO_EXCESS | enable_prio_1 | — |
| **MED_EXCESS** | HIGH | LOW/NO | enable_prio_1-3 | disable_prio_3 |
| **HIGH_EXCESS** | — | MED/LOW/NO | enable_all | disable_prio_4+ |

## Hysterese-Timing

```
Einschalten: Ueberschuss muss 3min stabil sein (Wolken-Filter)
Ausschalten: Ueberschuss muss 5min unter Schwelle sein (laengere Toleranz)
Asymmetrie: Einschalten schneller, Ausschalten langsamer → weniger Schaltzyklen
```

## Vorzeichen-Konvention (WICHTIG!)

```
Verschiedene Wechselrichter-Hersteller verwenden unterschiedliche Vorzeichen:

| Hersteller | Export (Einspeisung) | Import (Bezug) |
|-----------|---------------------|----------------|
| Fronius    | NEGATIV             | POSITIV        |
| SMA        | POSITIV             | NEGATIV        |
| Kostal     | NEGATIV             | POSITIV        |
| Shelly 3EM | NEGATIV             | POSITIV        |
| SENEC      | POSITIV             | NEGATIV        |

→ IMMER pruefen welche Konvention der Wechselrichter nutzt!
→ Template-Sensor der Konvention normalisiert (Export immer negativ)
```

## Domain-spezifische Anti-Patterns

| AP | Name | Severity | Beschreibung |
|----|------|----------|-------------|
| AP-E01 | Keine Hysterese (Wolken) | HOCH | Relais flattert bei Wolkendurchzug |
| AP-E02 | Symmetrische Ein/Ausschaltschwelle | MITTEL | Staendiges Schalten bei Grenzwert |
| AP-E03 | Keine Mindestlaufzeit | MITTEL | Kompressor/Heizstab wird zu oft geschaltet |
| AP-E04 | Falsche Vorzeichen-Konvention | KRITISCH | Export wird als Import interpretiert → alles verkehrt |
| AP-E05 | Batterie-SoC ignoriert | MITTEL | Batterie voll + Ueberschuss → Geraete starten obwohl Batterie laden sollte |
| AP-E06 | Wallbox ohne Mindest-Strom | HOCH | EV braucht min. 6A → bei 1000W 1-phasig gerade so |

## FIL-Level-Empfehlung

| Szenario | Level |
|----------|-------|
| Ein Geraet bei Ueberschuss schalten | L0 |
| Priorisierte Geraetekaskade | L0-L1 |
| Forecast-basiertes Laden (Solcast) | L1 |
| Multi-Zone mit Batterie + Grid | L2 |

## Degraded-Verhalten (FSM v1.1)

| Ausgefallener Sensor | Fallback | Aktion |
|---------------------|----------|--------|
| Grid-Power-Sensor | Kein Ueberschuss-Info | → NO_EXCESS (kein blindes Schalten) |
| Batterie-SoC | Kein Batterie-Status | Geraete normal starten (ohne SoC-Guard) |
| PV-Leistung | Nur Grid-Sensor | Ueberschuss = negativer Grid-Flow |
| Strompreis | Kein Tarif-Wechsel | Nur PV-Ueberschuss (kein Smart-Mode) |

## Referenz-Muster

→ `energie_l0_pv_excess.yaml` in Tools/templates/energie/
