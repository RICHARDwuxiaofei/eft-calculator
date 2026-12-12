"""The JSON API is the same boundary used by the Android bridge."""

import json
import tomllib
from pathlib import Path

import pytest
import tarkov_sim_core as core

SHARED = Path(__file__).parents[1] / "shared"


@pytest.fixture
def payload():
    path = SHARED / "test_vectors" / "single_layer.tarkovsim.json"
    return json.loads(path.read_text(encoding="utf-8"))["input"]


@pytest.mark.parametrize(
    "path,invalid",
    [
        ("ammo.aliases", "not an array"),
        ("ammo.aliases", ["example", False]),
        ("ammo.localized_names", ["invalid"]),
        ("ammo.localized_names", {"zh": None}),
        ("ammo.source_version", {}),
        ("armor_layers.0.id", False),
        ("armor_layers.0.name", " "),
        ("armor_layers.0.protection_zones", "not an array"),
    ],
)
def test_validation_and_calculation_reject_bad_metadata(payload, path, invalid):
    obj, *keys = path.split(".")
    target = payload[obj]
    if isinstance(target, list):
        target = target[int(keys.pop(0))]
    target[keys[0]] = invalid

    report = json.loads(core.validate_scenario_json(payload))
    assert not report["valid"]
    assert report["errors"][0]["path"] == path.replace(".0", "[0]")
    for calculate in (core.calculate_analytic_json, core.simulate_json):
        result = json.loads(calculate(json.dumps(payload)))
        assert not result["ok"]
        assert result["errors"] == report["errors"]


def test_bad_batch_entry_does_not_erase_other_results(payload):
    invalid = dict(payload, ammo=dict(payload["ammo"], aliases=42))
    batch = json.loads(core.compare_json({"scenarios": [payload, invalid, payload]}))
    assert batch["ok"] is False
    assert [item["ok"] for item in batch["items"]] == [True, False, True]
    assert batch["items"][0] == json.loads(core.calculate_analytic_json(payload))


def test_badly_nested_import_is_a_validation_error():
    nested = '{"a":' + "[" * 2000 + "]" * 2000 + "}"
    assert not json.loads(core.validate_scenario_json(nested))["valid"]
    assert not json.loads(core.calculate_analytic_json(nested))["ok"]
    assert not json.loads(core.compare_json(nested))["ok"]


def test_standalone_package_version_matches_bridge():
    package = SHARED / "tarkov_sim_core" / "pyproject.toml"
    metadata = json.loads(core.get_engine_metadata_json())
    assert core.CORE_VERSION == metadata["core_version"]
    assert core.SCHEMA_VERSION == metadata["schema_version"]
    assert (
        tomllib.loads(package.read_text(encoding="utf-8"))["project"]["version"]
        == core.CORE_VERSION
    )


def test_compare_builds_each_scenario_only_once(payload, monkeypatch):
    from unittest.mock import Mock

    from tarkov_sim_core import validation

    spy = Mock(wraps=validation.scenario_from_dict)
    monkeypatch.setattr(validation, "scenario_from_dict", spy)
    batch = json.loads(core.compare_json({"scenarios": [payload, payload]}))
    assert batch["ok"] and spy.call_count == 2
