# FSM Domain-Katalog

Normative Erweiterung des HA-FSM Engineering Standard v0.9.1.
Jede Domain-Datei definiert:
- Zustandsmodell (States + Transitions)
- Uebergangstabelle
- Reconciliation-Matrix (HA-Restart)
- Helper-Set
- Domain-spezifische Anti-Patterns
- FIL-Level-Empfehlung

## Domains

| Datei | Domain | States | Empfohlenes Level |
|-------|--------|--------|-------------------|
| heating_fsm.md | Heizung | 7 | L1-L2 |
| cover_fsm.md | Rollladen/Beschattung | 7 | L1-L2 |
| appliance_fsm.md | Geraete (Waschmaschine etc.) | 6 | L1 |
| alarm_fsm.md | Sicherheit/Alarm | 6 | L1-L5 |
| occupancy_fsm.md | Raumbelegung | 3 | L0-L1 |
| ventilation_fsm.md | Lueftung/Klima | 4 | L0-L1 |
| energy_fsm.md | PV/Energie | 4 | L0-L1 |
