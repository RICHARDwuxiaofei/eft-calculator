from __future__ import annotations

from collections.abc import Mapping

from ..models import ShotScenario
from ..serialization import scenario_from_dict

SCHEMA_VERSION = 1
Errors = list[dict[str, str]]


def _text_fields(obj: Mapping, path: str, names: tuple[str, ...], errors: Errors) -> None:
    for name in names:
        value = obj.get(name)
        if not isinstance(value, str) or not value.strip():
            errors.append({"path": f"{path}.{name}", "message": "Must be nonempty text"})


def _string_list(value: object, path: str, errors: Errors) -> None:
    # asdict() produces tuples, while decoded JSON produces lists.
    if not isinstance(value, (list, tuple)) or not all(isinstance(s, str) for s in value):
        errors.append({"path": path, "message": "Must be an array of strings"})


def parse_scenario_payload(
    payload: Mapping[str, object],
) -> tuple[ShotScenario | None, Errors]:
    """Validate external data once, returning the exact object that passed validation."""
    errors: Errors = []
    if not isinstance(payload, Mapping):
        return None, [{"path": "$", "message": "Scenario must be an object"}]
    version = payload.get("schema_version")
    if type(version) is not int or version != SCHEMA_VERSION:
        errors.append({"path": "schema_version", "message": f"Must be integer {SCHEMA_VERSION}"})
    ammo = payload.get("ammo")
    if not isinstance(ammo, Mapping):
        errors.append({"path": "ammo", "message": "Must be an object"})
    else:
        _text_fields(ammo, "ammo", ("id", "name", "short_name", "caliber"), errors)
        if "source_version" in ammo:
            _text_fields(ammo, "ammo", ("source_version",), errors)
        if "aliases" in ammo:
            _string_list(ammo["aliases"], "ammo.aliases", errors)
        names = ammo.get("localized_names", {})
        if not isinstance(names, dict) or not all(
            isinstance(k, str) and isinstance(v, str) for k, v in names.items()
        ):
            errors.append({"path": "ammo.localized_names", "message": "Must map text to text"})

    layers = payload.get("armor_layers")
    if not isinstance(layers, list) or len(layers) > 12:
        errors.append({"path": "armor_layers", "message": "Must be a list of 0 to 12 layers"})
    else:
        for index, layer in enumerate(layers):
            path = f"armor_layers[{index}]"
            if not isinstance(layer, Mapping):
                errors.append({"path": path, "message": "Must be an object"})
                continue
            _text_fields(layer, path, ("id", "name"), errors)
            if "protection_zones" in layer:
                _string_list(layer["protection_zones"], f"{path}.protection_zones", errors)
    if payload.get("ruleset", "current") not in ("current", "experimental"):
        errors.append({"path": "ruleset", "message": "Unknown ruleset"})
    if errors:
        return None, errors
    try:
        # ShotScenario also enforces the aggregate work budget for direct callers.
        return scenario_from_dict(dict(payload)), []
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        return None, [{"path": "$", "message": str(exc)}]


def validate_scenario_payload(payload: Mapping[str, object]) -> Errors:
    return parse_scenario_payload(payload)[1]
