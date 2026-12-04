# Step 8D acceptance: knowledge弹药 docs + dataset prior aggregation.
from __future__ import annotations

import json
from pathlib import Path

from wqb_harness.core.config import PACKAGE_ROOT
from wqb_harness.ledger_digest import aggregate_dataset_priors


def test_knowledge_reference_docs_exist_and_under_80_lines():
    docs = [
        ".agents/skills/wqb-repair/references/pc-reducer.md",
        ".agents/skills/wqb-repair/references/margin-booster.md",
        ".agents/skills/wqb-repair/references/fitness-booster.md",
        "knowledge/templates/region_deadzones.md",
    ]
    for rel in docs:
        p = PACKAGE_ROOT.parent / rel
        assert p.is_file(), rel
        assert len(p.read_text(encoding="utf-8").splitlines()) <= 80, rel


def test_aggregate_dataset_priors(tmp_path):
    camp = tmp_path / "campaigns" / "c1"
    camp.mkdir(parents=True)
    (camp / "alpha-index.tsv").write_text(
        "alpha_id\tgate_status\tregion\tuniverse\tdelay\tsharpe\tmargin_bps\n"
        "A1\tPASS\tUSA\tTOP3000\t1\t1.5\t12\n"
        "A2\tREJECT\tUSA\tTOP3000\t1\t0.8\t8\n"
        "A3\tPASS\tDEU\tTOP500\t1\t1.2\t15\n",
        encoding="utf-8",
    )
    out = tmp_path / "priors.tsv"
    # capture stdout note
    res = aggregate_dataset_priors(tmp_path / "campaigns", out)
    assert res["groups"] == 2 and res["rows"] == 3
    lines = out.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 3
    assert lines[0].startswith("region\tuniverse\tdelay\tsamples")
    usa = [l for l in lines if l.startswith("USA\t")][0].split("\t")
    assert usa[3] == "2" and usa[4] == "0.500" and usa[5] == "1.1500"


def test_digest_cli_update_priors(tmp_path):
    from wqb_harness.cli import main

    camp = tmp_path / "camp"
    camp.mkdir()
    (camp / "alpha-index.tsv").write_text(
        "alpha_id\tgate_status\tregion\tuniverse\tdelay\tsharpe\tmargin_bps\n"
        "A1\tPASS\tUSA\tTOP3000\t1\t1.5\t12\n",
        encoding="utf-8",
    )
    assert main(["digest", "--campaign", str(camp), "--update-priors"]) == 0
    assert (PACKAGE_ROOT.parent / "knowledge" / "dataset_priors.tsv").is_file()
