# Muster-Qualitätsstatus

> Ehrliche Inventur. Kein Muster geht raus das nicht CG-geprüft ist.
> Stand: 2026-04-06 Nacht-Sprint

## Legende

| Status | Bedeutung |
|--------|-----------|
| ✅ PRODUKTIONSREIF | CG adversarial reviewed + alle Findings gefixt |
| 🔍 IN REVIEW | CG prüft gerade |
| 📝 ENTWURF | Gebaut, noch nicht reviewed |
| 🆕 NEU | Im Nacht-Sprint gebaut, CG-Review pending |

## Kern-FSMs (L1/L2) — Das Herzstück

| Muster | Status | CG-Runden |
|--------|--------|-----------|
| heizung_l1_radiator_fsm | ✅ | 3x (2x rebuilt) |
| cover_l1_shading_fsm | ✅ | 2x (rebuilt) |
| geraete_l1_appliance_fsm | ✅ | 2x (rebuilt) |
| sicherheit_l1_alarm_fsm | ✅ | 2x (rebuilt) |
| heizung_l2_multizone_fsm | 🔍 | Batch 1 |
| cover_l2_multi_condition_fsm | 🔍 | Batch 1 |
| energie_l1_battery_dispatch_fsm | 🔍 | Batch 1 |
| energie_l1_tarif_steuerung | 🔍 | Batch 1 |
| klima_l1_comfort_fsm | 🔍 | Batch 1 |
| klima_l1_ir_climate_tracker | 🔍 | Batch 1 |
| licht_l1_scene_time_fsm | 🔍 | Batch 1 |
| licht_l2_motion_light_fsm | ✅ | 1x |
| anwesenheit_l1_bayesian_occupancy | 🔍 | Batch 1 |
| anwesenheit_l1_house_mode_fsm | 🔍 | Batch 1 |
| logik_l1_house_mode_reactor | 🔍 | Batch 2 |
| heizung_l1_fbh_predictive | 🔍 | Nacht-Sprint CG |

## L0 Muster — Solide Basis

| Muster | Status | CG-Runden |
|--------|--------|-----------|
| licht_l0_motion_light | ✅ | 2x |
| licht_l0_motion_light_lux | ✅ | 2x |
| licht_l0_sunset_light | ✅ | 1x |
| licht_l0_wakeup_sunrise | ✅ | 2x |
| licht_l0_vacation_replay | ✅ | 2x |
| licht_l0_closet_door | ✅ | 1x |
| licht_l0_adaptive_brightness | 🔍 | Nacht-Sprint CG |
| licht_l0_media_dim | 🔍 | Nacht-Sprint CG |
| heizung_l0_schedule_presence | ✅ | 1x |
| heizung_l0_window_climate_off | ✅ | 2x |
| heizung_l0_window_detect_temp | ✅ | 2x |
| heizung_l0_window_frost_protect | ✅ | 2x |
| heizung_l0_boiler_demand | 🔍 | Batch 2 |
| heizung_l0_fbh_experiment | 🔍 | Nacht-Sprint CG |
| heizung_l0_fbh_cooling | 🔍 | Nacht-Sprint CG (Magnus fixed) |
| cover_l0_schedule_sun | ✅ | 1x |
| cover_l0_rain_wind_protect | ✅ | 1x |
| cover_l0_garage_gate | ✅ | 2x |
| cover_l0_frost_protect | 🔍 | Batch 2 |
| lueftung_l0_basement_dewpoint | ✅ | 3x (CG: Koeffizienten) |
| lueftung_l0_bathroom_humidity_fan | ✅ | 2x |
| lueftung_l0_humidity_diff_fan | ✅ | 2x |
| lueftung_l0_garden_irrigation | 🔍 | Nacht-Sprint CG |
| geraete_l0_appliance_finish | ✅ | 2x |
| geraete_l0_standby_detect | ✅ | 1x |
| geraete_l0_smart_start_pv | 🔍 | Nacht-Sprint CG |
| geraete_l0_3d_printer_monitor | 🔍 | Batch 2 |
| geraete_l0_fridge_freezer_alert | 🔍 | Nacht-Sprint CG |
| batterie_l0_low_battery_scan | ✅ | 2x |
| batterie_l0_contact_left_open | ✅ | 2x |
| batterie_l0_offline_detect | ✅ | 2x |
| sicherheit_l0_water_leak | ✅ | 1x |
| sicherheit_l0_smoke_fire | ✅ | 1x |
| sicherheit_l0_flood_auto_shutoff | 🔍 | Batch 2 |
| sicherheit_l0_lock_night | 🔍 | Nacht-Sprint CG |
| energie_l0_pv_excess | ✅ | 2x |
| energie_l0_power_anomaly | ✅ | 1x |
| energie_l0_ev_charge_control | 🔍 | Nacht-Sprint CG |
| anwesenheit_l0_home_away | ✅ | 2x |
| anwesenheit_l0_room_occupancy | ✅ | 2x |
| anwesenheit_l0_circadian_light | ✅ | 1x |
| anwesenheit_l0_welcome_goodbye | 🔍 | Batch 2 |
| notification_l0_actionable | ✅ | 2x |
| notification_l0_camera_snapshot | ✅ | 2x |
| notification_l0_zone_enter_leave | ✅ | 1x |
| system_l0_backup_rotation | ✅ | 2x |
| system_l0_update_notify | ✅ | 1x |
| system_l0_ha_health_monitor | 🔍 | Batch 2 |
| remote_l0_button_universal | ✅ | 1x |
| medien_l0_tts_doorbell | 🔍 | Nacht-Sprint CG |
| kalender_l0_muellabfuhr | ✅ | 1x |
| kalender_l0_calendar_notify | ✅ | 1x |
| gesundheit_l0_medication_reminder | 🔍 | Nacht-Sprint CG |
| logik_l0_entity_sync | ✅ | 1x |
| logik_l0_scene_toggle | ✅ | 1x |

## Resilience-Muster (NEU — Nacht-Sprint v1.1)

| Muster | Status | Beschreibung |
|--------|--------|-------------|
| system_l0_sensor_watchdog | 🔍 | Multi-Sensor Health: Offline→Warning, 3+→Critical |
| system_l0_zigbee_mesh_monitor | 🔍 | Zigbee-Mesh Health + D-13 Recovery |
| system_l0_internet_monitor | 🔍 | Internet-/Cloud-Ausfall + Degraded Hints |
| system_l0_battery_death_detector | 🔍 | Batterie Low/Critical/Probable-Death |
| system_l0_ha_update_breakage | 🔍 | Pre/Post-Update Health Check |
| helper_sensor_redundancy | 🔍 | Multi-Source Median + Fallback-Kette |
| helper_external_override | 🔍 | App/Voice Override → Timer → Schedule |
| helper_button_bridge | 🔍 | ZHA/Z2M/HmIP/deCONZ Normalisierer |
| helper_cross_domain_priority | 🔍 | Safety>Security>Protection>Comfort Matrix |

## Helper — Infrastruktur

| Muster | Status |
|--------|--------|
| helper_template_dewpoint | ✅ CG-korrigiert |
| helper_template_absolute_humidity | ✅ CG-korrigiert |
| helper_template_comfort_zone | ✅ |
| helper_derivative_sensor | ✅ |
| helper_hysteresis_binary | ✅ |
| helper_fsm_debug_sensor | 🔍 Nacht-Sprint CG |
| helper_thermal_inertia | 🔍 Batch 2 |
| helper_heating_degree_days | 🔍 Batch 2 |
| helper_wp_efficiency | 🔍 Batch 2 |

## Dashboard-Cards

| Card | Status |
|------|--------|
| licht_dashboard_card | 🔍 Reviewed: OK (color-Template = Referenz fuer Claude) |
| heizung_dashboard_card | 🔍 OK |
| anwesenheit_dashboard_card | 🔍 OK |
| cover_dashboard_card | 🔍 OK |
| geraete_dashboard_card | 🔍 OK |
| lueftung_dashboard_card | 🔍 OK |
| sicherheit_dashboard_card | 🔍 OK |

**Hinweis:** Tile Card `color` Feld unterstützt kein Jinja2 nativ.
Die Templates zeigen die LOGIK — Claude adaptiert beim Deployment
(conditional cards, card-mod, oder statische Farben je nach HA-Version).

## FSM Standard

| Dokument | Status |
|----------|--------|
| FSM Standard v1.0 (7 Domains) | ✅ |
| FSM Standard v1.1 Patch | 🔍 Codex reviewing |

## Statistik

| Kategorie | Anzahl | ✅ | 🔍 | Status |
|-----------|--------|-----|-----|--------|
| Kern-FSMs | 16 | 6 | 10 | 62% reviewed |
| L0 Muster | 55 | 36 | 19 | 65% done |
| Resilience | 9 | 0 | 9 | NEU, alle in CG-Review |
| Helper | 9 | 5 | 4 | 56% done |
| Cards | 7 | 0 | 7 | Reviewed (minor issues) |
| **TOTAL** | **96** | **47** | **49** | **49% PRODUKTIONSREIF** |

## Ziel: ALLES auf ✅ vor Launch

Phase 1 (Nacht-Sprint): CG-Review aller neuen + ENTWURF Muster
Phase 2 (Morgen): CG-Findings fixen → re-review
Phase 3 (Abend): Final Check → Push
