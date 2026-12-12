import asyncio
from copy import deepcopy
from datetime import UTC, datetime

import httpx
import pytest

from tarkov_armor_sim.data_sources.tarkov_dev import (
    MAX_ITEMS_BYTES,
    REGULAR_ITEMS_URL,
    TarkovDevAdapter,
    _revision_date,
    parse_regular_items,
)

ITEM = "a" * 24
OTHER = "b" * 24
REVISION = "2026-12-12"
FETCHED = "2026-12-12T15:18:00+00:00"


@pytest.fixture
def case():
    # Pure synthetic game data; do not couple validation tests to live balance values.
    bundle = {
        "version": f"wiki-reviewed-{REVISION}",
        "ammo": [{
            "id": ITEM, "name": "Fixture game item", "short_name": "Fixture",
            "caliber": "game fixture", "damage": 1, "penetration_power": 2,
            "armor_damage_percent": 3, "projectile_count": 1,
            "localized_names": {"zh": "测试", "en": "Fixture game item"},
            "aliases": ["test-fixture"], "fragmentation_chance": 0.2,
        }],
    }
    items = {
        ITEM: {
            "id": ITEM, "name": f"{ITEM} Name", "types": ["ammo", "noFlea"],
            "properties": {
                "propertiesType": "ItemPropertiesAmmo",
                "damage": 10, "penetrationPower": 20, "armorDamage": 30,
                "projectileCount": 2, "initialSpeed": 30,
            },
        },
        OTHER: {"id": OTHER, "types": ["ammo"]},
    }
    return {"data": {"items": items}}, bundle


def test_regular_source_requires_exact_approved_ids_and_retains_labels(case):
    payload, bundle = case
    values, sources = parse_regular_items(payload, bundle, FETCHED, REVISION)
    assert [value.id for value in values] == [ITEM]
    ammo = values[0]
    assert (ammo.damage, ammo.penetration_power, ammo.armor_damage_percent) == (10, 20, 30)
    assert ammo.projectile_count == 2
    assert ammo.fragmentation_chance == 0.2
    assert ammo.name == "Fixture game item"
    assert ammo.display_name("zh_CN") == "测试"
    assert ammo.aliases == ("test-fixture",)
    assert sources[ITEM]["damage"].source_path.endswith(".properties.damage")
    assert "fragmentation_chance" not in sources[ITEM]


@pytest.mark.parametrize("field, value", [
    ("damage", True), ("damage", "10"), ("damage", 10**400),
    ("penetrationPower", float("nan")), ("armorDamage", 101),
    ("projectileCount", 2.0), ("projectileCount", 0), ("projectileCount", 65),
    ("initialSpeed", 0), ("ricochetChance", 1.1), ("fragmentationChance", False),
])
def test_corrupt_approved_game_record_rejects_snapshot(case, field, value):
    payload, bundle = case
    payload["data"]["items"][ITEM]["properties"][field] = value
    with pytest.raises(ValueError):
        parse_regular_items(payload, bundle, FETCHED, REVISION)


def test_incomplete_or_wrong_identity_rejects_snapshot(case):
    payload, bundle = case
    # The presence of one good approved row can't rescue a partial response.
    missing = deepcopy(bundle["ammo"][0])
    missing["id"] = OTHER
    del payload["data"]["items"][OTHER]
    bundle["ammo"].append(missing)
    with pytest.raises(ValueError, match="missing or mismatched"):
        parse_regular_items(payload, bundle, FETCHED, REVISION)
    bundle["ammo"].pop()
    payload["data"]["items"][ITEM]["id"] = OTHER
    with pytest.raises(ValueError, match="missing or mismatched"):
        parse_regular_items(payload, bundle, FETCHED, REVISION)


@pytest.mark.parametrize("header", [
    None, "invalid", "Fri, 11 Dec 2026 16:00:00 GMT", "Sun, 13 Dec 2026 00:00:00 GMT",
])
def test_no_stale_or_unverifiable_source_revision(header):
    with pytest.raises(ValueError):
        _revision_date(header, f"wiki-reviewed-{REVISION}", FETCHED)


def test_fetch_uses_regular_json_get(case, monkeypatch, tmp_path):
    import json

    from tarkov_armor_sim.data_sources import tarkov_dev
    payload, bundle = case
    fake_catalog = tmp_path / "catalog.json"
    fake_catalog.write_text(json.dumps(bundle), encoding="utf-8")
    monkeypatch.setattr(tarkov_dev, "CATALOG_PATH", fake_catalog)
    monkeypatch.setattr(tarkov_dev, "utc_now", lambda: FETCHED)

    def answer(request):
        assert request.method == "GET" and str(request.url) == REGULAR_ITEMS_URL
        return httpx.Response(200, json=payload, headers={
            "Last-Modified": datetime(2026, 12, 12, tzinfo=UTC).strftime("%a, %d %b %Y %H:%M:%S GMT"),
            "ETag": "fake-etag",
        })

    client = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: client(
        **kwargs, transport=httpx.MockTransport(answer),
    ))
    result = asyncio.run(TarkovDevAdapter().fetch())
    assert result.manifest.source_revision == REVISION
    assert result.manifest.etag == "fake-etag"
    assert result.ammo[0].id == ITEM
    assert MAX_ITEMS_BYTES > 17_000_000
