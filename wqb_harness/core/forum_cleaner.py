"""Deterministic HTML & Water-Post Cleaner for WorldQuant BRAIN Forum Corpus.

Uses `BeautifulSoup` (`bs4`) + rule funnels to strip Zendesk HTML markup, drop low-SNR
water posts/comments ("感谢分享", "顶", etc.), and auto-extract FastExpr code templates
and standard WQB symptom tags with zero LLM token consumption.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

try:
    from bs4 import BeautifulSoup
except ImportError:  # pragma: no cover
    BeautifulSoup = None  # type: ignore[assignment]

_WATER_PATTERNS: re.Pattern[str] = re.compile(
    r"^(?:感谢(?:楼主|分享|大佬)?|谢谢(?:分享|大佬)?|顶+|沙发|前排|学习了?|收藏了?|mark|thanks?(?:\s+for\s+sharing)?|great\s+post|nice\s+share|upvoted?|支持|牛+|666+|\+1|👍+|\s*)+[!！.。~～]*$",
    flags=re.IGNORECASE,
)

_SYMPTOM_HINT_MAP: dict[str, tuple[str, ...]] = {
    "HIGH_TURNOVER": ("high_turnover", "turnover", "换手", "hump", "ts_target_tvr", "maxtrade"),
    "LOW_FITNESS": ("low_fitness", "fitness", "拟合度"),
    "LOW_SHARPE": ("low_sharpe", "sharpe", "夏普"),
    "LOW_SUB_UNIVERSE_SHARPE": ("low_sub_universe_sharpe", "sub-universe", "sub_universe", "subuniverse", "子宇宙", "小票"),
    "LOW_ROBUST_UNIVERSE_SHARPE": ("low_robust_universe_sharpe", "robust_universe", "robust universe"),
    "LOW_2Y_SHARPE": ("low_2y_sharpe", "2y sharpe", "last 2y", "近两年", "近2年", "os decay", "样本外衰减"),
    "CONCENTRATED_WEIGHT": ("concentrated_weight", "weight", "集中度", "单票权重", "truncation"),
    "SELF_CORRELATION": ("self_correlation", "self-correlation", "prod_correlation", "ppac", "自相关", "相关性", "vector_neut"),
    "LOW_MARGIN": ("low_margin", "margin", "bps", "万分之"),
}

# Platform fundamentals that must NOT be dropped just because a post has no
# FastExpr code or few votes (e.g. "Osmosis Points explained" is core knowledge).
# These tags feed KB Layer 2 retrieval alongside symptom tags.
_CONCEPT_HINT_MAP: dict[str, tuple[str, ...]] = {
    "OSMOSIS": ("osmosis", "osmotic", "daily os", "combined osmosis", "渗透"),
    "VALUE_FACTOR": ("value factor", " vf ", "vf=", "vf =", "价值因子"),
    "PYRAMID": ("pyramid", "pyramid multiplier", "金字塔", "theme multiplier", "effective pyramid"),
    "SUBMISSION": ("submission", "submit", "submittable", "提交", "active", "unsubmitted"),
    "COMBINED_ALPHA": ("combined alpha", "combo alpha", "superalpha", "超级因子", "组合因子"),
    "PYRAMID_THEME": ("theme", "power pool", "iqc", "主题", "比赛"),
    "GENIUS": ("genius", "等级", "score", "评分", "六维"),
}

_FASTEXPR_CALL_RE: re.Pattern[str] = re.compile(
    r"\b(?:ts_[a-z_]+|group_[a-z_]+|vec_[a-z_]+|winsorize|hump|trade_when|if_else|vector_neut|regression_proj|quantile|bucket|signed_power|scale|zscore|rank)\s*\([^;\n]{2,140}\)"
)


@dataclass
class CleanedPostResult:
    """Output of deterministic forum post cleaning and SNR scoring."""

    keep: bool
    clean_title: str
    clean_body: str
    symptom_tags: list[str] = field(default_factory=list)
    concept_tags: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)
    code_templates: list[str] = field(default_factory=list)
    drop_reason: str = ""


def strip_html_to_text(raw_html_or_text: str) -> str:
    """Strip Zendesk HTML tags, scripts, styles, and collapse excessive blank lines."""
    if not raw_html_or_text:
        return ""
    text = raw_html_or_text
    if "<" in text and ">" in text and BeautifulSoup is not None:
        soup = BeautifulSoup(text, "html.parser")
        for tag in soup(["script", "style", "nav", "footer", "noscript"]):
            tag.decompose()
        # Preserve inline code ticks around <code> / <pre>
        for code_tag in soup.find_all(["code", "pre"]):
            inner = code_tag.get_text(" ", strip=True)
            if inner:
                code_tag.replace_with(f" `{inner}` ")
        text = soup.get_text("\n")
    else:
        text = re.sub(r"<[^>]+>", " ", text)

    lines: list[str] = []
    for raw_line in text.splitlines():
        line = re.sub(r"[ \t]+", " ", raw_line).strip()
        if not line:
            if lines and lines[-1] != "":
                lines.append("")
            continue
        if is_water_comment(line):
            continue
        lines.append(line)
    return "\n".join(lines).strip()


def is_water_comment(text: str) -> bool:
    """Return True if a comment/line is pure social filler without research content."""
    stripped = text.strip()
    if not stripped:
        return True
    if _WATER_PATTERNS.match(stripped):
        return True
    if len(stripped) < 10 and not _FASTEXPR_CALL_RE.search(stripped):
        low = stripped.lower()
        if any(w in low for w in ("谢谢", "感谢", "学习", "支持", "厉害", "牛", "thanks", "nice", "good")):
            return True
    return False


def clean_forum_post_deterministic(
    *,
    title: str,
    body: str,
    comments: list[str] | None = None,
    vote_count: int = 0,
    min_votes_without_code: int = 3,
    min_body_chars: int = 25,
) -> CleanedPostResult:
    """Clean a raw forum post + comments and decide whether it passes the SNR filter."""
    clean_t = strip_html_to_text(title).replace("\n", " ").strip()
    clean_b = strip_html_to_text(body)

    kept_comments: list[str] = []
    for c in comments or []:
        cc = strip_html_to_text(str(c))
        if cc and not is_water_comment(cc):
            kept_comments.append(cc)

    combined = clean_b
    if kept_comments:
        combined = (clean_b + "\n\n[精选评论]\n" + "\n".join(f"- {c[:300]}" for c in kept_comments[:5])).strip()

    full_blob = f"{clean_t}\n{combined}"
    low_blob = full_blob.lower()

    code_matches: list[str] = []
    for m in _FASTEXPR_CALL_RE.finditer(full_blob):
        snippet = re.sub(r"\s+", " ", m.group(0)).strip()
        if snippet not in code_matches:
            code_matches.append(snippet)

    detected_symptoms: list[str] = []
    detected_keywords: list[str] = []
    for sym, hints in _SYMPTOM_HINT_MAP.items():
        for h in hints:
            if h in low_blob:
                if sym not in detected_symptoms:
                    detected_symptoms.append(sym)
                if h not in detected_keywords:
                    detected_keywords.append(h)

    detected_concepts: list[str] = []
    for concept, hints in _CONCEPT_HINT_MAP.items():
        for h in hints:
            if h in low_blob:
                if concept not in detected_concepts:
                    detected_concepts.append(concept)
                if h not in detected_keywords:
                    detected_keywords.append(h)

    if len(combined) < min_body_chars and not code_matches and not detected_concepts:
        return CleanedPostResult(
            keep=False,
            clean_title=clean_t,
            clean_body=combined,
            drop_reason="body_too_short_or_water",
        )

    # Platform fundamentals (Osmosis/VF/Pyramid...) are core knowledge even with
    # no code and low votes — never drop a post that teaches a concept.
    if (not code_matches and not detected_symptoms and not detected_concepts
            and int(vote_count) < min_votes_without_code):
        return CleanedPostResult(
            keep=False,
            clean_title=clean_t,
            clean_body=combined,
            drop_reason="low_vote_chatter_without_code_or_metrics",
        )

    return CleanedPostResult(
        keep=True,
        clean_title=clean_t or "Untitled WQB Note",
        clean_body=combined,
        symptom_tags=detected_symptoms,
        concept_tags=detected_concepts,
        keywords=detected_keywords[:12],
        code_templates=code_matches[:6],
    )
