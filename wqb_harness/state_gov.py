# State governance CLI: constitution guard + skeptic verdict signing + current snapshot.
#
# Reuses atomic_write_text for snapshot writes. All stdout is compact;
# diagnostics go to stderr. UTF-8 is forced by the entry point.
from __future__ import annotations

import hashlib
import json
import os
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


# Gap 1: only runtime/tool dirs are skipped. Every AGENTS.md / SKILL.md outside
# the explicit whitelist is a wild governance file and fails check-constitution.
_SCAN_SKIP_DIRS = frozenset({".venv", "__pycache__", ".pytest_cache"})


def _legal_skill_rel(parts: tuple[str, ...]) -> bool:
    """Only .agents/skills/<name>/SKILL.md is legal (docs/archive is exempt)."""
    return len(parts) == 4 and parts[0] == ".agents" and parts[1] == "skills" \
        and parts[3] == "SKILL.md"


def _scan_governance_files() -> list[tuple[str, Path]]:
    """Recursively find every AGENTS.md / SKILL.md outside the legal whitelist.

    Legal: repo-root AGENTS.md and .agents/skills/*/SKILL.md.  docs/archive/** is
    the historical archive and is the only exempt subtree.
    """
    wild: list[tuple[str, Path]] = []
    for name in ("AGENTS.md", "SKILL.md"):
        for path in REPO_ROOT.rglob(name):
            parts = path.relative_to(REPO_ROOT).parts
            if any(p in _SCAN_SKIP_DIRS for p in parts):
                continue
            if len(parts) >= 2 and parts[0] == "docs" and parts[1] == "archive":
                continue
            if name == "AGENTS.md" and len(parts) == 1:
                continue
            if name == "SKILL.md" and _legal_skill_rel(parts):
                continue
            wild.append((name, path))
    return sorted(wild, key=lambda pair: str(pair[1]))


def _find_wild_constitutions() -> list[Path]:
    """Backward-compatible subset: wild AGENTS.md paths only."""
    return [path for name, path in _scan_governance_files() if name == "AGENTS.md"]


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

    for name, wild in _scan_governance_files():
        print(f"WILD {name}: {wild.relative_to(REPO_ROOT)} [FAIL]", file=sys.stderr)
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
    """Validate a raw subagent verdict against the on-disk pack and persist it.

    R3: this function SIGNS a caller-written file, so it is a TEST-ONLY entry
    point. The guard lives HERE as well as in the CLI dispatch, because a Python
    caller can import this function directly and skip the command-line check.
    """
    from wqb_harness.skeptic_gate import validate_verdict, save_verdict

    if os.environ.get("WQB_ALLOW_OFFLINE_SKEPTIC_MOCK", "").strip() != "1":
        raise PermissionError(
            "verify_skeptic signs a caller-written verdict and is TEST-ONLY; "
            "run `uv run wqb skeptic` so the review happens inside Python "
            "(set WQB_ALLOW_OFFLINE_SKEPTIC_MOCK=1 for tests)"
        )

    camp = Path(campaign_dir)
    pack_path = camp / "audits" / f"skeptic_pack_{alpha_id}.json"
    if not pack_path.is_file():
        raise ValueError(f"missing skeptic pack: {pack_path}")
    pack = _read_json(pack_path)
    verdict = _read_json(Path(verdict_file))
    result = validate_verdict(verdict, pack=pack, mode=mode, campaign_dir=camp)
    if str(result.get("verdict", "")).upper() != "PASS":
        return {**result, "saved": None, "reason": "validate_verdict rejected"}
    # Carry the pack hash onto the final signed verdict file.
    signed = dict(result)
    signed["pack_sha256"] = pack.get("pack_sha256")
    # R3: pass the pack so the verdict and its deterministic evidence are signed
    # together; a verdict without that document is rejected by the confirmation desk.
    path = save_verdict(alpha_id, signed, campaign_dir=camp, pack=pack)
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
        # Empty lists/dicts are legitimate values for fields like do_not_reload;
        # only a missing key or an explicit None is a hard error.
        if key not in doc or doc[key] is None:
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
    # P1-3: mirror save_current_from_input exactly. An EMPTY alpha_index /
    # do_not_reload is a legitimate first-round state; rejecting {} made a freshly
    # initialised campaign fail its own constitution check. Only a MISSING key or an
    # explicit None (or a wrong type) is a hard error.
    for key in REQUIRED_CURRENT_FIELDS:
        if key not in doc or doc[key] is None:
            return {"ok": False, "reason": f"CURRENT.json missing required field: {key}"}
        if key == "alpha_index" and not isinstance(doc[key], dict):
            return {"ok": False, "reason": "CURRENT.json field alpha_index must be an object"}
        if key == "do_not_reload" and not isinstance(doc[key], list):
            return {"ok": False, "reason": "CURRENT.json field do_not_reload must be a list"}
        if key in {"campaign", "sha256"} and not str(doc[key]).strip():
            return {"ok": False, "reason": f"CURRENT.json required field {key} is empty"}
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


# --- Gap 5: ladder escape counters (deterministic state machine) -----------
def rollover_round(
    campaign_dir: str | Path,
    *,
    max_legs: int | None = None,
    force: bool = False,
) -> dict[str, Any]:
    """Start a new mining round on the SAME track, keeping the audit trail.

    There was no legal way to carry a track past its leg budget: `used_legs` only
    ever grew, and raising `--max-legs` is (correctly) refused as escalation. A
    second round therefore had to be a brand-new campaign, throwing away the
    dataset priors, dead-path evidence and repair lineage the first round had
    accumulated. This rolls the counter over instead:

      * previous `used_legs` is APPENDED to `prior_rounds_used_legs` (never
        overwritten, so the whole history stays auditable),
      * `round_id` increments, `used_legs` / `audit_used_legs` reset to 0,
      * per-round polish counters are archived next to them,
      * `max_legs` may be set explicitly for the new round (this is the ONLY
        sanctioned way to change the cap),
      * CURRENT.json is re-signed, so `verify-current` still passes.

    Refuses to roll a round that never spent a leg (nothing to archive) unless
    ``force`` is passed, because a no-op rollover would silently erase the
    evidence that a round was already closed.
    """
    from wqb_harness.core.task_exchange import atomic_write_text

    camp = Path(campaign_dir)
    path = camp / "CURRENT.json"
    if not path.is_file():
        return {"ok": False, "reason": "CURRENT.json missing"}
    try:
        doc = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        return {"ok": False, "reason": f"CURRENT.json invalid JSON: {exc}"}
    if not isinstance(doc, dict):
        return {"ok": False, "reason": "CURRENT.json not an object"}

    extra = doc.get("extra") if isinstance(doc.get("extra"), dict) else {}
    budget = extra.get("budget") if isinstance(extra.get("budget"), dict) else {}
    used = int(budget.get("used_legs", 0) or 0)
    audit_used = int(budget.get("audit_used_legs", 0) or 0)
    if used == 0 and audit_used == 0 and not force:
        return {
            "ok": False,
            "reason": (
                "round has spent 0 legs (used_legs=0, audit_used_legs=0); nothing "
                "to archive. Pass --force only if you are certain this round is over."
            ),
            "used_legs": used,
        }

    prior = list(budget.get("prior_rounds_used_legs") or [])
    prior.append({
        "round_id": int(budget.get("round_id", 1) or 1),
        "used_legs": used,
        "audit_used_legs": audit_used,
        "max_legs": int(budget.get("max_legs", 0) or 0),
        "audit_max_legs": int(budget.get("audit_max_legs", 0) or 0),
        "polish_legs_by_parent": dict(budget.get("polish_legs_by_parent") or {}),
        # §2.1: diagnose is a separate per-seed account, so archiving and resetting
        # only the polish half would let a rollover silently erase (or keep) the
        # wrong one. Both travel together.
        "diagnose_legs_by_parent": dict(budget.get("diagnose_legs_by_parent") or {}),
    })
    budget["prior_rounds_used_legs"] = prior
    budget["round_id"] = int(budget.get("round_id", 1) or 1) + 1
    budget["used_legs"] = 0
    budget["audit_used_legs"] = 0
    budget["polish_legs_by_parent"] = {}
    budget["diagnose_legs_by_parent"] = {}
    if max_legs is not None:
        if int(max_legs) <= 0:
            return {"ok": False, "reason": "--max-legs must be positive"}
        budget["max_legs"] = int(max_legs)
    extra["budget"] = budget
    doc["extra"] = extra
    doc.pop("sha256", None)
    body = json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=2)
    if len(body.encode("utf-8")) > CURRENT_LIMIT_BYTES:
        return {"ok": False, "reason": f"CURRENT.json exceeds {CURRENT_LIMIT_BYTES} bytes"}
    doc["sha256"] = hashlib.sha256(body.encode("utf-8")).hexdigest()
    atomic_write_text(path, json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=2))
    return {
        "ok": True,
        "round_id": budget["round_id"],
        "used_legs": 0,
        "prior_rounds_used_legs": prior,
        "max_legs": int(budget.get("max_legs", 0) or 0),
        "sha256": doc["sha256"],
    }


def update_campaign_counters(campaign_dir, *, dataset, checks, full_sharpe_ok,
                             two_year_sharpe, full_gate_passed, tech_fail=False,
                             leg_count=0, cfg=None):
    """Update atom_2y_stuck_batches / cooldown_rotation in CURRENT.json, rehashed."""
    from wqb_harness.core.config import load_settings
    from wqb_harness.core.task_exchange import atomic_write_text

    cfg = cfg if cfg is not None else load_settings()
    esc = cfg.get("escape_ladder") or {}
    stuck_limit = int(esc.get("atom_stuck_batches", 2))
    zero_limit = int(esc.get("cooldown_zero_pass_batches", 2))
    leg_limit = int(esc.get("cooldown_min_legs", 32))
    camp = Path(campaign_dir)
    path = camp / "CURRENT.json"
    doc = _read_json(path)
    extra = dict(doc.get("extra") or {})
    stuck = dict(extra.get("atom_2y_stuck_batches") or {})
    cool = dict(extra.get("cooldown_rotation") or {})
    directives: list[str] = []

    if tech_fail:
        pass  # TECH_FAIL is never evidence for an escape or a death.
    else:
        names = {str(c.get("name", "")).upper() for c in checks if isinstance(c, dict)}
        low_2y = "LOW_2Y_SHARPE" in names
        ladder = "IS_LADDER_SHARPE" in names
        # Never use ``ladder_val or 0 < limit``: None must stay UNKNOWN.
        has_2y = two_year_sharpe is not None
        if low_2y and not ladder and full_sharpe_ok and has_2y:
            stuck[dataset] = int(stuck.get(dataset, 0)) + 1
            if int(stuck[dataset]) >= stuck_limit:
                directives.append("ESCAPE_TO_DUAL_RA")
        else:
            stuck[dataset] = 0
        zkey = dataset + ":zero_batches"
        lkey = dataset + ":legs"
        if full_gate_passed:
            # FIX(ced11a4-audit): reset the SAME keys the failure branch increments.
            cool[dataset] = 0
            cool[zkey] = 0
            cool[lkey] = 0
        else:
            cool[zkey] = int(cool.get(zkey, 0)) + 1
            # FIX(ced11a4-audit): count actual legs, not a fixed +1.
            cool[lkey] = int(cool.get(lkey, 0)) + max(0, int(leg_count or 0))
            if int(cool[zkey]) >= zero_limit or int(cool[lkey]) >= leg_limit:
                directives.append("ROTATE_TO_COOLDOWN")
    extra["atom_2y_stuck_batches"] = stuck
    extra["cooldown_rotation"] = cool
    if directives:
        extra["escape_directives"] = directives
    doc["extra"] = extra
    # FIX(ced11a4-audit): use the SAME canonical serialization as verify_current
    # (indent=2, sort_keys=True) so the written hash actually verifies.
    body = json.dumps({k: v for k, v in doc.items() if k != "sha256"},
                      ensure_ascii=False, sort_keys=True, indent=2)
    doc["sha256"] = hashlib.sha256(body.encode("utf-8")).hexdigest()
    atomic_write_text(path, json.dumps(doc, ensure_ascii=False, indent=2))
    return doc


def verify_resume_readiness(campaign_dir):
    """Gap 5 fail-closed resume check: CURRENT+capsule hashes agree, no STOP."""
    camp = Path(campaign_dir)
    cur = verify_current(camp)
    cap = verify_capsule(camp)
    stop = (REPO_ROOT / ".state" / "STOP").exists()
    doc = _read_json(camp / "CURRENT.json")
    capsule = _read_json(camp / "context_capsule.json")
    linked = str(capsule.get("current_sha256", "")) == str(doc.get("sha256", ""))
    ok = bool(cur.get("ok")) and bool(cap.get("ok")) and linked and not stop
    return {"ok": ok, "current_ok": cur.get("ok"), "capsule_ok": cap.get("ok"),
            "hash_linked": linked, "stop": stop}

# --- Gap 2: knowledge flywheel hard locks ---
CANONICAL_DIR = REPO_ROOT / "knowledge" / "canonical"
CANONICAL_MAX_BYTES = 4096
SKELETONS_FILE = REPO_ROOT / "knowledge" / "templates" / "verified_skeletons.md"
SKELETONS_MAX_BYTES = 24 * 1024  # T2.4: hard byte cap on the verified-skeleton playbook
DEAD_PATHS_FILE = REPO_ROOT / ".agents" / "skills" / "wqb-repair" / "references" / "dead-paths.md"
DEAD_PATHS_REQUIRED = ("batch_id", "fail_label", "fail_basis", "sample_n")


def check_kb() -> int:
    """Fail-closed knowledge layout check: canonical <=4KB + required assets."""
    ok = True
    if not CANONICAL_DIR.is_dir():
        print("canonical/: MISSING", file=sys.stderr)
        ok = False
    else:
        files = sorted(CANONICAL_DIR.glob("*.md"))
        if not files:
            print("canonical/: NO_MD_FILES", file=sys.stderr)
            ok = False
        for p in files:
            size = p.stat().st_size
            status = "OK" if size <= CANONICAL_MAX_BYTES else "OVER"
            print(f"canonical/{p.name}: {size} bytes / {CANONICAL_MAX_BYTES} [{status}]")
            if status == "OVER":
                ok = False
    for label, path in (("verified_skeletons", SKELETONS_FILE), ("dead-paths", DEAD_PATHS_FILE)):
        status = "OK" if path.is_file() else "MISSING"
        if path.is_file() and label == "verified_skeletons":
            size = path.stat().st_size
            if size > SKELETONS_MAX_BYTES:
                status = "OVER"
                ok = False
            print(f"{label}: {status} {size}/{SKELETONS_MAX_BYTES}B")
        else:
            print(f"{label}: {status}")
            if not path.is_file():
                ok = False
    return 0 if ok else 1




def _exhaustion_from_index(campaign_dir: str | Path) -> dict[str, Any]:
    """T2.3(V9)/P0-2: exhaustion coverage derived from the on-disk index only.

    Two bugs fixed here. (1) A row's ``universe`` (TOP3000) is a simulation target,
    NOT a dataset: counting it made every campaign look like exactly ONE dataset
    however many libraries were mined. Datasets now come from the expression FIELDS
    via the local datafields cache, with the field prefix as a labelled fallback.
    (2) The returned keys never matched ``EXHAUSTION_DIMENSIONS``, so
    validate_exhaustion_claim could only ever see empty dimensions and REJECT.
    Both the aligned and the legacy key sets are returned.
    """
    idx = Path(campaign_dir) / "alpha-index.tsv"
    datasets: set[str] = set()
    dataset_prefixes: set[str] = set()
    operators: set[str] = set()
    fields: set[str] = set()
    buckets: set[str] = set()
    legs = 0
    field_dataset: dict[str, str] = {}
    try:
        from wqb_harness.core.storage import StorageManager

        _st = StorageManager()
        with _st._connect() as _conn:
            for _r in _conn.execute("SELECT field_id, dataset_id FROM datafields_cache"):
                if _r["field_id"] and _r["dataset_id"]:
                    field_dataset[str(_r["field_id"]).lower()] = str(_r["dataset_id"])
    except Exception:
        field_dataset = {}
    if idx.is_file():
        try:
            lines = idx.read_text(encoding="utf-8-sig").splitlines()
            if lines:
                header = lines[0].split("\t")
                for line in lines[1:]:
                    row = dict(zip(header, line.split("\t")))
                    legs += 1
                    expr = str(row.get("expression") or "")
                    try:
                        from wqb_harness.core.expr_shape import expression_shape

                        buckets.add(str(expression_shape(expr).get("bucket") or "unparsed"))
                    except Exception:
                        pass
                    used_fields: set[str] = set()
                    try:
                        from wqb_harness.core.ast_corrector import extract_identifiers

                        ops, used_fields = extract_identifiers(expr)
                        operators.update(str(o) for o in ops)
                        fields.update(str(f) for f in used_fields)
                    except Exception:
                        used_fields = set()
                    for fld in used_fields:
                        key = str(fld).lower()
                        ds = field_dataset.get(key)
                        if ds:
                            datasets.add(str(ds))
                        else:
                            # Without a catalogue, WQB price/volume primitives
                            # (close/open/high/low/volume/vwap/returns/...) all
                            # belong to pv1 on the platform. Collapse them to one
                            # canonical family so disk-derived stats stay
                            # deterministic on a fresh CI box (no local cache).
                            prefix = key.split("_")[0] if "_" in key else key
                            if prefix in {
                                "close", "open", "high", "low", "volume", "vwap",
                                "returns", "adv", "cap", "sharesout", "price",
                            }:
                                prefix = "pv"
                            dataset_prefixes.add(prefix)
        except OSError:
            pass
    if datasets:
        dataset_source = "datafields_cache"
    elif dataset_prefixes:
        dataset_source = "field_prefix"
    else:
        dataset_source = "unknown"
    disk_datasets = sorted(datasets) or sorted(dataset_prefixes)
    return {
        # aligned with EXHAUSTION_DIMENSIONS (skeptic_gate)
        "dataset": disk_datasets,
        "operator": sorted(operators),
        "field": sorted(fields),
        # legacy / supplementary keys kept for existing readers
        "dataset_count": len(disk_datasets),
        "dataset_source": dataset_source,
        "operator_set": sorted(operators),
        "field_set": sorted(fields),
        "shape_bucket_count": len(buckets),
        "total_legs": legs,
        "source": "alpha-index.tsv (disk-derived, not AI self-filled)",
    }

def _dead_path_field_families() -> dict[str, str]:
    """field_family -> DEAD / FROZEN_CANDIDATE / LEGACY, from dead-paths.md.

    L3 records carry field_family= because that is the only part of a death a
    precheck can actually test. precheck sees EXPRESSIONS, not simulation checks,
    so matching on a fail_label would either never fire or fire on everything. A
    dataset/field family is the unit a permanent death is declared over, so it is
    also the unit the gate can compare a draft against.
    """
    path = DEAD_PATHS_FILE
    if not path.is_file():
        return {}
    try:
        rows = [ln for ln in path.read_text(encoding="utf-8").splitlines()
                if ln.startswith("- ")]
    except OSError:
        return {}
    out: dict[str, str] = {}
    for line in rows:
        family = ""
        for chunk in line.split("|"):
            text = chunk.strip()
            if text.startswith("field_family="):
                family = text.split("=", 1)[1].strip().lower()
                break
        if not family:
            continue
        state = dead_path_status(line)
        if out.get(family) == "DEAD":
            continue
        out[family] = state
    return out


def dead_path_hits(expressions: list[str]) -> list[tuple[str, str]]:
    """[(state, field_family)] for draft expressions hitting a recorded death.

    Three states, and the difference is the point of the human gate:
      * DEAD             - a human confirmed it -> the caller blocks.
      * FROZEN_CANDIDATE - coverage proven, nobody confirmed -> warn only.
      * LEGACY           - written before the gate existed -> warn only; blocking
                           it would retroactively enforce a rule that did not
                           apply when the row was written.
    """
    if not expressions:
        return []
    known = _dead_path_field_families()
    if not known:
        return []
    from wqb_harness.core.axis import field_family as _ff

    hits: dict[tuple[str, str], bool] = {}
    for expr in expressions:
        fam = _ff(str(expr)).lower()
        state = known.get(fam)
        if state:
            hits[(state, fam)] = True
    return list(hits)


def confirm_dead(campaign_dir: str | Path, batch_id: str) -> int:
    """Human-only step: promote a FROZEN_CANDIDATE to a permanent DEAD path.

    L3 splits "the library looks dead to me" from "the library IS dead". The
    agent can only ever produce the first. This function is the second, and it
    exists as a separate command so the act is auditable and deliberate rather
    than a side effect of writing a summary.

    It rewrites the specific line, flipping confirmed=false to confirmed=true;
    nothing else about the record changes.
    """
    path = DEAD_PATHS_FILE
    if not path.is_file():
        print("confirm-dead FAILED: dead-paths.md missing", file=sys.stderr)
        return 2
    lines = path.read_text(encoding="utf-8").splitlines()
    hits = 0
    out: list[str] = []
    for line in lines:
        if line.startswith("- ") and f"batch_id={batch_id}" in line:
            if "confirmed=false" in line:
                out.append(line.replace("confirmed=false", "confirmed=true"))
                hits += 1
                continue
            if "confirmed=true" in line:
                hits += 1
                out.append(line)
                continue
        out.append(line)
    if not hits:
        print(
            f"confirm-dead FAILED: no dead-path record for batch_id={batch_id}",
            file=sys.stderr,
        )
        return 2
    from wqb_harness.core.task_exchange import atomic_write_text

    atomic_write_text(path, "\n".join(out) + "\n")
    print(f"confirm-dead ok batch_id={batch_id} status=DEAD")
    return 0


def dead_path_status(line: str) -> str:
    """DEAD / FROZEN_CANDIDATE / LEGACY for one dead-paths.md line.

    A record predating the confirmed field is LEGACY: it was written before the
    human gate existed, so it is treated as a candidate (warn, do not block).
    Blocking on legacy rows would retroactively enforce a rule that never
    applied when they were written, which is a different kind of dishonesty.
    """
    if "confirmed=true" in line:
        return "DEAD"
    if "confirmed=false" in line:
        return "FROZEN_CANDIDATE"
    return "LEGACY"
    

def kb_append(target: str, record: dict[str, Any], *, human_review: str = "",
              cfg: dict[str, Any] | None = None) -> int:
    """Deterministic structured append to the knowledge flywheel.

    * dead-paths: require batch_id/fail_label/fail_basis/sample_n; physically
      reject TECH_FAIL (network/timeout/syntax errors are not directional deaths).
    * verified-skeletons/canonical: require zero-FAIL + PC<0.70 evidence via
      hard gates, or an explicit human review. Hit-count telemetry is banned.
    """
    from wqb_harness.core.config import load_settings
    from wqb_harness.core.task_exchange import atomic_write_text

    cfg = cfg if cfg is not None else load_settings()
    if target == "dead-paths":
        missing = [k for k in DEAD_PATHS_REQUIRED if not record.get(k)]
        if missing:
            print(f"kb-append dead-paths FAILED: missing {missing}", file=sys.stderr)
            return 1
        if str(record.get("fail_label", "")).upper() == "TECH_FAIL":
            print("kb-append dead-paths FAILED: TECH_FAIL is not a directional death", file=sys.stderr)
            return 1
        # L3 (revision 3): three hard gates before a PERMANENT death is written.
        # dead-paths outlives the campaign that produced it, so an agent must not be
        # able to blacklist a library from its own summary. Every fact below is
        # recomputed from the ledger / signed audits, never read off the record.
        camp_dir = record.get("campaign_dir")
        if not camp_dir:
            print(
                "kb-append dead-paths FAILED: campaign_dir required (L3 gates are "
                "evaluated from the ledger, not from the record)",
                file=sys.stderr,
            )
            return 2
        from wqb_harness.core.dead_claim import evaluate_dead_claim

        claim = evaluate_dead_claim(camp_dir, record=record)
        if not claim["ok"]:
            print("kb-append dead-paths FAILED: NOT_READY_FOR_DEATH", file=sys.stderr)
            for gap in claim["gaps"]:
                print(f"  gap: {gap}", file=sys.stderr)
            print(
                "  -> this is a STALL (L2 axis freeze) or an unfinished review, "
                "not a permanent death",
                file=sys.stderr,
            )
            return 2
        # Gate 3: human split of authority. The agent may only record a CANDIDATE;
        # `wqb state confirm-dead` flips it to a permanent DEAD. This is the one
        # place in the harness where a machine cannot act alone.
        # L3 authority split: the agent can only record a CANDIDATE. Never
        # honour a `confirmed` field from the input JSON here; only the human
        # `wqb state confirm-dead` path may flip a dead-path to true.
        confirmed = False
        cov = claim["coverage"]
        verdict = claim["verdict"] or {}
        untested = claim["untested_paths"]
        line = (
            "- " + " | ".join(f"{k}={record[k]}" for k in DEAD_PATHS_REQUIRED)
            + f" | confirmed={'true' if confirmed else 'false'}"
            + f" | sample_n={cov['sample_n']} themes={cov['theme_count']}"
            + f" neuts={cov['neutralization_count']}"
            + f" | untested={'; '.join(untested)}"
            + f" | skeptic_sha256={verdict.get('pack_sha256', '')}"
            + "\n"
        )
        with DEAD_PATHS_FILE.open("a", encoding="utf-8") as fh:
            fh.write(line)
        state = "DEAD" if confirmed else "FROZEN_CANDIDATE"
        print(
            f"kb-append dead-paths ok batch={record['batch_id']} status={state}"
        )
        if not confirmed:
            print(
                "  -> written as confirmed=false (FROZEN_CANDIDATE; precheck warns "
                "only). A human must run `uv run wqb state confirm-dead "
                f"--campaign {camp_dir} --batch {record['batch_id']}` to make it "
                "permanent.",
                file=sys.stderr,
            )
        return 0
    if target in ("verified-skeletons", "canonical"):
        ban_hit_count = any(k in record for k in ("hit_count", "rule_usage", "win_rate"))
        if target == "verified-skeletons":
            # T2.4(V6): no hand-filled fail_count/pc, no arbitrary --human-review.
            # Only a HMAC-signed five-dimension health card with submit_enabled
            # True authorises a skeleton promotion.
            aid = str(record.get("alpha_id") or "")
            camp = record.get("campaign_dir")
            if not aid or not camp:
                print("kb-append verified-skeletons FAILED: alpha_id + campaign_dir required",
                      file=sys.stderr)
                return 1
            from wqb_harness.confirmation_desk import build_health_card
            card = build_health_card(aid, camp)
            if card.get("submit_enabled") is not True:
                print("kb-append verified-skeletons FAILED: health card submit_enabled is False",
                      file=sys.stderr)
                return 1
            expr = str(record.get("expression") or "")
            if not expr:
                print("kb-append verified-skeletons FAILED: expression required", file=sys.stderr)
                return 1
            from wqb_harness.core.optimization_guard import expression_structural_skeleton
            from wqb_harness.core.expr_shape import expression_shape
            skel = expression_structural_skeleton(expr)
            bucket = str(expression_shape(expr).get("bucket") or "unparsed")
            dest = SKELETONS_FILE
            body = dest.read_text(encoding="utf-8") if dest.is_file() else ""
            if skel in body:
                print("kb-append verified-skeletons FAILED: duplicate skeleton already recorded",
                      file=sys.stderr)
                return 1
            line = "\n" + "- " + str(record.get("note", ""))
            # Store the full skeleton as a stable token so the substring dedup
            # check is reliable (truncation can cut inside quotes/escapes).
            line += f" | alpha_id={aid} | bucket={bucket} | skeleton={skel}\n"
        else:
            hard_ok = (int(record.get("fail_count", 1)) == 0
                       and record.get("pc") is not None
                       and float(record["pc"]) < 0.70)
            human_ok = bool(human_review.strip())
            if ban_hit_count or not (hard_ok or human_ok):
                print("kb-append FAILED: need 0-FAIL + PC<0.70 or --human-review; hit-count banned",
                      file=sys.stderr)
                return 1
            name = str(record.get("filename") or "extra.md")
            if Path(name).name != name or not name.endswith(".md"):
                print("kb-append canonical FAILED: invalid filename", file=sys.stderr)
                return 1
            dest = CANONICAL_DIR / name
            line = "\n" + "- " + str(record.get("note", "approved entry")) + "\n"
        existing = dest.stat().st_size if dest.is_file() else 0
        cap = SKELETONS_MAX_BYTES if target == "verified-skeletons" else CANONICAL_MAX_BYTES
        if existing + len(line.encode("utf-8")) > cap:
            print(f"kb-append {target} FAILED: would exceed {cap} bytes",
                  file=sys.stderr)
            return 1
        with dest.open("a", encoding="utf-8") as fh:
            fh.write(line)
        print(f"kb-append {target} ok bytes={dest.stat().st_size}")
        return 0
    print(f"kb-append: unknown target {target!r}", file=sys.stderr)
    return 2

def register(subparsers: object) -> None:
    """Attach state subcommands to the wqb CLI parser."""
    state = subparsers.add_parser("state", help="State governance / constitution guard")  # type: ignore[attr-defined]
    ss = state.add_subparsers(dest="state_cmd")
    ss.add_parser("check-constitution", help="Check root constitution + 9 skills + no wild governance files")
    ss.add_parser("check-kb", help="Gap 2: canonical <=4KB + KB assets present")
    cdr = ss.add_parser("check-dead-readiness", help="Read-only L3 death readiness from disk (sample_n/themes/neuts/gaps)")
    cdr.add_argument("--campaign", required=True, help="Campaign dir to evaluate (disk facts only)")
    ka = ss.add_parser("kb-append", help="Gap 2: structured KB append with hard evidence")
    ka.add_argument("--target", required=True, choices=("dead-paths", "verified-skeletons", "canonical"))
    ka.add_argument("--record", required=True, help="JSON file with structured fields")
    ka.add_argument("--human-review", default="", help="Reviewer id for manual promotion")
    uc = ss.add_parser("update-counters", help="Gap 5: update CURRENT.json escape counters")
    uc.add_argument("--campaign", required=True)
    uc.add_argument("--dataset", required=True)
    uc.add_argument("--record", required=True, help="JSON: checks/full_sharpe_ok/two_year_sharpe/full_gate_passed/tech_fail")
    rc = ss.add_parser("resume-check", help="Gap 5: fail-closed capsule resume readiness")
    rc.add_argument("--campaign", required=True)
    pk = ss.add_parser("pack-skeptic", help="Build a <=8KB read-only skeptic task pack")
    pk.add_argument("--alpha-id", required=True)
    pk.add_argument("--input", default=None,
                    help="Optional JSON evidence bundle (readiness uses signed audits when omitted)")
    pk.add_argument("--campaign", default=None)
    pk.add_argument("--mode", default="readiness", choices=("readiness", "exhaustion"))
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
    cd_ = ss.add_parser(
        "confirm-dead",
        help="L3: promote a FROZEN_CANDIDATE dead-path to permanent DEAD (human only)",
    )
    cd_.add_argument("--campaign", required=True)
    cd_.add_argument("--batch", required=True, dest="batch_id")
    scp = ss.add_parser("save-capsule", help="Write context_capsule.json (note <=3 lines)")
    scp.add_argument("--campaign", required=True)
    scp.add_argument("--note", required=True)
    vcp = ss.add_parser("verify-capsule", help="Fail-closed capsule verification")
    vcp.add_argument("--campaign", required=True)
    rr = ss.add_parser(
        "rollover-round",
        help="Start a new round on the SAME track: archive used_legs, round_id += 1, "
             "optionally set the new --max-legs",
    )
    rr.add_argument("--campaign", required=True)
    rr.add_argument("--max-legs", type=int, default=None,
                    help="New track cap for the next round (the ONLY sanctioned way to raise it)")
    rr.add_argument("--force", action="store_true",
                    help="Roll over even when this round spent 0 legs")
    sf = ss.add_parser("sync-fields", help="Bulk-sync datafields_cache (0 sim quota; stale targets only)")
    sf.add_argument("--targets", required=True,
                    help="Comma-separated REGION/DELAY/UNIVERSE (e.g. USA/1/TOP3000,ASI/1/MINVOL1M)")
    sf.add_argument("--stale-days", type=int, default=None,
                    help="Override datafields_cache.stale_days (default from settings.yaml)")
    sf.add_argument("--dry-run", action="store_true", help="Plan only: touch nothing")
    so = ss.add_parser("sync-os", help="Incrementally sync submitted OS alphas into os_alphas_pnl (0 sim quota)")
    ef = ss.add_parser("export-field-index", help="Export per-dataset Field Evidence Pack JSON from datafields_cache")
    ef.add_argument("--region", required=True)
    ef.add_argument("--delay", type=int, default=1)
    ef.add_argument("--universe", required=True)
    ef.add_argument("--dataset", required=True)
    ef.add_argument("--db", default=None, help="Optional SQLite path (defaults to wqb_state.db)")
    ef.add_argument("--out-dir", default=None, help="Optional output root (defaults to data/field_profiles)")
    mt = ss.add_parser("merge-field-taxonomy", help="Verifier-validate and merge semantic categories JSON into a field profile")
    mt.add_argument("--profile", required=True, help="Path to exported dataset profile JSON")
    mt.add_argument("--taxonomy", required=True, help="Path to Producer/Verifier categories JSON")
    sfi = ss.add_parser("show-field-index", help="Context-safe two-stage reader: directory first, then --category slice")
    sfi.add_argument("--profile", required=True, help="Path to dataset profile JSON")
    sfi.add_argument("--category", default=None, help="Optional category name to slice field details")
    sfi.add_argument("--crowding", default=None, choices=("virgin", "low", "medium", "crowded"))
    so.add_argument("--regions", nargs="*", default=None,
                    help="Regions to sync (default: every region in settings.yaml -> regions)")
    so.add_argument("--stale-days", type=int, default=7,
                    help="Refresh rows older than this many days (default 7)")
    so.add_argument("--force", action="store_true", help="Re-fetch all rows ignoring freshness")
    ss.add_parser("sync-operators",
                  help="Live-sync operators_registry.json from GET /operators for the current account (0 sim quota)")



def os_book_verified_empty(region: str) -> bool:
    """True when sync-os recorded this region as a verified-empty OS pool."""
    path = REPO_ROOT / ".state" / "os_sync_state.json"
    try:
        doc = json.loads(path.read_text(encoding="utf-8-sig"))
        entry = (doc.get("regions") or {}).get(str(region).upper()) or {}
        return bool(entry.get("verified_empty", False))
    except Exception:  # noqa: BLE001 - missing watermark means NOT verified
        return False


def _cli_sync_os(args: object) -> int:
    """CLI for WQBAdapter.sync_os_alphas: refresh local OS book, record a water mark."""
    from datetime import datetime, timezone

    from wqb_harness.core.auth import create_session_cached
    from wqb_harness.core.config import load_settings
    from wqb_harness.core.storage import StorageManager
    from wqb_harness.core.task_exchange import atomic_write_text
    from wqb_harness.core.wqb_adapter import WQBAdapter

    cfg = load_settings()
    regions = list(getattr(args, "regions", None) or [])
    if not regions:
        regions = sorted(str(r) for r in (cfg.get("regions") or {}))
    if not regions:
        print("sync-os ERROR: no regions configured", file=sys.stderr)
        return 2
    stale_days = int(getattr(args, "stale_days", 7) or 7)
    force = bool(getattr(args, "force", False))

    session = create_session_cached(cfg)
    adapter = WQBAdapter(config=cfg, session=session)
    storage = StorageManager(config=cfg)
    counts: dict[str, int] = {}
    errors: list[str] = []
    for region in regions:
        reg = str(region).strip().upper()
        if not reg:
            continue
        try:
            counts[reg] = int(adapter.sync_os_alphas(
                reg, storage, stale_days=stale_days, force_refresh=force,
            ) or 0)
        except Exception as exc:  # noqa: BLE001 - one bad region must not abort the rest
            errors.append(f"{reg}: {exc}")
            print(f"sync-os WARN {reg}: {exc}", file=sys.stderr)

    # Water mark persists even for verified-empty regions (os_count == 0): that
    # is exactly the proof gate selfcorr needs for region_book_verified_empty.
    watermark = REPO_ROOT / ".state" / "os_sync_state.json"
    now_iso = datetime.now(timezone.utc).isoformat()
    try:
        prior: dict[str, Any] = {}
        if watermark.is_file():
            prior = json.loads(watermark.read_text(encoding="utf-8-sig")) or {}
        entries = prior.get("regions") if isinstance(prior.get("regions"), dict) else {}
        for reg, count in counts.items():
            entries[reg] = {
                "synced_at": now_iso,
                "os_count": count,
                "verified_empty": count == 0,
            }
        atomic_write_text(watermark, json.dumps(
            {"updated_at": now_iso, "regions": entries},
            ensure_ascii=False, indent=2, sort_keys=True,
        ))
    except Exception as exc:  # noqa: BLE001 - never fail the sync over its ledger
        errors.append(f"watermark: {exc}")
        print(f"sync-os WARN could not write {watermark}: {exc}", file=sys.stderr)

    rendered = "{" + ", ".join(f"{k}:{v}" for k, v in sorted(counts.items())) + "}"
    print(f"sync-os regions={len(regions)} synced={sum(counts.values())} counts={rendered}")
    return 1 if errors else 0

def _cli_sync_operators(args: object) -> int:
    """CLI for WQBAdapter.get_operators(force_refresh=True): live account-scoped registry."""
    from wqb_harness.core.auth import create_session_cached
    from wqb_harness.core.config import load_settings
    from wqb_harness.core.wqb_adapter import WQBAdapter

    cfg = load_settings()
    adapter = WQBAdapter(config=cfg, session=create_session_cached(cfg))
    before: set[str] = set()
    try:
        _old = json.loads(adapter.operators_cache_path.read_text(encoding="utf-8"))
        for _op in (_old if isinstance(_old, list) else []):
            if isinstance(_op, dict) and _op.get("name"):
                before.add(str(_op["name"]))
    except (OSError, ValueError):
        pass
    try:
        operators = adapter.get_operators(force_refresh=True)
    except Exception as exc:  # noqa: BLE001 - auth/network is a hard stop
        print(f"sync-operators FAILED: {exc}", file=sys.stderr)
        return 2
    after = {str(op.get("name") or "") for op in operators if isinstance(op, dict)}
    removed = sorted(n for n in (before - after) if n)
    suffix = " removed=" + ",".join(removed) if removed else ""
    print(f"sync-operators operators={len(operators)} path={adapter.operators_cache_path}{suffix}")
    return 0


def dispatch(args: object) -> int:
    cmd = getattr(args, "state_cmd", None)
    if cmd == "check-constitution":
        return check_constitution()
    if cmd == "check-kb":
        return check_kb()
    if cmd == "check-dead-readiness":
        from wqb_harness.core.dead_claim import evaluate_dead_claim

        camp = Path(args.campaign)
        claim = evaluate_dead_claim(camp)
        cov = claim["coverage"]
        gaps = claim["gaps"]
        print(
            f"check-dead-readiness campaign={camp} "
            f"sample_n={cov.get('sample_n', 0)} themes={cov.get('theme_count', 0)} "
            f"neuts={cov.get('neutralization_count', 0)} "
            f"ready={bool(claim['ok'])} gaps={len(gaps)}"
        )
        for gap in gaps:
            print(f"  gap: {gap}")
        if not claim["ok"]:
            print(
                "  -> L2/stall or unfinished review, NOT L3 death; "
                "switch axis (pivot_axis) or fix the gate, never declare a dataset dead"
            )
        return 0 if claim["ok"] else 2
    if cmd == "kb-append":
        try:
            rec = _read_json(Path(args.record))
        except (OSError, ValueError) as exc:
            print(f"state kb-append FAILED: {exc}", file=sys.stderr)
            return 1
        return kb_append(args.target, rec, human_review=args.human_review)
    if cmd == "confirm-dead":
        return confirm_dead(args.campaign, args.batch_id)
    if cmd == "update-counters":
        try:
            rec = _read_json(Path(args.record))
        except (OSError, ValueError) as exc:
            print(f"state update-counters FAILED: {exc}", file=sys.stderr)
            return 1
        doc = update_campaign_counters(
            args.campaign, dataset=args.dataset,
            checks=rec.get("checks") or [],
            full_sharpe_ok=bool(rec.get("full_sharpe_ok", False)),
            two_year_sharpe=rec.get("two_year_sharpe"),
            full_gate_passed=bool(rec.get("full_gate_passed", False)),
            tech_fail=bool(rec.get("tech_fail", False)),
            leg_count=int(rec.get("leg_count", 0) or 0),
        )
        print(f"update-counters stuck={doc['extra']['atom_2y_stuck_batches']} directives={doc['extra'].get('escape_directives', [])}")
        return 0
    if cmd == "rollover-round":
        r = rollover_round(
            args.campaign, max_legs=getattr(args, "max_legs", None),
            force=bool(getattr(args, "force", False)),
        )
        if not r.get("ok"):
            print(f"rollover-round REFUSED: {r.get('reason')}", file=sys.stderr)
            return 1
        print(
            f"rollover-round ok round_id={r['round_id']} used_legs=0 "
            f"max_legs={r['max_legs']} archived={len(r['prior_rounds_used_legs'])} "
            f"sha={str(r['sha256'])[:8]}"
        )
        return 0
    if cmd == "resume-check":
        r = verify_resume_readiness(args.campaign)
        print(f"resume-check ok={r['ok']} current={r['current_ok']} capsule={r['capsule_ok']} hash_linked={r['hash_linked']} stop={r['stop']}")
        return 0 if r["ok"] else 1
    if cmd == "pack-skeptic":
        from wqb_harness.skeptic_gate import pack_from_disk, pack_skeptic

        _mode = getattr(args, "mode", "readiness")
        try:
            if not getattr(args, "campaign", None):
                raise ValueError("--campaign is required for pack-skeptic")
            if _mode == "readiness":
                # BUG: readiness must NEVER read a hand-filled --input bundle; it
                # bypasses pack_from_disk and forges the evidence chain.
                pack = pack_from_disk(args.alpha_id, args.campaign)
            elif getattr(args, "input", None):
                # Exhaustion may attach supplementary prose, but the core
                # statistics are always overwritten from alpha-index.tsv.
                bundle = _read_json(Path(args.input))
                if not isinstance(bundle, dict):
                    raise ValueError("evidence bundle must be a JSON object")
                # FIX: disk stats are written LAST so the AI hand-filled
                # --input can never override the authoritative alpha-index facts.
                evidence = dict(bundle.get("exhaustion_evidence") or {})
                evidence.update(_exhaustion_from_index(args.campaign))
                evidence["source"] = "alpha-index.tsv (disk-derived, not AI self-filled)"
                pack = pack_skeptic(
                    args.alpha_id, campaign_dir=args.campaign,
                    exhaustion_evidence=evidence,
                )
            else:
                pack = pack_skeptic(
                    args.alpha_id, campaign_dir=args.campaign,
                    exhaustion_evidence=_exhaustion_from_index(args.campaign),
                )
        except (OSError, ValueError) as exc:
            print(f"state pack-skeptic FAILED: {exc}", file=sys.stderr)
            return 1
        except ValueError as exc:
            print(f"state pack-skeptic FAILED: {exc}", file=sys.stderr)
            return 1
        print(
            f"pack-skeptic alpha={args.alpha_id} bytes_ok=True "
            f"sha256={pack['pack_sha256'][:12]}"
        )
        return 0
    if cmd == "verify-skeptic":
        # R3 CLOSURE: this entry point signs a verdict file that the CALLER wrote.
        # `wqb skeptic` runs the review inside Python; going through state_gov here
        # re-opens the exact hole R3 closed, because the main agent can hand-write
        # a "PASS" and have save_verdict stamp it with a genuine _hmac. The path is
        # therefore gated behind the explicit offline switch (tests only).
        _mock_env = "WQB_ALLOW_OFFLINE_SKEPTIC_MOCK"
        if os.environ.get(_mock_env, "").strip() != "1":
            print(
                f"state verify-skeptic REFUSED: this path signs a caller-written "
                f"verdict. Use `uv run wqb skeptic --alpha-id <ID> --campaign <dir>` "
                f"so the review runs inside Python. (Tests only: set {_mock_env}=1.)",
                file=sys.stderr,
            )
            return 2
        try:
            result = verify_skeptic(
                args.alpha_id, args.verdict_file, args.campaign,
                mode=getattr(args, "mode", "readiness"),
            )
        except PermissionError as exc:
            print(f"state verify-skeptic REFUSED: {exc}", file=sys.stderr)
            return 2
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
    if cmd == "sync-os":
        return _cli_sync_os(args)
    if cmd == "sync-operators":
        return _cli_sync_operators(args)
    if cmd == "export-field-index":
        from wqb_harness.core.field_profiler import export_dataset_profile
        try:
            res = export_dataset_profile(
                region=args.region, delay=args.delay, universe=args.universe,
                dataset_id=args.dataset, db_path=args.db, out_dir=args.out_dir,
            )
        except (FileNotFoundError, ValueError) as exc:
            print(f"state export-field-index FAILED: {exc}", file=sys.stderr)
            return 1
        s = res["summary"]
        print(
            f"export-field-index path={res['profile_path']} fields={s['total_fields']} "
            f"matrix={s['matrix_count']} vector={s['vector_count']} blue_ocean={s['blue_ocean_count']}"
        )
        return 0
    if cmd == "merge-field-taxonomy":
        from wqb_harness.core.field_profiler import merge_field_taxonomy
        res = merge_field_taxonomy(args.profile, args.taxonomy)
        if not res.get("ok"):
            print(f"state merge-field-taxonomy FAILED: {res.get('errors')}", file=sys.stderr)
            return 1
        print(
            f"merge-field-taxonomy ok=True categories={res['categories']} "
            f"fields_covered={res['fields_covered']} path={res['profile_path']}"
        )
        return 0
    if cmd == "show-field-index":
        from wqb_harness.core.field_profiler import read_profile_slice
        try:
            out = read_profile_slice(args.profile, category=args.category, crowding=args.crowding)
        except (OSError, ValueError, KeyError) as exc:
            print(f"state show-field-index FAILED: {exc}", file=sys.stderr)
            return 1
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0
    if cmd == "sync-fields":
        from wqb_harness.core.auth import create_session_cached
        from wqb_harness.core.config import load_settings
        from wqb_harness.core.storage import StorageManager
        from wqb_harness.core.wqb_adapter import WQBAdapter
        from wqb_harness.pipelines.field_syncer import sync_all_targets

        cfg = load_settings()
        targets = [t for t in str(args.targets).split(",") if t.strip()]
        stale_days = getattr(args, "stale_days", None)
        dry_run = bool(getattr(args, "dry_run", False))
        if dry_run:
            # 0 network / 0 quota: no adapter or session is even constructed.
            result = sync_all_targets(
                adapter=object(), storage=None, targets=targets,
                skip_fresh=True, stale_days=stale_days or 14, dry_run=True, cfg=cfg,
            )
        else:
            session = create_session_cached(cfg)
            adapter = WQBAdapter(config=cfg, session=session)
            storage = StorageManager(config=cfg)
            result = sync_all_targets(
                adapter, storage, targets=targets,
                skip_fresh=True, stale_days=stale_days or 14, dry_run=False, cfg=cfg,
            )
        print(
            f"sync-fields targets={len(result['targets'])} "
            f"synced={result['total_datasets_synced']} "
            f"skipped_fresh={result['total_skipped_fresh']} "
            f"fields={result['total_fields_upserted']} "
            f"errors={len(result['errors'])}"
        )
        return 1 if result["errors"] else 0
    print(f"state: unknown or missing subcommand {cmd!r}", file=sys.stderr)
    return 2