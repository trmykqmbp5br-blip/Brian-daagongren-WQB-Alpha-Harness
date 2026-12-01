"""Official BRAIN `/simulations` OPTIONS validation & dynamic neutralization filtering.

Extracted and unified from `D:\\打工人\\official_settings.py` so `wqb_harness` can validate
`(instrumentType, region, delay, universe, neutralization)` combinations dynamically against
official platform OPTIONS responses (both full `raw + rows` snapshots and row-level snapshots).
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping
from urllib.parse import urlparse

OFFICIAL_API_ORIGIN = "https://api.worldquantbrain.com"
OPTIONS_ENDPOINT = "/simulations"
OPTIONS_METHOD = "OPTIONS"
SNAPSHOT_SCHEMA_VERSION = 1

FULL_REGULAR_SETTINGS: tuple[str, ...] = (
    "instrumentType",
    "region",
    "universe",
    "delay",
    "decay",
    "neutralization",
    "truncation",
    "pasteurization",
    "testPeriod",
    "unitHandling",
    "nanHandling",
    "maxTrade",
    "language",
    "visualization",
)

_ALIASES: dict[str, str] = {
    "instrument_type": "instrumentType",
    "instrumenttype": "instrumentType",
    "region": "region",
    "universe": "universe",
    "delay": "delay",
    "decay": "decay",
    "neutralization": "neutralization",
    "truncation": "truncation",
    "pasteurization": "pasteurization",
    "test_period": "testPeriod",
    "testperiod": "testPeriod",
    "unit_handling": "unitHandling",
    "unithandling": "unitHandling",
    "nan_handling": "nanHandling",
    "nanhandling": "nanHandling",
    "max_trade": "maxTrade",
    "maxtrade": "maxTrade",
    "language": "language",
    "visualization": "visualization",
}


class OfficialSettingsError(ValueError):
    """Raised when simulation settings violate official BRAIN OPTIONS constraints."""


def canonical_json(value: Any) -> str:
    try:
        return json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise OfficialSettingsError(f"Value is not canonical JSON: {exc}") from exc


def payload_hash(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def official_origin(value: Any, *, hostname: str = "api.worldquantbrain.com") -> str:
    candidate = str(value or "").strip() or f"https://{hostname}"
    parsed = urlparse(candidate)
    if (
        parsed.scheme != "https"
        or parsed.hostname != hostname
        or parsed.port is not None
        or parsed.path not in {"", "/"}
    ):
        raise OfficialSettingsError(f"BRAIN endpoint must use https://{hostname}")
    return f"https://{hostname}"


def _choice_value(item: Any, field: str) -> Any:
    if not isinstance(item, dict) or "value" not in item:
        raise OfficialSettingsError(f"{field}.choices contains an invalid option")
    val = item["value"]
    if isinstance(val, float) and not math.isfinite(val):
        raise OfficialSettingsError(f"{field}.choices contains a non-finite value")
    return val


def _list_choices(node: Any, field: str) -> list[Any]:
    if not isinstance(node, list):
        raise OfficialSettingsError(f"{field}.choices did not resolve to a list")
    values = [_choice_value(item, field) for item in node]
    if not values:
        raise OfficialSettingsError(f"{field}.choices is empty")
    return values


def _nested_choice_values(
    field: str,
    child: Mapping[str, Any],
    *,
    instrument: str,
    region: str | None,
) -> list[Any]:
    choices = child.get("choices")
    if isinstance(choices, list):
        return _list_choices(choices, field)
    if not isinstance(choices, dict):
        raise OfficialSettingsError(f"{field}.choices must be a list or nested object")

    node: Any = choices
    if "instrumentType" in node:
        node = node["instrumentType"]
    if isinstance(node, dict) and instrument in node:
        node = node[instrument]
    if region is not None:
        if isinstance(node, dict) and "region" in node:
            node = node["region"]
        if isinstance(node, dict) and region in node:
            node = node[region]
    return _list_choices(node, field)


def _settings_children(raw: Mapping[str, Any]) -> Mapping[str, Any]:
    try:
        children = raw["actions"]["POST"]["settings"]["children"]
    except (KeyError, TypeError) as exc:
        raise OfficialSettingsError("raw OPTIONS payload lacks actions.POST.settings.children") from exc
    if not isinstance(children, dict) or not children:
        raise OfficialSettingsError("raw OPTIONS settings children must be a non-empty object")
    return children


def derive_rows(raw: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Derive valid `(InstrumentType, Region, Delay, Universe, Neutralization)` rows from raw OPTIONS."""
    children = _settings_children(raw)
    for field in ("instrumentType", "region", "universe", "delay", "neutralization"):
        child = children.get(field)
        if not isinstance(child, dict) or child.get("type") != "choice":
            raise OfficialSettingsError(f"raw OPTIONS missing choice field {field}")

    rows: list[dict[str, Any]] = []
    instruments = _nested_choice_values("instrumentType", children["instrumentType"], instrument="", region=None)
    for instrument in instruments:
        regions = _nested_choice_values("region", children["region"], instrument=str(instrument), region=None)
        for region in regions:
            delays = _nested_choice_values("delay", children["delay"], instrument=str(instrument), region=str(region))
            universes = _nested_choice_values("universe", children["universe"], instrument=str(instrument), region=str(region))
            neutralizations = _nested_choice_values(
                "neutralization", children["neutralization"], instrument=str(instrument), region=str(region)
            )
            for delay in delays:
                rows.append(
                    {
                        "InstrumentType": str(instrument).upper(),
                        "Region": str(region).upper(),
                        "Delay": int(delay),
                        "Universe": [str(u).upper() for u in universes],
                        "Neutralization": [str(n).upper() for n in neutralizations],
                    }
                )
    if not rows:
        raise OfficialSettingsError("raw OPTIONS produced no legal setting rows")
    return rows


def build_snapshot(
    raw: Mapping[str, Any],
    *,
    observed_at: str | None = None,
    api_origin: str = OFFICIAL_API_ORIGIN,
) -> dict[str, Any]:
    """Build a verifiable snapshot from a live `OPTIONS /simulations` JSON response."""
    if not isinstance(raw, dict):
        raise OfficialSettingsError("raw OPTIONS response must be a JSON object")
    origin = official_origin(api_origin)
    obs = observed_at or datetime.now(timezone.utc).isoformat()
    raw_copy = copy.deepcopy(raw)
    sha = payload_hash(raw_copy)
    return {
        "schema_version": SNAPSHOT_SCHEMA_VERSION,
        "source": {
            "api_origin": origin,
            "endpoint": OPTIONS_ENDPOINT,
            "method": OPTIONS_METHOD,
            "observed_at": obs,
            "raw_sha256": sha,
            "payload_sha256": sha,
        },
        "raw": raw_copy,
        "rows": derive_rows(raw_copy),
    }


def load_options_rows(options: Mapping[str, Any] | str | Path) -> list[dict[str, Any]]:
    """Load legal setting rows from either a full raw OPTIONS snapshot or a row-level JSON snapshot."""
    if isinstance(options, (str, Path)):
        path = Path(options)
        if not path.is_file():
            raise OfficialSettingsError(f"Settings options snapshot not found: {path}")
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
    elif isinstance(options, Mapping):
        payload = dict(options)
    else:
        raise OfficialSettingsError("Settings options must be a path or mapping")

    if isinstance(payload.get("raw"), Mapping) and "actions" in payload["raw"]:
        return derive_rows(payload["raw"])
    if "actions" in payload:
        return derive_rows(payload)

    rows = payload.get("rows")
    if not isinstance(rows, list) or not rows:
        raise OfficialSettingsError("Settings options snapshot contains no 'rows'")
    normalized: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        normalized.append(
            {
                "InstrumentType": str(row.get("InstrumentType", "EQUITY")).upper(),
                "Region": str(row.get("Region", "")).upper(),
                "Delay": int(row.get("Delay", 1)),
                "Universe": [str(u).upper() for u in (row.get("Universe") or [])],
                "Neutralization": [str(n).upper() for n in (row.get("Neutralization") or [])],
            }
        )
    if not normalized:
        raise OfficialSettingsError("Settings options snapshot rows are malformed")
    return normalized


def canonicalize_settings(settings: Mapping[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in settings.items():
        text = str(key).strip()
        canonical = _ALIASES.get(text, _ALIASES.get(text.lower(), text))
        result[canonical] = value
    return result


def get_allowed_neutralizations(
    options: Mapping[str, Any] | str | Path,
    *,
    region: str,
    delay: int,
    universe: str,
    instrument_type: str = "EQUITY",
) -> list[str]:
    """Return official allowed neutralizations for `(instrument_type, region, delay, universe)`."""
    rows = load_options_rows(options)
    inst = instrument_type.strip().upper()
    reg = region.strip().upper()
    univ = universe.strip().upper()
    d = int(delay)

    for row in rows:
        if row["InstrumentType"] == inst and row["Region"] == reg and row["Delay"] == d:
            if univ not in row["Universe"]:
                raise OfficialSettingsError(
                    f"Universe '{univ}' is not supported for {inst}/{reg}/delay={d}. "
                    f"Allowed universes: {row['Universe']}"
                )
            return list(row["Neutralization"])

    raise OfficialSettingsError(f"Combination {inst}/{reg}/delay={d} is not present in official OPTIONS")


def filter_legal_neutralizations(
    candidates: Iterable[str],
    options: Mapping[str, Any] | str | Path | None,
    *,
    region: str,
    delay: int,
    universe: str,
    instrument_type: str = "EQUITY",
) -> list[str]:
    """Filter candidate neutralizations against official OPTIONS if snapshot is available."""
    cand_list = [str(c).strip().upper() for c in candidates if str(c).strip()]
    if options is None:
        return cand_list
    if isinstance(options, (str, Path)) and not Path(options).is_file():
        return cand_list
    allowed = set(
        get_allowed_neutralizations(
            options,
            region=region,
            delay=delay,
            universe=universe,
            instrument_type=instrument_type,
        )
    )
    filtered = [c for c in cand_list if c in allowed]
    return filtered


def validate_settings(
    settings: Mapping[str, Any],
    options: Mapping[str, Any] | str | Path,
    *,
    required_fields: tuple[str, ...] = FULL_REGULAR_SETTINGS,
) -> dict[str, Any]:
    """Validate a complete WQB simulation settings payload against official OPTIONS."""
    normalized = canonicalize_settings(settings)
    missing = [f for f in required_fields if f not in normalized]
    if missing:
        raise OfficialSettingsError("Settings missing required fields: " + ", ".join(missing))

    inst = str(normalized["instrumentType"]).strip().upper()
    reg = str(normalized["region"]).strip().upper()
    univ = str(normalized["universe"]).strip().upper()
    delay = int(normalized["delay"])
    neut = str(normalized["neutralization"]).strip().upper()

    allowed_neuts = get_allowed_neutralizations(
        options,
        region=reg,
        delay=delay,
        universe=univ,
        instrument_type=inst,
    )
    if neut not in allowed_neuts:
        raise OfficialSettingsError(
            f"neutralization='{neut}' is illegal for {inst}/{reg}/delay={delay}/{univ}. "
            f"Allowed: {allowed_neuts}"
        )

    decay = normalized["decay"]
    if isinstance(decay, bool) or not isinstance(decay, int) or decay < 0 or decay > 512:
        raise OfficialSettingsError(f"decay={decay!r} must be an integer in [0, 512]")

    trunc = normalized["truncation"]
    if isinstance(trunc, bool) or not isinstance(trunc, (int, float)) or not (0.0 <= float(trunc) <= 1.0):
        raise OfficialSettingsError(f"truncation={trunc!r} must be a float in [0.0, 1.0]")

    tp = str(normalized.get("testPeriod", "P0Y0M")).strip()
    if not re.fullmatch(r"P\d+Y\d+M(?:\d+D)?", tp):
        raise OfficialSettingsError(f"testPeriod={tp!r} must match P<n>Y<n>M[<n>D]")

    if "simulationMode" in normalized and normalized["simulationMode"] is not None:
        sm = str(normalized["simulationMode"]).strip().upper()
        if sm not in {"QUICK", "FULL"}:
            raise OfficialSettingsError(f"simulationMode={sm!r} must be QUICK or FULL")
        normalized["simulationMode"] = sm

    return normalized
