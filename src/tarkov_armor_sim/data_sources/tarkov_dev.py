from __future__ import annotations

import json
import re
from datetime import datetime
from email.utils import parsedate_to_datetime
from math import isfinite
from pathlib import Path

import httpx

from ..models import Ammo
from .base import AdapterResult, DataSourceAdapter, FieldProvenance, SourceManifest, utc_now

CATALOG_PATH = Path(__file__).parents[1] / "resources" / "items" / "catalog.json"
REGULAR_ITEMS_URL = "https://json.tarkov.dev/regular/items"
MAX_ITEMS_BYTES = 32 * 1024 * 1024

# These are game values only. The checked-in catalog sets the allowed item set,
# supported calibers, localized names, aliases and reviewed artwork.
FIELDS = {
    "damage": ("damage", 1_000),
    "penetration_power": ("penetrationPower", 200),
    "armor_damage_percent": ("armorDamage", 100),
}
OPTIONAL_FIELDS = {
    "muzzle_velocity": "initialSpeed",
    "fragmentation_chance": "fragmentationChance",
    "ricochet_chance": "ricochetChance",
}


def _number(value: object, item_id: str, field: str, hi: float) -> float:
    if type(value) not in (int, float) or not 0 <= value <= hi or not isfinite(value):
        raise ValueError(f"{item_id}: invalid {field}")
    return float(value)


def _checked_item(
    expected: dict, record: object, revision_date: str,
) -> tuple[Ammo, list[str]]:
    item_id = expected["id"]
    if (
        not isinstance(record, dict)
        or record.get("id") != item_id
        or not isinstance(record.get("types"), list)
        or "ammo" not in record["types"]
    ):
        raise ValueError(f"{item_id}: missing or mismatched approved game item")
    properties = record.get("properties")
    if not isinstance(properties, dict) or properties.get("propertiesType") != "ItemPropertiesAmmo":
        raise ValueError(f"{item_id}: unsupported properties type")

    parsed = expected.copy()
    parsed["source_version"] = f"tarkov.dev-{revision_date}"
    parsed["aliases"] = tuple(parsed.get("aliases", ()))
    facts = []
    for target, (source, maximum) in FIELDS.items():
        parsed[target] = _number(properties.get(source), item_id, source, maximum)
        facts.append(source)
    count = properties.get("projectileCount")
    if type(count) is not int or not 1 <= count <= 64:
        raise ValueError(f"{item_id}: invalid projectileCount")
    parsed["projectile_count"] = count
    facts.append("projectileCount")

    for target, source in OPTIONAL_FIELDS.items():
        if properties.get(source) is None:
            continue  # An omitted optional field does not erase a reviewed value.
        high = 3_000 if target == "muzzle_velocity" else 1
        value = _number(properties[source], item_id, source, high)
        if target == "muzzle_velocity" and value == 0:
            raise ValueError(f"{item_id}: invalid initialSpeed")
        parsed[target] = value
        facts.append(source)
    return Ammo(**parsed), facts


def parse_regular_items(payload: object, catalog: dict, fetched_at: str, revision_date: str):
    """Parse a complete PvP response without promoting unreviewed game identities."""
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), dict):
        raise TypeError("Invalid Tarkov.dev JSON response")
    items = payload["data"].get("items")
    if not isinstance(items, dict):
        raise TypeError("Missing Tarkov.dev item map")
    approved = catalog["ammo"]
    ids = [row["id"] for row in approved]
    if not ids or any(
        not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{24}", value) is None
        for value in ids
    ) or len(ids) != len(set(ids)):
        raise ValueError("Invalid approved game item IDs")
    ammo = []
    provenance = {}
    for row in approved:
        item_id = row["id"]
        normalized, facts = _checked_item(row, items.get(item_id), revision_date)
        ammo.append(normalized)
        keys = {source: target for target, (source, _) in FIELDS.items()}
        keys.update({source: target for target, source in OPTIONAL_FIELDS.items()})
        keys["projectileCount"] = "projectile_count"
        provenance[item_id] = {
            keys[source]: FieldProvenance(
                "tarkov.dev", fetched_at, f"data.items.{item_id}.properties.{source}",
            )
            for source in facts
        }
    return ammo, provenance


def _revision_date(header: str | None, reviewed_version: str, fetched_at: str) -> str:
    if not header:
        raise ValueError("Tarkov.dev response is missing Last-Modified")
    modified = parsedate_to_datetime(header)
    if modified is None or modified.tzinfo is None:
        raise ValueError("Invalid Tarkov.dev Last-Modified")
    revision = modified.date().isoformat()
    if revision < reviewed_version[-10:]:
        raise ValueError("Tarkov.dev response predates the bundled data review")
    if revision > datetime.fromisoformat(fetched_at).date().isoformat():
        raise ValueError("Tarkov.dev response is unexpectedly future-dated")
    return revision


class TarkovDevAdapter(DataSourceAdapter):
    name = "tarkov.dev"
    priority = 100
    url = REGULAR_ITEMS_URL

    async def fetch(self) -> AdapterResult:
        fetched_at = utc_now()
        catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
        async with (
            httpx.AsyncClient(timeout=25, follow_redirects=False) as client,
            client.stream("GET", self.url, headers={"Accept": "application/json"}) as response,
        ):
            response.raise_for_status()
            if response.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
                raise ValueError("Tarkov.dev response is not JSON")
            revision_date = _revision_date(
                response.headers.get("Last-Modified"), catalog["version"], fetched_at,
            )
            buffer = bytearray()
            async for chunk in response.aiter_bytes(chunk_size=65536):
                if len(buffer) + len(chunk) > MAX_ITEMS_BYTES:
                    raise ValueError("Tarkov.dev response exceeded the size limit")
                buffer.extend(chunk)
            etag = response.headers.get("ETag")

        ammo, provenance = parse_regular_items(
            json.loads(buffer), catalog, fetched_at, revision_date,
        )
        return AdapterResult(
            SourceManifest(
                self.name, self.url, fetched_at, self.priority, len(ammo), etag, revision_date,
            ),
            ammo,
            provenance,
        )
