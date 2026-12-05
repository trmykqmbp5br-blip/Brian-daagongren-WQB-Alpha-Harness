# Step 8D acceptance: knowledge弹药 docs + dataset prior aggregation.
from __future__ import annotations

import json
import re
from pathlib import Path

from wqb_harness.core.config import PACKAGE_ROOT
from wqb_harness.ledger_digest import aggregate_dataset_priors


def test_knowledge_reference_docs_exist_and_under_80_lines():
    """The knowledge layer holds PLATFORM mechanisms plus CITED conclusions.

    A first cleanup pass removed everything, including the forum-sourced mechanics
    (channel truths, region constraints, symptom levers). Those are reusable: each
    one names the community post ids it came from, so a later session can re-verify
    instead of trusting it. What must NOT exist is an uncited single-campaign
    conclusion - that is what the citation assertion below enforces.
    """
    docs = [
        "wqb_harness/kb/rules/routing_and_genius.md",
        "wqb_harness/kb/rules/expression_hygiene_and_tuning.md",
        "wqb_harness/kb/rules/agent_discipline_and_aqp.md",
        "wqb_harness/kb/rules/region_glb.md",
        "knowledge/templates/verified_skeletons.md",
        "knowledge/canonical/POLICY.md",
        "knowledge/canonical/PPA_and_ATOM_tracks.md",
        "knowledge/canonical/ASI_and_GLB_regions.md",
        "knowledge/canonical/SuperAlpha_playbook.md",
        ".agents/skills/wqb-repair/references/dead-paths.md",
        ".agents/skills/wqb-repair/references/pc-reducer.md",
        ".agents/skills/wqb-repair/references/margin-booster.md",
        ".agents/skills/wqb-repair/references/fitness-booster.md",
    ]
    for rel in docs:
        p = PACKAGE_ROOT.parent / rel
        assert p.is_file(), rel
        # Skeletons are a curated library, not a per-topic reference card.
        cap = 260 if rel.endswith("verified_skeletons.md") else 80
        assert len(p.read_text(encoding="utf-8").splitlines()) <= cap, rel


def test_campaign_war_stories_do_not_come_back():
    """Guard the cleanup: per-campaign conclusions must stay OUT of the shared layer.

    A future session that re-adds a "DEU 结论" style document (or a symptom
    dictionary built from one campaign) would re-introduce exactly the stale map
    the operator asked to remove. Campaign facts belong in campaigns/<id>/.
    """
    knowledge = PACKAGE_ROOT.parent / "knowledge"
    # The banned thing is a SINGLE-CAMPAIGN war story with no external citation,
    # not a whole directory. Two files fail that test by name:
    #   * DEU_model.md           - "verified families F1/F2/F3/F5" from one track
    #   * region_deadzones.md    - a region exclusion map drawn from a few runs
    # dataset_priors.tsv is NOT banned: `wqb digest --update-priors` regenerates it
    # mechanically, so it is machine output rather than a written conclusion.
    banned = ("DEU_model.md", "region_deadzones.md")
    for name in banned:
        assert not (knowledge / name).exists(), f"stale knowledge doc returned: {name}"

    # Everything that DOES live in canonical/ or the repair references must carry a
    # citation. Banning the directories outright (the previous version of this test)
    # threw away forum-sourced platform mechanics together with the campaign
    # anecdotes, which is why the docs had to be restored.
    cited_ok = re.compile(r"(Post\s*\d{6,}|forum_\d{6,}|\\bpost\\s*\\d+|实测)", re.I)
    for folder in (knowledge / "canonical",
                   PACKAGE_ROOT.parent / ".agents" / "skills" / "wqb-repair" / "references"):
        if not folder.is_dir():
            continue
        for doc in sorted(folder.glob("*.md")):
            if doc.name == "POLICY.md":
                continue
            text = doc.read_text(encoding="utf-8-sig")
            assert cited_ok.search(text), (
                f"{doc.relative_to(PACKAGE_ROOT.parent)} must cite a community post id "
                "or a measurable result; uncited campaign conclusions do not belong here"
            )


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
