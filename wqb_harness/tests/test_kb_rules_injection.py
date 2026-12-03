"""kb/rules handbooks must actually reach the task envelope.

They were prose only: AGENTS.md pointed at ``kb/rules/``, but no code loaded them, so an
embedded AI that never opened the files worked from a truncated handbook. They are now
part of ``build_pyramid_context`` -> ``envelope.context.kb_pyramid.rulebooks``, and every
station prompt points the model at them.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from wqb_harness.core.config import load_settings
from wqb_harness.core.kb_store import KBStore

CFG = load_settings()


def _kb() -> KBStore:
    return KBStore(config=CFG)


def test_rulebooks_load_and_exclude_the_index() -> None:
    kb = _kb()
    files = kb.list_rulebook_files()
    assert files, "kb/rules/*.md should ship with the repo"
    names = {p.name.lower() for p in files}
    assert "readme.md" not in names, "the index must not be injected as a rule"

    books = kb.load_rulebooks()
    assert {b["name"] for b in books} >= {
        "routing_and_genius",
        "expression_hygiene_and_tuning",
        "agent_discipline_and_aqp",
        "region_glb",
    }
    assert all(b["content"].strip() for b in books)


def test_region_chapter_is_scoped_to_its_region() -> None:
    kb = _kb()
    deu = {b["name"] for b in kb.load_rulebooks(region="DEU")}
    glb = {b["name"] for b in kb.load_rulebooks(region="GLB")}

    assert "region_glb" not in deu, "a DEU run must not pay for the GLB chapter"
    assert "region_glb" in glb
    # The generic handbooks apply everywhere.
    assert {"routing_and_genius", "expression_hygiene_and_tuning"} <= deu


def test_rulebooks_reach_the_pyramid_context() -> None:
    """The task envelope only reads context.kb_pyramid, so they must live there."""
    ctx = _kb().build_pyramid_context(
        region="GLB", delay=1, category="model", slot_type="PPA"
    )
    assert "rulebooks" in ctx
    names = [r["name"] for r in ctx["rulebooks"]]
    assert "region_glb" in names
    assert all(isinstance(r["content"], str) and r["content"] for r in ctx["rulebooks"])
    # The original 4 levels must be untouched.
    for level in (
        "level1_slot_and_syntax",
        "level2_vertical_playbooks",
        "level3_regional_and_blockers",
        "level4_community_fts",
    ):
        assert level in ctx


def test_rulebook_size_is_capped_by_config() -> None:
    cfg = dict(CFG)
    cfg["knowledge_base"] = {**(CFG.get("knowledge_base") or {}), "rulebook_max_chars": 50}
    kb = KBStore(config=cfg)
    books = kb.load_rulebooks(region="DEU")
    assert books
    assert all(len(b["content"]) <= 50 for b in books)


def test_every_station_prompt_points_at_the_rulebooks() -> None:
    from wqb_harness.pipelines.auto_task_runner import _system_prompt_for

    for task_type in (
        # seed_generation is intentionally minimal (GM/AEGIS cold start): no rulebooks.
        "hypothesis_spec",
        "symptom_optimization",
        "evolve_plan",
        "final_audit",
        "knowledge_distillation",
        "unrelated_future_task",
    ):
        prompt = _system_prompt_for(task_type)
        assert "rulebooks" in prompt, task_type

    # GM/AEGIS cold start: seed prompts must stay minimal and explicitly NOT
    # promise rulebooks that the envelope deliberately omits.
    seed_prompt = _system_prompt_for("seed_generation")
    assert "1-2 field" in seed_prompt and "2-4 basic ops" in seed_prompt
    assert "NO rulebooks" in seed_prompt
    assert "rulebooks" not in seed_prompt.lower().replace("no rulebooks", "")


def test_station3_requires_the_ablation() -> None:
    """AGENTS.md Station 3 promises a pre-submit redundancy ablation."""
    from wqb_harness.core.prompts import FinalReviewResponse, build_final_review_prompts
    from wqb_harness.pipelines.auto_task_runner import _system_prompt_for

    assert "ABLATION" in _system_prompt_for("final_audit").upper()
    sys_prompt, _user = build_final_review_prompts(
        alpha_id="A1",
        expression="rank(close)",
        field_descriptions=[],
        metrics={},
        yearly_stats=[],
    )
    assert "ABLATION" in sys_prompt.upper()
    # Optional in the schema so older task results still validate.
    item = FinalReviewResponse(
        economic_explanation="e",
        high_value_meaning="h",
        long_short_rationale="l",
        counter_arguments_and_risks=["r1", "r2"],
        verdict="RECOMMEND",
        platform_description="Idea: x; Rationale for data used: y; Rationale for operators used: z",
    )
    assert item.redundant_terms == []
