"""Deterministic HTML & Water-Post Cleaner for WorldQuant BRAIN Forum Corpus.

Uses BeautifulSoup (bs4) + rule funnels to strip Zendesk HTML markup, drop low-SNR
water posts/comments, and auto-extract FastExpr code templates and symptom tags.

v2 (structure-preserving): tables / headings / multi-line <pre><code> blocks are kept as
Markdown (pipe tables, ATX headings, fenced code); inline tags never force line breaks.
Adds Gopher-style repetition filtering, normalized-content fingerprint dedup, and
structure-aware truncation that never cuts a fenced code block in half.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from typing import Any

try:
    from bs4 import BeautifulSoup, NavigableString, Tag
except ImportError:  # pragma: no cover
    BeautifulSoup = None  # type: ignore[assignment]
    NavigableString = None  # type: ignore[assignment]
    Tag = None  # type: ignore[assignment]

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

# Platform fundamentals + five core themes that must NOT be dropped just because a
# post has no FastExpr code or few votes. These tags feed KB Layer 2 retrieval.
_CONCEPT_HINT_MAP: dict[str, tuple[str, ...]] = {
    "OSMOSIS": ("osmosis", "osmotic", "daily os", "combined osmosis", "渗透"),
    "VALUE_FACTOR": ("value factor", " vf ", "vf=", "vf =", "价值因子"),
    "PYRAMID": ("pyramid", "pyramid multiplier", "金字塔", "theme multiplier", "effective pyramid"),
    "SUBMISSION": ("submission", "submit", "submittable", "提交", "active", "unsubmitted"),
    "COMBINED_ALPHA": ("combined alpha", "combo alpha", "superalpha", "超级因子", "组合因子"),
    "PYRAMID_THEME": ("theme", "power pool", "iqc", "主题", "比赛"),
    "GENIUS": ("genius", "等级", "score", "评分", "六维"),
    "WORKFLOW_AGENT": (
        "workflow", "agent", "mcp", "skill", "harness", "claude", "codex",
        "工作流", "自动化", "并发", "429", "rate limit", "退避", "多线程",
    ),
    "DATA_EXPLORATION": (
        "dataset", "datafield", "coverage", "backfill", "ts_backfill", "group_backfill",
        "数据集", "字段", "覆盖率", "缺失值", "回填", "vector", "matrix",
    ),
    "ROBUSTNESS_AUDIT": (
        "overfit", "out-of-sample", "pnl", "drawdown", "ablation", "过拟合", "样本外",
        "稳健性", "回撤", "消融", "参数敏感", "厂字", "dsr",
    ),
    "TUNING_AND_NEUT": (
        "neutralization", "decay", "truncation", "subindustry", "statistical", "crowding",
        "中性化", "衰减", "截断", "换手", "量纲", "去极值", "正交",
    ),
    "PYTHON_ALPHA_AND_TRACKS": (
        "python alpha", "brain labs", "power pool", "ppa", "atom", "region agnostic",
        "ra parent", "glb", "asi", "eur", "ind", "usa", "delay 0", "delay 1",
    ),
}

_FASTEXPR_CALL_RE: re.Pattern[str] = re.compile(
    r"\b(?:ts_[a-z_]+|group_[a-z_]+|vec_[a-z_]+|winsorize|hump|trade_when|if_else|vector_neut|"
    r"regression_proj|quantile|bucket|signed_power|scale|zscore|rank|normalize|truncate|subtract|"
    r"add|multiply|divide|log|sqrt|abs|reverse|inverse|densify|pasteurize|tail|sigmoid|power|"
    r"rank_by_side)\s*\([^;\n]{2,140}\)"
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
    content_fingerprint: str = ""


def _bs4_node_to_markdown(node: Any) -> str:
    """Convert a BeautifulSoup node to Markdown, preserving headings, tables, lists & code fences."""
    def render(n: Any) -> str:
        if isinstance(n, NavigableString):
            return str(n)
        if not isinstance(n, Tag):
            return ""
        name = (n.name or "").lower()
        inner = "".join(render(c) for c in n.children)
        if name in {"script", "style", "nav", "footer", "noscript"}:
            return ""
        if name in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            level = min(int(name[1]) + 1, 6)  # h1 -> ##
            return "\n\n" + "#" * level + " " + inner.strip() + "\n\n"
        if name == "pre":
            # Zendesk wraps code lines in nested <p>/<div>; get_text("\n") keeps
            # each line on its own line instead of gluing them together.
            code_text = n.get_text("\n")
            return "\n\n```\n" + code_text.strip("\n") + "\n```\n\n"
        if name == "code":
            if n.parent and getattr(n.parent, "name", "") == "pre":
                return inner
            return "`" + n.get_text().strip() + "`"  # inline, NO newlines
        if name == "table":
            return _bs4_table_to_markdown(n)
        if name == "li":
            return "- " + inner.strip() + "\n"
        if name in {"p", "div", "blockquote", "tr", "section", "article"}:
            return "\n" + inner.strip() + "\n"
        if name == "br":
            return "\n"
        if name in {"ul", "ol"}:
            return "\n" + inner.rstrip() + "\n"
        return inner  # inline tags — never force a newline

    text = render(node)
    # Collapse whitespace only OUTSIDE fenced code blocks so code indentation survives.
    parts = text.split("```")
    for i in range(0, len(parts), 2):
        parts[i] = re.sub(r"[ \t]+", " ", parts[i])
        parts[i] = re.sub(r" *\n *", "\n", parts[i])
        parts[i] = re.sub(r"\n{3,}", "\n\n", parts[i])
    text = "```".join(parts)
    return text.strip()


def _bs4_table_to_markdown(table: Any) -> str:
    """Render an HTML <table> as a standard Markdown pipe table."""
    rows: list[list[str]] = []
    for tr in table.find_all("tr"):
        cells = tr.find_all(["th", "td"])
        if not cells:
            continue
        rows.append([re.sub(r"\s+", " ", c.get_text(" ", strip=True)).replace("|", "\\|") for c in cells])
    if not rows:
        return ""
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    out = ["| " + " | ".join(rows[0]) + " |", "| " + " | ".join(["---"] * width) + " |"]
    for r in rows[1:]:
        out.append("| " + " | ".join(r) + " |")
    return "\n\n" + "\n".join(out) + "\n\n"


def _filter_and_normalize_lines(text: str) -> str:
    """Drop water/comment lines and normalize blank lines outside fenced code blocks."""
    lines: list[str] = []
    in_fence = False
    for raw_line in text.splitlines():
        if raw_line.strip().startswith("```"):
            in_fence = not in_fence
            lines.append(raw_line.rstrip())
            continue
        if in_fence:
            lines.append(raw_line.rstrip())  # never water-filter code lines
            continue
        line = re.sub(r"[ \t]+", " ", raw_line).strip()
        if not line:
            if lines and lines[-1] != "":
                lines.append("")
            continue
        if is_water_comment(line):
            continue
        lines.append(line)
    return "\n".join(lines).strip()


def strip_html_to_text(raw_html_or_text: str) -> str:
    """Strip Zendesk HTML to structure-preserving Markdown (tables/headings/fenced code)."""
    if not raw_html_or_text:
        return ""
    text = raw_html_or_text
    if not ("<" in text and ">" in text):
        # Plain text still needs the same water-line filtering as the HTML path.
        return _filter_and_normalize_lines(text)
    if BeautifulSoup is None:  # pragma: no cover
        return re.sub(r"<[^>]+>", " ", text).strip()

    try:  # optional markdownify path
        from markdownify import markdownify as _markdownify  # type: ignore
        soup_check = BeautifulSoup(text, "html.parser")
        if soup_check.find(["table", "pre", "h1", "h2", "h3", "h4"]):
            md = _markdownify(text, heading_style="ATX", bullets="-",
                              strip=["script", "style", "nav", "footer", "noscript"])
            text = md if md.strip() else _bs4_node_to_markdown(BeautifulSoup(text, "html.parser"))
        else:
            text = _bs4_node_to_markdown(BeautifulSoup(text, "html.parser"))
    except Exception:
        text = _bs4_node_to_markdown(BeautifulSoup(text, "html.parser"))

    return _filter_and_normalize_lines(text)


def truncate_at_structure_boundary(text: str, max_chars: int) -> str:
    """Truncate Markdown at heading/paragraph/sentence boundary without breaking code fences."""
    if not text or max_chars <= 0 or len(text) <= max_chars:
        return text
    window = text[:max_chars]
    if window.count("```") % 2 == 1:
        fence_pos = window.rfind("```")
        if fence_pos > 0:
            window = window[:fence_pos].rstrip()
    floor = int(len(window) * 0.75)
    for sep in ("\n## ", "\n### ", "\n\n", "\n", "。", "！", "？", ". ", "! ", "? "):
        pos = window.rfind(sep, floor)
        if pos != -1:
            cut = window[:pos].rstrip() if sep.startswith("\n#") else window[: pos + len(sep)].rstrip()
            return f"{cut}\n\n[...内容超过 {max_chars} 字符已按结构边界截断，完整正文见 kb_index.db...]"
    return f"{window.rstrip()}\n\n[...内容超过 {max_chars} 字符已截断，完整正文见 kb_index.db...]"


def compute_content_fingerprint(text: str) -> str:
    """Normalized-content SHA-256 prefix (16 hex chars) for repost dedup; '' for short text."""
    if not text or len(text) < 120:
        return ""
    normalized = re.sub(r"[^0-9a-zA-Z\u4e00-\u9fff]+", "", text).lower()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]


def _duplicate_line_ratio(text: str) -> float:
    """Gopher-style ratio of repeated lines among non-trivial lines."""
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in text.splitlines() if len(ln.strip()) >= 10]
    if len(lines) < 3:
        return 0.0
    seen: set[str] = set()
    dup = 0
    for ln in lines:
        if ln in seen:
            dup += 1
        else:
            seen.add(ln)
    return dup / len(lines)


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
    min_votes_without_code: int = 1,
    min_body_chars: int = 25,
    long_post_keep_chars: int = 300,
    max_dup_line_ratio: float = 0.55,
    max_code_templates: int = 12,
    max_keywords: int = 20,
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
        combined = (clean_b + "\n\n[精选评论]\n" + "\n".join(f"- {c[:600]}" for c in kept_comments[:8])).strip()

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

    fingerprint = compute_content_fingerprint(clean_b)

    # Hard floor from settings.yaml (cleaner_min_body_chars, default 25).
    if len(combined) < min_body_chars and not code_matches and not detected_concepts:
        return CleanedPostResult(keep=False, clean_title=clean_t, clean_body=combined,
                                 drop_reason="body_too_short_or_water", content_fingerprint=fingerprint)
    # Short/no-signal posts with no code/tags and only trivial votes are chatter.
    # long_post_keep_chars protects substantive long-form posts from this rule.
    if (len(combined) < long_post_keep_chars and not code_matches
            and not detected_symptoms and not detected_concepts
            and int(vote_count) <= min_votes_without_code):
        return CleanedPostResult(keep=False, clean_title=clean_t, clean_body=combined,
                                 drop_reason="body_too_short_or_water", content_fingerprint=fingerprint)

    if not code_matches and _duplicate_line_ratio(combined) > max_dup_line_ratio:
        return CleanedPostResult(keep=False, clean_title=clean_t, clean_body=combined,
                                 drop_reason="high_line_repetition", content_fingerprint=fingerprint)

    has_structure = "## " in combined or "| --- |" in combined or "```" in combined
    protected = (
        bool(code_matches) or bool(detected_symptoms) or bool(detected_concepts)
        or int(vote_count) >= min_votes_without_code
        or len(combined) >= long_post_keep_chars or has_structure
    )
    if not protected:
        return CleanedPostResult(keep=False, clean_title=clean_t, clean_body=combined,
                                 drop_reason="low_vote_chatter_without_code_or_metrics",
                                 content_fingerprint=fingerprint)

    return CleanedPostResult(
        keep=True,
        clean_title=clean_t or "Untitled WQB Note",
        clean_body=combined,
        symptom_tags=detected_symptoms,
        concept_tags=detected_concepts,
        keywords=detected_keywords[:max_keywords],
        code_templates=code_matches[:max_code_templates],
        content_fingerprint=fingerprint,
    )
