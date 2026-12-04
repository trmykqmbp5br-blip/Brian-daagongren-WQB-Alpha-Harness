# Step 8E acceptance: freeze-handoff + context capsule + fail-closed verify.
from __future__ import annotations

import json

from wqb_harness import state_gov
from wqb_harness.cli import main


def _green_current(camp):
    camp.mkdir(parents=True, exist_ok=True)
    doc = {"campaign": camp.name, "alpha_index": {"rows": 1},
           "do_not_reload": ["batches/"]}
    inp = camp.parent / "in.json"
    inp.write_text(json.dumps(doc), encoding="utf-8")
    state_gov.save_current_from_input(camp, inp)


def test_freeze_handoff_requires_valid_current(tmp_path):
    camp = tmp_path / "camp"
    # no CURRENT -> fail
    try:
        state_gov.freeze_handoff(camp)
        assert False, "should fail without CURRENT.json"
    except ValueError:
        pass
    _green_current(camp)
    frozen = state_gov.freeze_handoff(camp)
    path = camp / "handoff_frozen.json"
    assert path.is_file()
    assert json.loads(path.read_text(encoding="utf-8"))["sha256"] == frozen["sha256"]


def test_capsule_save_verify_and_tamper(tmp_path):
    camp = tmp_path / "camp"
    _green_current(camp)
    cap = state_gov.save_capsule(camp, "line1\nline2\nline3")
    assert len(cap["note"]) == 3
    assert state_gov.verify_capsule(camp)["ok"] is True
    # tamper -> fail-closed
    path = camp / "context_capsule.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["note"] = ["tampered"]
    path.write_text(json.dumps(doc), encoding="utf-8")
    assert state_gov.verify_capsule(camp)["ok"] is False


def test_capsule_note_over_3_lines_rejected(tmp_path):
    camp = tmp_path / "camp"
    _green_current(camp)
    try:
        state_gov.save_capsule(camp, "a\nb\nc\nd")
        assert False, "should reject >3 lines"
    except ValueError:
        pass


def test_cli_capsule_commands(tmp_path):
    camp = tmp_path / "camp"
    _green_current(camp)
    assert main(["state", "freeze-handoff", "--campaign", str(camp)]) == 0
    assert main(["state", "save-capsule", "--campaign", str(camp),
                 "--note", "resume here"]) == 0
    assert main(["state", "verify-capsule", "--campaign", str(camp)]) == 0
