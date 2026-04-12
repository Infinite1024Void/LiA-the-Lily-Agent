# Einstieg — Erste Schritte mit LIA

## Was ist LIA?

lily-agent (LIA) ist ein Home Assistant Add-on. Es verbindet Claude (KI) mit deinem Smart Home. Du beschreibst in natuerlicher Sprache was du willst — Claude und LIA setzen es um.

**Du tippst keine Befehle.** Du schreibst Claude z.B.:
- "Wie sieht mein System aus?"
- "Ich will eine Automation fuer das Flurlicht"
- "Pruef mal ob alles gesund ist"
- "Migriere meine CCU-Programme"

Claude nutzt die LIA-Werkzeuge automatisch im Hintergrund.

---

## Nach der Installation

### 1. System kennenlernen

Claude fuehrt `lia kennen` aus — analysiert alle Entities, Integrationen, Areas und gibt dir einen Ueberblick.

### 2. Gesundheitscheck

Claude nutzt `lia health` — prueft ob alles laeuft, findet Probleme.

### 3. Etwas bauen

Je nachdem was du willst:

**Automation erstellen:**
> "Mach mir eine Automation: Flurlicht an bei Bewegung, aus nach 3 Minuten"

Claude nutzt `lia fsm scaffold` und erstellt eine passende Automation.

**Heizungs-Dashboard einrichten:**
> "Richte mein Heizungs-Dashboard ein"

Claude nutzt `lia heating card setup` — scannt Heizgruppen, baut Dashboard und Cards.

**CCU-Programme migrieren:**
> "Ich will meine CCU-Programme nach HA migrieren"

Claude nutzt `lia ccu migrate start` — fuehrt dich Schritt fuer Schritt durch die Migration.

**System aufraeumen:**
> "Raeum mal auf — tote Entities, ungenutzte Helpers"

Claude nutzt `lia cleanup scan` und zeigt was bereinigt werden kann.

---

## Drei Wege

| Weg | Fuer wen | Einstieg |
|---|---|---|
| A — Analyse | Alle | "Wie sieht mein System aus?" |
| B — Automation | HA-Nutzer | "Bau mir eine Automation fuer..." |
| C — CCU-Migration | HomeMatic-Nutzer | "Migriere meine CCU-Programme" |

---

## Tipps

- **Natuerliche Sprache:** Schreib wie du willst — DE oder EN, kurz oder ausfuehrlich
- **Schrittweise:** LIA fragt nach wenn etwas unklar ist
- **Sicher:** LIA fragt vor jedem Write-Vorgang um Erlaubnis
- **Rueckgaengig:** `lia cleanup trash` hat einen Papierkorb

---

## Weiterfuehrend

- [Befehle](Befehle) — Vollstaendige Befehlsreferenz
- [FAQ](FAQ-Troubleshooting) — Haeufige Fragen

---

*lily-agent · smarthomelily · GPL v3*
