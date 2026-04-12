# Physik-Referenz fuer FSM-Automationen

> Normative Formeln fuer physikalisch korrekte Automationen.
> Alle Formeln sind als Jinja2-Templates in HA umsetzbar.

---

## 1. Taupunkt (Magnus-Tetens)

### Saettigungsdampfdruck Es(T)

```
Es(T) = 6.112 * exp((17.625 * T) / (243.04 + T))   [hPa]

Koeffizienten: a = 17.625, b = 243.04
Gueltigkeitsbereich: -40°C bis 50°C
Genauigkeit: ±0.35°C
```

### Taupunkt Td(T, RH)

```
gamma(T, RH) = ln(RH / 100) + (17.625 * T) / (243.04 + T)
Td = (243.04 * gamma) / (17.625 - gamma)   [°C]
```

### Jinja2-Implementation

```jinja2
{% set a = 17.625 %}
{% set b = 243.04 %}
{% set gamma = (rh / 100) | log + (a * t) / (b + t) %}
{{ ((b * gamma) / (a - gamma)) | round(1) }}
```

---

## 2. Absolute Feuchte

### Formel

```
AH = (2.1674 * Es(T) * RH) / (T + 273.15)   [g/m³]

2.1674 = Mw / R = 18.016 g/mol / 8.314 J/(mol·K)
```

### Jinja2-Implementation

```jinja2
{% set es = 6.112 * e ** ((17.67 * t) / (243.5 + t)) %}
{{ ((2.1674 * es * rh) / (t + 273.15)) | round(2) }}
```

---

## 3. Lueftungsentscheidung

### Physikalisch korrekte Regel

```
Lueften sinnvoll WENN ALLE erfuellt:
  1. AH_innen > AH_aussen + Hysterese   (trockene Luft kommt rein)
  2. T_aussen > T_min (typ. 3°C)        (Frostschutz)
  3. T_aussen < T_innen                  (Sommerfalle vermeiden)

NICHT lueften WENN mindestens eines:
  1. AH_aussen >= AH_innen              (Luft draussen feuchter)
  2. T_aussen > T_innen                 (warme Luft kondensiert im Keller)
  3. Max-Laufzeit erreicht              (typ. 2h)
```

### Warum NICHT relative Feuchte?

```
Relative Feuchte ist TEMPERATURABHAENGIG:
  20°C, 80% RH = 13.8 g/m³ (wenig Wasser)
  25°C, 80% RH = 18.4 g/m³ (viel Wasser)

Vergleich relativer Feuchte bei verschiedenen Temperaturen
fuehrt zu FALSCHEN Lueftungsentscheidungen.

Absolute Feuchte (g/m³) ist temperaturUNabhaengig
→ korrekter Vergleich.
```

---

## 4. Schimmelrisiko

### Formel

```
Kritisch: Td_Raumluft > T_Wandoberflaeche
→ Kondensation auf der Wand → Schimmelnaehrboden

Faustregel: RH an Oberflaeche > 80% → Schimmelgefahr

Mold Indicator (HA built-in):
  humidity_surface = RH_room * Es(T_room) / Es(T_outdoor)
  Wenn > 70%: Warnung
  Wenn > 80%: Kritisch
```

---

## 5. Taupunkt-Komfortzonen

```
< 10.0°C   → Trocken (Dry)
             Heizungsluft, evtl. zu trocken fuer Schleimhaeute.
             Massnahme: Luftbefeuchter erwaegen.

10.0-12.8°C → Angenehm (Pleasant)
             Ideal — angenehmes Raumklima.
             Keine Massnahme noetig.

12.8-15.5°C → Komfortabel (Comfortable)
             Normal — leicht feucht, regelmaessig lueften.

15.5-18.4°C → Schwuel (Sticky)
             Lueften wenn Aussen-Taupunkt niedriger.
             Oder: Klimaanlage / Entfeuchter.

> 18.4°C   → Drueckend (Muggy)
             Dringend lueften oder entfeuchten.
             Schimmelrisiko pruefen!

Quelle: ASHRAE + V5.0 Dew Point Climate Control (Community)
```

---

## 6. TPI-Heizregelung (Time Proportional Integral)

### Formel

```
on_percent = coef_int * (T_soll - T_raum) + coef_ext * (T_soll - T_aussen)

coef_int = 0.6  (Default, Proportionalanteil Innentemperatur)
coef_ext = 0.01 (Default, Kompensationsanteil Aussentemperatur)

Ergebnis: 0.0 (aus) bis 1.0 (voll an)
Zyklus: typ. 15 Minuten
  Einschaltdauer = on_percent * Zyklusdauer

Tuning:
  Zu schwach → coef_ext erhoehen
  Ueberschwingt → coef_ext senken
  Zu langsam → coef_int erhoehen
  Oszilliert → coef_int senken
```

### Beispiel

```
Soll=21°C, Raum=19°C, Aussen=5°C
  = 0.6 * 2 + 0.01 * 16 = 1.2 + 0.16 = 1.36 → clamped zu 1.0 (100%)

Soll=21°C, Raum=20.5°C, Aussen=10°C
  = 0.6 * 0.5 + 0.01 * 11 = 0.3 + 0.11 = 0.41 (41% Duty-Cycle)
  → Bei 15min Zyklus: 6.15min EIN, 8.45min AUS
```

### Anwendung in HA

```
Fuer Heizungen die KEIN climate-Entity haben (nur switch):
  1. Template-Sensor berechnet on_percent
  2. Timer startet: duration = on_percent * 15min
  3. Timer abgelaufen → switch.turn_off
  4. 15min Timer startet (Zyklusende)
  5. Zyklusende → switch.turn_on, neuer on_percent berechnen
```

---

## 7. Heizkurven-Berechnung

### Witterungsgefuehrte Vorlauf-Regelung

```
T_vorlauf = T_soll + (T_soll - T_aussen) * Heizkurven_Steilheit

Steilheit: 0.3 (gut isoliert) bis 2.0 (schlecht isoliert)
Default: 1.0

Beispiel (Steilheit 1.0):
  T_soll=21°C, T_aussen=0°C → T_vorlauf = 21 + (21-0) * 1.0 = 42°C
  T_soll=21°C, T_aussen=10°C → T_vorlauf = 21 + (21-10) * 1.0 = 32°C
  T_soll=21°C, T_aussen=-10°C → T_vorlauf = 21 + (21-(-10)) * 1.0 = 52°C

Begrenzung: T_vorlauf max = 55°C (Fussbodenheizung) oder 70°C (Radiator)
```

---

## 8. Sonnenstand fuer Beschattung

### Azimut-Bereiche nach Himmelsrichtung

```
Nord:      340-20°    (selten Blendung)
Nordost:   20-70°
Ost:       70-110°    (Morgensonne)
Suedost:   110-160°
Sued:      160-200°   (Mittagssonne)
Suedwest:  200-250°   (staerkste Blendung nachmittags)
West:      250-290°   (Abendsonne)
Nordwest:  290-340°
```

### Elevation nach Jahreszeit (ca. 52°N, Hamburg)

```
Sommer-Sonnenwende: max. ~61° Elevation
Fruehlings-/Herbst-Tagundnachtgleiche: max. ~38°
Winter-Sonnenwende: max. ~15°

Beschattungs-Schwelle: typ. 15-25° Elevation
  Sommer: erst ab 15-20° (Sonne steht hoch)
  Winter: ab 5-10° (Sonne steht tief, blendet frueher)
```
