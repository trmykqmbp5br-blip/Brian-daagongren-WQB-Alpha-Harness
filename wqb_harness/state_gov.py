# State governance CLI: constitution guard + skeptic verdict signing + current snapshot.
#
# Reuses atomic_write_text for snapshot writes. All stdout is compact;
# diagnostics go to stderr. UTF-8 is forced by the entry point.
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

from wqb_harness.core.config import PACKAGE_ROOT

REPO_ROOT = PACKAGE_ROOT.parent
CONSTITUTION_LIMIT_BYTES = 18_432
SKILL_LIMIT_LINES = 100
CURRENT_LIMIT_BYTES = 20 * 1024
REQUIRED_CURRENT_FIELDS = ("campaign", "alpha_index", "do_not_reload", "sha256")
EXPECTED_SKILLS = (
    "wqb-orchestrator", "wqb-research", "wqb-generator", "wqb-precheck",
    "wqb-repair", "wqb-robustness", "wqb-skeptic-gate", "wqb-migrate",
    "wqb-session-close",
)


# Only actual runtime/tool dirs are skipped; every other AGENTS.md outside the
# repo root counts as a wild constitution and fails check-constitution.
_SCAN_SKIP_DIRS = frozenset({".venv", ".git", "__pycache__", ".pytest_cache"})


def _find_wild_constitutions() -> list[Path]:
    """Every AGENTS.md outside the repo root, except docs/archive.

    The repo-root AGENTS.md is the single constitution for CLI Agents loading
    this workspace. Any other AGENTS.md -- including side projects such as
    wqb_v2/ -- can shadow it, so it is reported and fails the guard.
    """
    wild: list[Path] = []
    for path in REPO_ROOT.rglob("AGENTS.md"):
        parts = path.relative_to(REPO_ROOT).parts
        if len(parts) == 1:  # root AGENTS.md is the only legitimate one
            continue
        if "docs" in parts and "archive" in parts:
            continue
        if any(p in _SCAN_SKIP_DIRS for p in parts):
            continue
        wild.append(path)
    return sorted(wild)


def check_constitution() -> int:
    """Root AGENTS.md <=18KB, 9 skills present/<=100 lines, no wild AGENTS.md."""
    ok = True
    agents = REPO_ROOT / "AGENTS.md"
    if not agents.is_file():
        print("AGENTS.md: MISSING", file=sys.stderr)
        ok = False
    else:
        size = agents.stat().st_size
        status = "OK" if size <= CONSTITUTION_LIMIT_BYTES else "OVER"
        print(f"AGENTS.md: {size} bytes / {CONSTITUTION_LIMIT_BYTES} [{status}]")
        if status == "OVER":
            ok = False

    skills_dir = REPO_ROOT / ".agents" / "skills"
    for name in EXPECTED_SKILLS:
        skill = skills_dir / name / "SKILL.md"
        if not skill.is_file():
            print(f"SKILL {name}: MISSING (required)", file=sys.stderr)
            ok = False
            continue
        lines = len(skill.read_text(encoding="utf-8").splitlines())
        status = "OK" if lines <= SKILL_LIMIT_LINES else "OVER"
        print(f"SKILL {name}: {lines} lines / {SKILL_LIMIT_LINES} [{status}]")
        if status == "OVER":
            ok = False

    for wild in _find_wild_constitutions():
        print(f"WILD AGENTS.md: {wild.relative_to(REPO_ROOT)} [FAIL]", file=sys.stderr)
        ok = False
    return 0 if ok else 1


def _read_json(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError(f"expected JSON object: {path}")
    return data


def verify_skeptic(
    alpha_id: str, verdict_file: str | Path, campaign_dir: str | Path,
    *, mode: str = "readiness",
) -> dict[str, Any]:
    """Validate a raw subagent verdict against the on-disk pack and persist it."""
    from wqb_harness.skeptic_gate import validate_verdict, save_verdict

    camp = Path(campaign_dir)
    pack_path = camp / "audits" / f"skeptic_pack_{alpha_id}.json"
    if not pack_path.is_file():
        raise ValueError(f"missing skeptic pack: {pack_path}")
    pack = _read_json(pack_path)
    verdict = _read_json(Path(verdict_file))
    result = validate_verdict(verdict, pack=pack, mode=mode)
    if str(result.get("verdict", "")).upper() != "PASS":
        return {**result, "saved": None, "reason": "validate_verdict rejected"}
    # Carry the pack hash onto the final signed verdict file.
    signed = dict(result)
    signed["pack_sha256"] = pack.get("pack_sha256")
    path = save_verdict(alpha_id, signed, campaign_dir=camp)
    return {**result, "saved": str(path)}


def save_current_from_input(
    campaign_dir: str | Path, input_file: str | Path,
) -> dict[str, Any]:
    """Write a <=20KB CURRENT.json from an input doc with a canonical SHA256."""
    from wqb_harness.core.task_exchange import atomic_write_text

    camp = Path(campaign_dir)
    doc = _read_json(Path(input_file))
    for key in REQUIRED_CURRENT_FIELDS:
        if key == "sha256":
            continue
        if key not in doc or doc[key] in (None, {}, []):
            raise ValueError(f"CURRENT.json missing required field: {key}")
    body_doc = {k: v for k, v in doc.items() if k != "sha256"}
    body = json.dumps(body_doc, ensure_ascii=False, sort_keys=True, indent=2)
    if len(body.encode("utf-8")) > CURRENT_LIMIT_BYTES:
        raise ValueError(f"CURRENT.json exceeds {CURRENT_LIMIT_BYTES} bytes")
    digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
    final = {**body_doc, "sha256": digest}
    final_body = json.dumps(final, ensure_ascii=False, sort_keys=True, indent=2)
    if len(final_body.encode("utf-8")) > CURRENT_LIMIT_BYTES:
        raise ValueError(f"CURRENT.json exceeds {CURRENT_LIMIT_BYTES} bytes")
    atomic_write_text(camp / "CURRENT.json", final_body)
    return {"sha256": digest, "bytes": len(final_body.encode("utf-8"))}


def verify_current(campaign_dir: str | Path) -> dict[str, Any]:
    """Fail-closed CURRENT.json check: size, required fields, hash, evidence hashes."""
    camp = Path(campaign_dir)
    path = camp / "CURRENT.json"
    if not path.is_file():
        return {"ok": False, "reason": "CURRENT.json missing"}
    raw = path.read_bytes()
    if len(raw) > CURRENT_LIMIT_BYTES:
        return {"ok": False, "reason": f"CURRENT.json exceeds {CURRENT_LIMIT_BYTES} bytes"}
    try:
        doc = json.loads(raw.decode("utf-8-sig"))
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        return {"ok": False, "reason": f"CURRENT.json invalid JSON: {exc}"}
    if not isinstance(doc, dict):
        return {"ok": False, "reason": "CURRENT.json not an object"}
    for key in REQUIRED_CURRENT_FIELDS:
        if key not in doc or doc[key] in (None, {}, []):
            return {"ok": False, "reason": f"CURRENT.json missing required field: {key}"}
    expected = doc.get("sha256", "")
    body = json.dumps({k: v for k, v in doc.items() if k != "sha256"},
                      ensure_ascii=False, sort_keys=True, indent=2)
    if hashlib.sha256(body.encode("utf-8")).hexdigest() != expected:
        return {"ok": False, "reason": "CURRENT.json sha256 mismatch"}

    # Evidence-file SHA256 consistency: any listed evidence file must exist and
    # match its recorded digest. Missing/mismatch -> UNKNOWN (fail closed).
    evidence = doc.get("evidence_sha256") or {}
    if not isinstance(evidence, dict):
        return {"ok": False, "reason": "evidence_sha256 must be an object"}
    for rel, digest in evidence.items():
        ev = camp / str(rel)
        if not ev.is_file():
            return {"ok": False, "reason": f"evidence file missing: {rel}"}
        actual = hashlib.sha256(ev.read_bytes()).hexdigest()
        if actual != str(digest):
            return {"ok": False, "reason": f"evidence SHA256 mismatch: {rel}"}
    return {"ok": True, "sha256": expected, "bytes": len(raw)}


def _capsule_hash(doc: dict[str, Any]) -> str:
    body = json.dumps({k: v for k, v in doc.items() if k != "sha256"},
                      ensure_ascii=False, sort_keys=True, indent=2)
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def freeze_handoff(campaign_dir: str | Path) -> dict[str, Any]:
    """Freeze a verified CURRENT.json into handoff_frozen.json (fail-closed)."""
    from wqb_harness.core.task_exchange import atomic_write_text

    camp = Path(campaign_dir)
    checked = verify_current(camp)
    if not checked["ok"]:
        raise ValueError(f"CURRENT.json invalid: {checked['reason']}")
    current = _read_json(camp / "CURRENT.json")
    frozen = {
        "campaign": camp.name,
        "current_sha256": current["sha256"],
        "frozen_at": current.get("frozen_at", ""),
    }
    frozen["sha256"] = _capsule_hash(frozen)
    atomic_write_text(camp / "handoff_frozen.json",
                      json.dumps(frozen, ensure_ascii=False, sort_keys=True, indent=2))
    return frozen


def save_capsule(
    campaign_dir: str | Path, note: str,
) -> dict[str, Any]:
    """Write a <=20KB context capsule with a SHA256 (note <=3 lines)."""
    from wqb_harness.core.task_exchange import atomic_write_text

    lines = [ln for ln in str(note).splitlines() if ln.strip()]
    if len(lines) > 3:
        raise ValueError("capsule note must be <=3 lines")
    camp = Path(campaign_dir)
    doc = {
        "campaign": camp.name,
        "note": lines,
        "current_sha256": (
            _read_json(camp / "CURRENT.json").get("sha256")
            if (camp / "CURRENT.json").is_file() else ""
        ),
    }
    doc["sha256"] = _capsule_hash(doc)
    body = json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=2)
    if len(body.encode("utf-8")) > CURRENT_LIMIT_BYTES:
        raise ValueError(f"capsule exceeds {CURRENT_LIMIT_BYTES} bytes")
    atomic_write_text(camp / "context_capsule.json", body)
    return doc


def verify_capsule(campaign_dir: str | Path) -> dict[str, Any]:
    """Fail-closed capsule verification: file, size, required fields, SHA256."""
    camp = Path(campaign_dir)
    path = camp / "context_capsule.json"
    if not path.is_file():
        return {"ok": False, "reason": "context_capsule.json missing"}
    raw = path.read_bytes()
    if len(raw) > CURRENT_LIMIT_BYTES:
        return {"ok": False, "reason": "capsule exceeds size limit"}
    doc = json.loads(raw.decode("utf-8-sig"))
    if not isinstance(doc, dict) or not doc.get("campaign") or not isinstance(doc.get("note"), list):
        return {"ok": False, "reason": "capsule missing required fields"}
    if _capsule_hash(doc) != doc.get("sha256"):
        return {"ok": False, "reason": "capsule sha256 mismatch"}
    return {"ok": True, "sha256": doc["sha256"], "bytes": len(raw)}


def register(subparsers: object) -> None:
    """Attach state subcommands to the wqb CLI parser."""
    state = subparsers.add_parser("state", help="State governance / constitution guard")  # type: ignore[attr-defined]
    ss = state.add_subparsers(dest="state_cmd")
    ss.add_parser("check-constitution", help="Check root constitution + 9 skills + no wild AGENTS.md")
    pk = ss.add_parser("pack-skeptic", help="Build a <=8KB read-only skeptic task pack")
    pk.add_argument("--alpha-id", required=True)
    pk.add_argument("--input", required=True, help="JSON file: evidence bundle")
    pk.add_argument("--campaign", default=None)
    vs = ss.add_parser("verify-skeptic", help="Validate + sign a skeptic verdict against its pack")
    vs.add_argument("--alpha-id", required=True)
    vs.add_argument("--verdict-file", required=True)
    vs.add_argument("--campaign", required=True)
    vs.add_argument("--mode", default="readiness", choices=("readiness", "exhaustion"))
    sc = ss.add_parser("save-current", help="Write CURRENT.json from an input JSON with SHA256")
    sc.add_argument("--campaign", required=True)
    sc.add_argument("--input", required=True)
    vc = ss.add_parser("verify-current", help="Fail-closed CURRENT.json verification")
    vc.add_argument("--campaign", required=True)
    fh = ss.add_parser("freeze-handoff", help="Freeze a verified CURRENT.json into handoff_frozen.json")
    fh.add_argument("--campaign", required=True)
    scp = ss.add_parser("save-capsule", help="Write context_capsule.json (note <=3 lines)")
    scp.add_argument("--campaign", required=True)
    scp.add_argument("--note", required=True)
    vcp = ss.add_parser("verify-capsule", help="Fail-closed capsule verification")
    vcp.add_argument("--campaign", required=True)


def dispatch(args: object) -> int:
    cmd = getattr(args, "state_cmd", None)
    if cmd == "check-constitution":
        return check_constitution()
    if cmd == "pack-skeptic":
        from wqb_harness.skeptic_gate import pack_skeptic

        bundle = _read_json(Path(args.input))
        try:
            pack = pack_skeptic(
                args.alpha_id,
                checks=bundle.get("checks"),
                pnl_verdict=bundle.get("pnl_verdict"),
                robust_audit=bundle.get("robust_audit"),
                self_corr=bundle.get("self_corr"),
                prod_corr=bundle.get("prod_corr"),
                margin_bps=bundle.get("margin_bps"),
                campaign_dir=args.campaign,
                exhaustion_evidence=bundle.get("exhaustion_evidence"),
            )
        except ValueError as exc:
            print(f"state pack-skeptic FAILED: {exc}", file=sys.stderr)
            return 1
        print(
            f"pack-skeptic alpha={args.alpha_id} bytes_ok=True "
            f"sha256={pack['pack_sha256'][:12]}"
        )
        return 0
    if cmd == "verify-skeptic":
        try:
            result = verify_skeptic(
                args.alpha_id, args.verdict_file, args.campaign,
                mode=getattr(args, "mode", "readiness"),
            )
        except (OSError, ValueError) as exc:
            print(f"state verify-skeptic FAILED: {exc}", file=sys.stderr)
            return 1
        print(
            f"verify-skeptic alpha={args.alpha_id} verdict={result['verdict']} "
            f"saved={result.get('saved')}"
        )
        return 0 if result["verdict"] == "PASS" else 1
    if cmd == "save-current":
        try:
            result = save_current_from_input(args.campaign, args.input)
        except (OSError, ValueError) as exc:
            print(f"state save-current FAILED: {exc}", file=sys.stderr)
            return 1
        print(f"save-current sha256={result['sha256'][:12]} bytes={result['bytes']}")
        return 0
    if cmd == "verify-current":
        result = verify_current(args.campaign)
        print(f"verify-current ok={result['ok']} reason={result.get('reason', '')}")
        return 0 if result["ok"] else 1
    if cmd == "freeze-handoff":
        try:
            frozen = freeze_handoff(args.campaign)
        except (OSError, ValueError) as exc:
            print(f"state freeze-handoff FAILED: {exc}", file=sys.stderr)
            return 1
        print(f"freeze-handoff sha256={frozen['sha256'][:12]} current_sha256={frozen['current_sha256'][:12]}")
        return 0
    if cmd == "save-capsule":
        try:
            cap = save_capsule(args.campaign, args.note)
        except (OSError, ValueError) as exc:
            print(f"state save-capsule FAILED: {exc}", file=sys.stderr)
            return 1
        print(f"save-capsule sha256={cap['sha256'][:12]} lines={len(cap['note'])}")
        return 0
    if cmd == "verify-capsule":
        result = verify_capsule(args.campaign)
        print(f"verify-capsule ok={result['ok']} reason={result.get('reason', '')}")
        return 0 if result["ok"] else 1
    print(f"state: unknown or missing subcommand {cmd!r}", file=sys.stderr)
    return 2
