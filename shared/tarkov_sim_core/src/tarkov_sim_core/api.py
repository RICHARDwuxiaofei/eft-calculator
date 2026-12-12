from __future__ import annotations

from typing import Any

from .engine import analyze, simulate
from .rulesets import CurrentApproximation, ExperimentalRuleset
from .serialization import dump_json, load_payload, result_to_dict
from .validation import SCHEMA_VERSION, parse_scenario_payload, validate_scenario_payload

CORE_VERSION = "2.2.3"


def _ruleset(payload: dict[str, Any]):
    return (
        ExperimentalRuleset()
        if payload.get("ruleset") == "experimental"
        else CurrentApproximation()
    )


def get_engine_metadata_json() -> str:
    rules = CurrentApproximation.metadata
    return dump_json(
        {
            "schema_version": SCHEMA_VERSION,
            "core_version": CORE_VERSION,
            "ruleset": {
                "name": rules.name,
                "version": rules.version,
                "game_version": rules.game_version,
                "confidence": rules.confidence.value,
                "limitations": list(rules.limitations),
            },
        }
    )


def validate_scenario_json(value: str | dict[str, Any]) -> str:
    try:
        payload = load_payload(value)
        errors = validate_scenario_payload(payload)
    except (TypeError, ValueError, KeyError) as exc:
        errors = [{"path": "$", "message": str(exc)}]
    return dump_json({"schema_version": SCHEMA_VERSION, "valid": not errors, "errors": errors})


def _calculate(value: str | dict[str, Any], *, monte_carlo: bool) -> dict[str, Any]:
    try:
        payload = load_payload(value)
        scenario, errors = parse_scenario_payload(payload)
        if scenario is None:
            return {"schema_version": SCHEMA_VERSION, "ok": False, "errors": errors}
        result = (
            simulate(scenario, _ruleset(payload))
            if monte_carlo
            else analyze(scenario, _ruleset(payload))
        )
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        return {
            "schema_version": SCHEMA_VERSION,
            "ok": False,
            "errors": [{"path": "$", "message": str(exc)}],
        }
    return {"schema_version": SCHEMA_VERSION, "ok": True, "result": result_to_dict(result)}


def calculate_analytic_json(value: str | dict[str, Any]) -> str:
    return dump_json(_calculate(value, monte_carlo=False))


def simulate_json(value: str | dict[str, Any]) -> str:
    return dump_json(_calculate(value, monte_carlo=True))


def compare_json(value: str | dict[str, Any]) -> str:
    try:
        payload = load_payload(value)
        scenarios = payload.get("scenarios")
        if not isinstance(scenarios, list) or not 1 <= len(scenarios) <= 64:
            raise ValueError("scenarios must be a list of 1 to 64 scenarios")
    except (ValueError, TypeError) as exc:
        return dump_json(
            {
                "schema_version": SCHEMA_VERSION,
                "ok": False,
                "errors": [{"path": "scenarios", "message": str(exc)}],
            }
        )
    results = [_calculate(item, monte_carlo=False) for item in scenarios]
    return dump_json(
        {
            "schema_version": SCHEMA_VERSION,
            "ok": all(x.get("ok") for x in results),
            "items": results,
        }
    )
