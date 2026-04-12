# LIA Guardian Principles — lily-agent Designrichtlinien
<!-- Normatives Referenzdokument | lily-agent Guardian Principles | LLM-optimiert -->
<!-- MUST/SHOULD/MAY gemaess RFC 2119 -->

## Zweck

Dieses Dokument definiert die nicht-verhandelbaren Designprinzipien des lily-agent.
Jede Implementierungsentscheidung MUSS gegen diese Prinzipien geprueft werden.
Widersprueche zu diesen Prinzipien sind Release-Blocker.

---

## P-01 — Guardian-DNA: Fail-Closed

**Regel:** Das System MUSS bei Unsicherheit verweigern, nicht durchlassen.

- Fehlende SHA256SUMS → ABBRUCH, kein Warn-und-Weiter
- Nicht verifizierbarer Hash → ABBRUCH
- Backup-Fehler bei destruktivem Pfad → ABBRUCH
- Kein Fallback auf "trust anyway"

**Verletzungsbeispiel:** `--dangerously-skip-permissions` ist architektonisch inakzeptabel.

---

## P-02 — RETIRED

~~Trust Anchor Placement~~

Gestrichen: `/etc/` ist RAM-Overlay in HAOS — nach jedem Reboot weg. Stattdessen: CLAUDE.md-Drift wird durch SHA256-Vergleich erkannt und blockiert install.sh + reinstall.sh fail-closed.

**Bekannte Limitation:** Der Drift-Check ist ein Konsistenz-Check, kein externer Trust-Anchor. CLAUDE.md und CLAUDE.md.release liegen beide in /config. Ein Angreifer mit /config-Schreibzugriff kann beide zusammen austauschen. In HAOS gibt es keinen persistenten Speicher außerhalb von /config — ein externer Trust-Anchor ist architekturbedingt nicht möglich. Das Risiko wird akzeptiert, weil ein Angreifer mit /config-Zugriff ohnehin die gesamte HA-Konfiguration kontrolliert.

---

## P-03 — Manifest-Verifikation (Konsistenz-Check)

**Manifest-basierte Reinstall-Verifikation.**

`reinstall.sh` warnt wenn `manifest.sha256` fehlt oder die Verifikation Abweichungen zeigt, fährt aber mit dem Restore fort. Das Manifest ist ein Konsistenz-Check (install.sh erstellt, reinstall.sh verifiziert) — es erkennt Korruption und versehentliche Änderungen, blockiert aber nicht den Restore. Kein Schutz gegen gezieltes Tampering bei /config-Schreibzugriff.

---

## P-04 — Pfadtrennung

**Regel:** Schreiben in `/config/` MUSS durch `ha core check` abgesichert sein.

- Kein unkontrollierter Schreibzugriff auf HA-Konfiguration
- Cleanup-Operationen mit Bestaetigung vor destruktiven Pfaden

---

## P-05 — Human-in-the-Loop

**Regel:** LIA schreibt nie von sich aus in produktive HA-Konfiguration. Jeder Write braucht einen User-Auftrag.

- Der User-Auftrag IST der Human in the Loop. Keine zusätzliche Rückfrage nach explizitem Auftrag.
- User sagt explizit wohin → Backup, schreiben, bestätigen.
- LIA entscheidet das Ziel selbst → kurze Frage: "Schreibe in X?" Ja/Nein.
- Immer Backup vor Write.
- Keine mehrstufigen Bestätigungsschleifen, keine Absicherungs-Prosa.
- Lesende Operationen brauchen keine Genehmigung.

---

## P-06 — Versions-Konsistenz

**Regel:** Versionierte Kern-Artefakte MUESSEN dieselbe Version tragen.

Geprueft:
- `lily-agent` Binary (`VERSION=`)
- `installed_version` in STATE_DIR

Drift ist ein Release-Blocker.

---

## P-08 — SHA256-Verifikation vor Installation

**Regel:** Jede heruntergeladene Datei MUSS vor Ausfuehrung gegen SHA256SUMS geprueft werden.

- Zweck: Download-Integritaet (Transport-Schutz)
  Erkennt beschaedigte Downloads und manipulierte Release-Artefakte
- NICHT: Runtime-Verifikation (P-03 best-effort, nicht Sicherheitsgarantie)
- NICHT: Manifest-Funktion (P-02 RETIRED)
- Pruefung: `sha256sum -c SHA256SUMS` nach Download
- Fehlschlag → ABBRUCH, keine Installation

---

## P-09 — RETIRED

~~/etc/ ist volatil in HAOS~~

Gestrichen: War Konsequenz des alten P-02 Trust-Anchor-Konzepts. Nicht mehr relevant seit P-03 als fail-closed Manifest-Verifikation implementiert ist.

---

## P-10 — Security Theater Check

**Regel:** Jede Sicherheitsmassnahme MUSS gegen das reale HAOS-Bedrohungsmodell bewertet werden.

Reales Bedrohungsmodell:
- Fehlgeleiteter LLM-Output der unkontrolliert schreibt
- Fehlerhafte Automation die HA-Konfiguration ueberschreibt
- Versehentliche LIA-Aktion ohne Nutzer-Approval
- Add-on mit /config-Schreibzugriff das Policy oder CLAUDE.md manipuliert

Nicht im Bedrohungsmodell:
- Root-Kompromittierung des Host-Systems
- Netzwerkangriffe von aussen
- Externer Angreifer mit Shell-Zugang (der haette schon alles)

Massnahmen die nur gegen nicht-reale Bedrohungen schuetzen: ABLEHNEN.

**ADR Bash(*):** Die breite Bash-Erlaubnis in settings.json ist bewusst. LIA muss flexibel HA-Services aufrufen, Supervisor-API nutzen und Diagnose-Befehle ausfuehren.

Schutzmodell (write_safety, nicht security):
- CLAUDE.md Verhaltensregeln steuern LIA als Soldat: Befehle ausfuehren, destruktive Aktionen verweigern
- settings.json Deny-Blacklist faengt die haeufigsten gefaehrlichen Schreibbefehle ab (Best-Effort, nicht lueckenlos — `echo >` oder `python3 -c "open()"` werden nicht erfasst)
- P-05 Human-in-the-Loop: LIA schreibt nur auf User-Auftrag
- `lia yaml-write` ist der kontrollierte Schreibkanal: Backup, Validate, Rollback
- `lia can-edit` prueft die effektive Policy und kommuniziert Bash-Surface als CAUTION

Das ist kein Schutz gegen einen /config-Angreifer. Das ist Schutz gegen versehentliche Eigenfehler des Agenten.

---

## P-11 — Self-Validating Install

**Regel:** install.sh und reinstall.sh MUESSEN am Ende selbst pruefen ob die Installation funktioniert.

- Binary vorhanden + ausfuehrbar
- settings.json vorhanden + parsbar
- CLAUDE.md vorhanden + kein Drift
- Alle Commands + Libs vorhanden
- Kein separater Diagnose-Befehl noetig (optional: `lia health`)

---

## Gestrichen

- **P-07** (Keine hardcodierten Versionstrings in Templates) — gestrichen
- **P-02** (Trust Anchor /etc/) — /etc/ volatil, ersetzt durch CLAUDE.md-Drift-Check
- **P-09** (/etc/-Schutz) — Konsequenz des alten P-02

---

## Pruefmatrix fuer Release-Entscheidungen

| Kriterium                          | Muss erfuellt sein |
|------------------------------------|-------------------|
| Alle SHA256-Checks gruen            | MUST (P-08)      |
| Versions-Matrix konsistent          | MUST (P-06)      |
| Kein `--dangerously-skip-permissions` | MUST (P-01)   |
| Normative Docs ausserhalb `/config/`| MUST             |
| Fail-Closed bei Hash-Fehler         | MUST (P-01)      |
| Self-Validation in install/reinstall | MUST (P-11)     |
| Destruktive Ops nur mit SUPERVISOR_TOKEN | MUST        |
| Write-Commands nur im Terminal (CLAUDECODE-Guard) | MUST |

---

*LIA Guardian Principles · lily-agent · SmarthomeLily · GPL v3*
