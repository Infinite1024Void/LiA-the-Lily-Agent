#!/usr/bin/env python3
"""
lia_ccu_entity_match.py
Serial-basiertes Entity-Matching: CCU Serial:Kanal → HA Entity-ID.

Der Schlüssel zur automatischen Migration.
Ohne das ist jeder Schritt manuell. Mit dem ist alles ab Phase 3 automatisierbar.

Mapping-Kette:
  CCU-Seite:  Geräteadresse (Serial) + Kanal-Nummer + Datenpunkt
  HA-Seite:   device_registry (Serial → device_id) → entity_registry (device_id → entities)

Usage:
  matcher = EntityMatcher()                    # lädt HA Registries
  entities = matcher.match("000A1B2C3D")       # alle Entities für dieses Gerät
  entity = matcher.match_channel("000A1B2C3D", 5)  # Entities für Kanal 5
  entity = matcher.match_dp("000A1B2C3D", 5, "SET_POINT_TEMPERATURE")  # exakte Entity

  # Inventory
  inv = matcher.ha_inventory()                 # was hat HA schon?
"""
from __future__ import annotations

import json
import re
from pathlib import Path


# ── HA Storage Paths ─────────────────────────────────────────────────────────

DEVICE_REGISTRY = Path("/config/.storage/core.device_registry")
ENTITY_REGISTRY = Path("/config/.storage/core.entity_registry")
CONFIG_ENTRIES = Path("/config/.storage/core.config_entries")
AUTOMATIONS_FILE = Path("/config/automations.yaml")


class EntityMatcher:
    """Serial-basiertes Matching von CCU-Geräten zu HA-Entities."""

    def __init__(
        self,
        device_registry_path: Path = DEVICE_REGISTRY,
        entity_registry_path: Path = ENTITY_REGISTRY,
        config_entries_path: Path = CONFIG_ENTRIES,
    ):
        self._dev_reg_path = device_registry_path
        self._ent_reg_path = entity_registry_path
        self._cfg_entries_path = config_entries_path

        # Indexes — built on first access
        self._hmip_entry_ids: set[str] = set()
        self._devices: dict[str, dict] = {}         # serial → device_info
        self._entities: dict[str, list[dict]] = {}   # device_id → [entity_info]
        self._serial_to_devid: dict[str, str] = {}   # serial → device_id
        self._loaded = False

    def _ensure_loaded(self) -> None:
        if self._loaded:
            return
        self.load_errors: list[str] = []
        self._load_config_entries()
        self._load_device_registry()
        self._load_entity_registry()
        self._loaded = True

    # ── Loaders ──────────────────────────────────────────────────────────────

    def _load_config_entries(self) -> None:
        """Find all homematicip_local config entry IDs."""
        if not self._cfg_entries_path.exists():
            return
        try:
            data = json.loads(self._cfg_entries_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        storage = data.get("data") or {}
        for entry in storage.get("entries") or []:
            if entry.get("domain") == "homematicip_local" and entry.get("entry_id"):
                self._hmip_entry_ids.add(entry.get("entry_id"))

    def _load_device_registry(self) -> None:
        """Build serial → device mapping from HA device registry."""
        if not self._dev_reg_path.exists():
            return
        try:
            data = json.loads(self._dev_reg_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as e:
            self.load_errors.append(f"device_registry: {e}")
            return
        storage = data.get("data") or {}
        devices = storage.get("devices") or []

        for dev in devices:
            # Nur Geräte die zu einer homematicip_local config_entry gehören
            dev_entries = set(dev.get("config_entries", []))
            if not dev_entries & self._hmip_entry_ids:
                continue

            device_id = dev.get("id", "")
            # Identifier: [["homematicip_local", "SERIAL"]] oder
            #             [["homematicip_local", "SERIAL@INTERFACE"]]
            serial = self._extract_serial(dev.get("identifiers", []))
            if not serial:
                continue

            dev_info = {
                "device_id": device_id,
                "serial": serial,
                "name": dev.get("name_by_user") or dev.get("name", ""),
                "model": dev.get("model", ""),
                "manufacturer": dev.get("manufacturer", ""),
                "area_id": dev.get("area_id", ""),
                "config_entry_id": (dev_entries & self._hmip_entry_ids).pop() if dev_entries & self._hmip_entry_ids else "",
            }

            # Serial normalisieren (uppercase, ohne @interface)
            serial_norm = serial.upper()
            self._devices[serial_norm] = dev_info
            self._serial_to_devid[serial_norm] = device_id

    def _load_entity_registry(self) -> None:
        """Build device_id → entities mapping from HA entity registry."""
        if not self._ent_reg_path.exists():
            return
        try:
            data = json.loads(self._ent_reg_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as e:
            self.load_errors.append(f"entity_registry: {e}")
            return
        storage = data.get("data") or {}
        entities = storage.get("entities") or []

        for ent in entities:
            device_id = ent.get("device_id", "")
            if not device_id:
                continue
            # Nur Entities die zu hmip-Devices gehören
            if device_id not in {d["device_id"] for d in self._devices.values()}:
                continue

            entity_id = ent.get("entity_id") or ""
            ent_info = {
                "entity_id": entity_id,
                "unique_id": ent.get("unique_id") or "",
                "platform": ent.get("platform") or "",
                "device_id": device_id,
                "original_name": ent.get("original_name") or "",
                "name": ent.get("name"),  # User-Override, kann None sein
                "disabled_by": ent.get("disabled_by"),
                "area_id": ent.get("area_id") or "",
                "domain": entity_id.split(".")[0] if "." in entity_id else "",
            }

            # Kanal + Datenpunkt aus unique_id extrahieren
            channel, dp_name = self._parse_unique_id(ent_info["unique_id"])
            ent_info["channel"] = channel
            ent_info["datapoint"] = dp_name

            if device_id not in self._entities:
                self._entities[device_id] = []
            self._entities[device_id].append(ent_info)

    @staticmethod
    def _extract_serial(identifiers: list) -> str:
        """Extract serial from device identifiers list.

        Formats:
          [["homematicip_local", "000A1B2C3D"]]
          [["homematicip_local", "000A1B2C3D@HmIP-RF"]]
        """
        for idf in identifiers or []:
            if isinstance(idf, list) and len(idf) >= 2:
                if idf[0] == "homematicip_local":
                    addr = str(idf[1])
                    # Strip @interface suffix
                    if "@" in addr:
                        addr = addr.split("@")[0]
                    return addr.upper()
        return ""

    @staticmethod
    def _parse_unique_id(unique_id: str) -> tuple[int | None, str]:
        """Parse channel number and datapoint from entity unique_id.

        Formats:
          "homematicip_local_000A1B2C3D:5_SET_POINT_TEMPERATURE"
          "homematicip_local_000A1B2C3D_5_TEMPERATURE"
          Variations with hyphens, underscores etc.
        """
        if not unique_id:
            return None, ""

        # Pattern: serial:channel_datapoint or serial_channel_datapoint
        # Try colon format first (most common)
        m = re.search(r'([A-Za-z0-9]{8,14}):(\d+)[_\-](.+)$', unique_id)
        if m:
            return int(m.group(2)), m.group(3)

        # Try underscore format: ...SERIAL_CHANNEL_DP
        m = re.search(r'([A-Za-z0-9]{8,14})[_\-](\d+)[_\-](.+)$', unique_id)
        if m:
            return int(m.group(2)), m.group(3)

        return None, ""

    # ── Public API ───────────────────────────────────────────────────────────

    def match(self, serial: str) -> dict | None:
        """Alle Infos zu einem CCU-Gerät: Device + alle Entities.

        Returns:
            {device: {...}, entities: [{entity_id, domain, channel, datapoint, ...}]}
            oder None wenn nicht gefunden.
        """
        self._ensure_loaded()
        serial = serial.upper()

        dev = self._devices.get(serial)
        if not dev:
            return None

        entities = self._entities.get(dev["device_id"], [])
        return {
            "device": dev,
            "entities": sorted(entities, key=lambda e: (e.get("channel") or 999, e["entity_id"])),
        }

    def match_channel(self, serial: str, channel: int) -> list[dict]:
        """Alle Entities für ein CCU-Gerät + Kanal."""
        result = self.match(serial)
        if not result:
            return []
        return [e for e in result["entities"] if e.get("channel") == channel]

    def match_dp(self, serial: str, channel: int, datapoint: str) -> dict | None:
        """Exakte Entity für Serial + Kanal + Datenpunkt."""
        entities = self.match_channel(serial, channel)
        dp_upper = datapoint.upper()
        for e in entities:
            if (e.get("datapoint") or "").upper() == dp_upper:
                return e
        return None

    def match_entity_id(self, serial: str, channel: int, datapoint: str) -> str | None:
        """Shortcut: gibt nur die entity_id zurück oder None."""
        ent = self.match_dp(serial, channel, datapoint)
        return ent["entity_id"] if ent else None

    def all_devices(self) -> dict[str, dict]:
        """Alle gematchten HmIP-Devices."""
        self._ensure_loaded()
        return dict(self._devices)

    def match_rate(self, ccu_serials: list[str]) -> dict:
        """Match-Rate berechnen: wie viele CCU-Geräte haben HA-Entities?

        Args:
            ccu_serials: Liste von CCU-Geräteadressen

        Returns:
            {total, matched, unmatched, rate, unmatched_serials}
        """
        self._ensure_loaded()
        matched = []
        unmatched = []
        for s in ccu_serials:
            result = self.match(s)
            if result and result["entities"]:
                matched.append(s)
            else:
                unmatched.append(s)

        total = len(ccu_serials)
        return {
            "total": total,
            "matched": len(matched),
            "unmatched": len(unmatched),
            "rate": len(matched) / total if total > 0 else 0.0,
            "unmatched_serials": unmatched,
        }

    # ── HA Inventory ─────────────────────────────────────────────────────────

    def ha_inventory(self) -> dict:
        """Was hat HA schon? Überblick über alle hmip-Entities nach Domain."""
        self._ensure_loaded()

        by_domain: dict[str, int] = {}
        all_entities: list[dict] = []

        for dev_entities in self._entities.values():
            for ent in dev_entities:
                domain = ent.get("domain", "unknown")
                by_domain[domain] = by_domain.get(domain, 0) + 1
                all_entities.append(ent)

        return {
            "total_devices": len(self._devices),
            "total_entities": len(all_entities),
            "by_domain": dict(sorted(by_domain.items())),
            "devices": self._devices,
        }

    def ha_automations_referencing(self, serial: str) -> list[str]:
        """Prüfe ob eine CCU-Adresse in HA automations.yaml referenziert wird."""
        if not AUTOMATIONS_FILE.exists():
            return []
        content = AUTOMATIONS_FILE.read_text(encoding="utf-8", errors="replace")
        serial_upper = serial.upper()
        serial_lower = serial.lower()

        matches = []
        # Suche nach Serial in automations (case-insensitive)
        for line_no, line in enumerate(content.split("\n"), 1):
            if serial_upper in line.upper():
                matches.append(f"L{line_no}: {line.strip()[:100]}")
        return matches

    # ── Mapping Table ────────────────────────────────────────────────────────

    # build_mapping_table entfernt — war unreferenziert (Dead Code, Gemini Review 2026-04-05)


# ── Standalone Test ──────────────────────────────────────────────────────────

def main() -> None:
    """Standalone: zeigt Matching-Übersicht."""
    import sys

    matcher = EntityMatcher()
    inv = matcher.ha_inventory()

    print("=" * 60)
    print("  HmIP Entity Matcher — HA Inventory")
    print("=" * 60)
    print(f"\n  Geräte:   {inv['total_devices']}")
    print(f"  Entities: {inv['total_entities']}")
    print(f"\n  Nach Domain:")
    for domain, count in inv["by_domain"].items():
        print(f"    {domain:25s} {count}")

    # Wenn Serial als Argument: Detail anzeigen
    if len(sys.argv) > 1:
        serial = sys.argv[1]
        print(f"\n{'=' * 60}")
        print(f"  Match für: {serial}")
        print(f"{'=' * 60}")
        result = matcher.match(serial)
        if result:
            dev = result["device"]
            print(f"\n  Device: {dev['name']} ({dev['model']})")
            print(f"  Area:   {dev['area_id'] or '—'}")
            print(f"\n  Entities:")
            for ent in result["entities"]:
                ch = str(ent.get("channel") or "?")
                dp = ent.get("datapoint") or "?"
                print(f"    Ch{ch:>3s}  {ent['entity_id']:45s}  {dp}")
        else:
            print(f"\n  Nicht gefunden in HA device_registry.")

    print()


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"Fehler: {e}", file=__import__("sys").stderr)
        __import__("sys").exit(1)
