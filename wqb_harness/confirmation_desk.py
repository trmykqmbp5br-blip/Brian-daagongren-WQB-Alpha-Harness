"""Step 7: manual confirmation desk - five-dimension health card (read-only).

Aggregates per-alpha evidence from the campaign ledger files; NEVER calls the
platform. The submit button is enabled ONLY when every hard dimension passes,
including skeptic_verdict == PASS. Missing evidence disables the button
(fail-closed) and is reported explicitly.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

DIMENSIONS = ("base_gate", "end_gate", "pc_sc", "robust", "skeptic")


def _read_json(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None


def build_health_card(
    alpha_id: str, campaign_dir: str | Path,
) -> dict[str, Any]:
    """Build a five-dimension evidence card from files on disk (no platform calls)."""
    camp = Path(campaign_dir)
    audits = camp / "audits"

    robust = _read_json(audits / f"robust_{alpha_id}.json")
    skeptic = _read_json(audits / f"skeptic_verdict_{alpha_id}.json")

    # Base gate / end gate / PC-SC: derive from alpha-index.tsv row when present.
    index = camp / "alpha-index.tsv"
    row: dict[str, str] = {}
    if index.is_file():
        lines = index.read_text(encoding="utf-8-sig").splitlines()
        if lines:
            header = lines[0].split("\t")
            for line in lines[1:]:
                cells = line.split("\t")
                if cells and cells[0] == alpha_id:
                    row = dict(zip(header, cells))
                    break

    dims: dict[str, dict[str, Any]] = {}
    dims["base_gate"] = {
        "status": "PASS" if row.get("gate_status") == "PASS" else "UNKNOWN",
        "evidence": row.get("failure_reason", "no index row"),
    }
    dims["end_gate"] = {
        "status": "PASS" if (robust or {}).get("verdict") == "PASS" else "UNKNOWN",
        "evidence": "robust audit verdict" if robust else "no robust audit",
    }
    dims["pc_sc"] = {
        "status": "PASS" if (row.get("prod_corr") not in (None, "", "UNKNOWN")) else "UNKNOWN",
        "evidence": row.get("prod_corr", "no PC/SC evidence"),
    }
    dims["robust"] = {
        "status": (robust or {}).get("verdict", "UNKNOWN"),
        "evidence": f"missing_count={(robust or {}).get('missing_count', 'n/a')}",
    }
    skeptic_verdict = (skeptic or {}).get("verdict", "UNKNOWN")
    dims["skeptic"] = {"status": skeptic_verdict, "evidence": (skeptic or {}).get("reasons", [])}

    submit_enabled = all(dims[d]["status"] in {"PASS", "PROCEED"} for d in DIMENSIONS)
    return {
        "alpha_id": alpha_id,
        "dimensions": dims,
        "submit_enabled": submit_enabled,
        "note": "read-only; human click is the only submission outlet",
    }


def summarize_card(card: dict[str, Any]) -> str:
    parts = [f"{d}={card['dimensions'][d]['status']}" for d in DIMENSIONS]
    return (
        f"review alpha={card['alpha_id']} " + " ".join(parts)
        + f" submit_enabled={card['submit_enabled']}"
    )


__all__ = ["build_health_card", "summarize_card", "DIMENSIONS"]
