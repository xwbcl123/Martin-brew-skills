#!/usr/bin/env python3
"""Deterministic quality evaluator for Martin PPTX decks (.pptx) and Outlines (.md).

Checks structural navigation (TOC, TOC page ranges, breadcrumbs, long-deck sub-segments), dynamic
chapter-divider thresholds, closing Thank You + Takeaway (trailing appendix allowed), visual-first
coverage, audience role boundaries (advise vs decide), process-trace leakage, banned wording,
anti-confusion list numbering, CJK line-break and language tags, transparent generated visuals,
and speaker notes.

Outputs a skill-creator-compatible grading.json (expectations + warnings) and exits 0 if all
checks pass, 1 otherwise. Warnings never fail the run.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from pptx import Presentation
from pptx.oxml.ns import qn

TOC_TITLE_RE = re.compile(r"(?:目录|议程|contents|agenda|table\s+of\s+contents)", re.IGNORECASE)
CHAPTER_TITLE_RE = re.compile(r"(?:章节过渡|第\s*[一二三四五六七八九十0-9]+\s*[章节部分]|chapter|section|part\s+[0-9])", re.IGNORECASE)
THANKS_RE = re.compile(r"(?:thank\s*you|thanks|谢谢|致谢|感谢)", re.IGNORECASE)
TAKEAWAY_RE = re.compile(r"(?:takeaway|summary|总结|核心结论|关键要点|核心启示|一号前提|下一步)", re.IGNORECASE)
NEXT_STEP_TITLE_RE = re.compile(r"(?:下一步|next\s+steps)", re.IGNORECASE)
APPENDIX_RE = re.compile(r"(?:附录|appendix|annex|backup)", re.IGNORECASE)
OVERREACH_RE = re.compile(r"(?:请[^，。；\n]{0,8}(?:判断|拍板|决定|把关|定夺)|请示)")
PROCESS_LEAK_RE = re.compile(r"(?:不纳入本报告|口误已校准|仅供输入|按你要求(?:删除|调整)|内部草稿)")
# Build-process labels that must never be printed on a slide; speaker notes may keep them as presenter cues,
# and Outlines / specs use them as planning vocabulary.
SLIDE_ONLY_LEAK_RE = re.compile(r"章节过渡")
BANNED_WORDING_RE = re.compile(r"(?:竞对|同一攻击)")
LEGAL_METRIC_RE = re.compile(r"(?:Art\.|Article|第\s*\d+\s*条|202\d-\d{2}|20[23]\d\s*年|\bEU\s*\d+|\bISO\s*\d+)")
# Bare list numeral: "1. x", "1、x", "1)x", "1．x" or "1 x". The (?!\d) guard keeps years / multi-digit numbers
# out; the space form skips quantities such as "8 个代表处", "6 月", "3 方", "7 + 10", "6 张".
QUANTITY_FOLLOW = r"[个月年日天周张份项条家国部方幕步人次款类种层位名台套件证所只轮期季批支场段篇页组版级倍句道遍门+\-×xX%~至到/:：]"
BARE_LIST_RE = re.compile(r"^\s*[1-9](?!\d)(?:[.、)．]\s*|\s+(?!" + QUANTITY_FOLLOW + r"))(?=\S)")
CIRCLED_OR_BADGE_RE = re.compile(r"[①②③④⑤⑥⑦⑧⑨⑩]")
BADGE_TEXT_RE = re.compile(r"^\s*(?:[1-9]|[①②③④⑤⑥⑦⑧⑨])\s*$")
CJK_RE = re.compile(r"[\u4e00-\u9fff]")
SOURCE_RE = re.compile(r"(?:source|来源|出处|依据)", re.IGNORECASE)
SUBSEGMENT_RE = re.compile(r"(?:｜|\||\b\d+\.\d+\b)")
PAGE_RANGE_RE = re.compile(
    r"(?:第\s*(\d{1,3})\s*(?:[-–—~至到]\s*(\d{1,3}))?\s*页|\b[Pp]\.?\s*(\d{1,3})\s*(?:[-–—~]\s*[Pp]?\.?\s*(\d{1,3}))?\b)"
)
BREADCRUMB_NAME_RE = re.compile(r"^(?:breadcrumb|chapter_tag)", re.IGNORECASE)
LEGACY_DIVIDER_NAMES = ("chapter_panel", "chapter_icon", "chapter_sep_line", "chapter_title", "chapter_badge")
# Structured diagram parts (timeline, flow, chain, hub, radar ...) named by template builders.
DIAGRAM_NAME_RE = re.compile(
    r"(?:^|[-_ ])(?:tl|timeline|arrow|stage|flow|diagram|hub|chain|node|step|radar|ring|funnel|chevron|matrix)(?:[-_ \d]|$)",
    re.IGNORECASE,
)
# Containers and chrome that must never count as visuals.
DECOR_NAME_RE = re.compile(r"(?:icon|glyph|logo|badge|bullet|dot|footer|breadcrumb|chapter_tag|progress|watermark)", re.IGNORECASE)
NON_DIAGRAM_LINE_RE = re.compile(r"(?:rule|sep|divider|footer|underline|hbar|bar)", re.IGNORECASE)
# Generated assets must be named explicitly (luna_*, gen_*, visual_<id>, cover_visual ...); a bare "visual" or
# "Picture 3" has unknown provenance (it may be an evidence screenshot) and is reported, not judged.
GENERATED_NAME_RE = re.compile(r"(?:luna|gen_|generated|illus|cutout|asset|infographic|(?:^|_)visual_|_visual$)", re.IGNORECASE)
PHOTO_NAME_RE = re.compile(r"(?:photo|screenshot|screen|evidence|cert|scan|logo|still|frame)", re.IGNORECASE)

PICTURE = 13
MIN_PICTURE_RATIO = 0.004   # below this a picture is an icon/glyph, not a visual
HERO_PICTURE_RATIO = 0.06   # one picture at >= 6% of the slide carries the page
HERO_PICTURE_SUM = 0.08     # or several pictures summing to >= 8%
VISUAL_COVERAGE_MIN = 0.60

# Stable ids for the 14 deck checks, in evaluation order (used by evals/regression-matrix.json and tests).
PPTX_CHECK_IDS = (
    "toc", "toc_page_ranges", "breadcrumbs", "breadcrumb_subsegment", "chapter_threshold", "closing",
    "visual_first", "authority_and_leak", "numbering", "banned_wording", "cjk_linebreak", "cjk_lang",
    "generated_alpha", "notes_sources",
)


def _slide_texts(slide) -> tuple[str, list[str], list[str]]:
    """Return (title_text, body_texts, paragraph_lines)."""
    title_text = ""
    if slide.shapes.title and slide.shapes.title.has_text_frame:
        title_text = slide.shapes.title.text_frame.text.strip()
    all_texts: list[str] = []
    lines: list[str] = []
    for shp in slide.shapes:
        if not shp.has_text_frame:
            continue
        txt = shp.text_frame.text.strip()
        if not txt:
            continue
        all_texts.append(txt)
        for p in shp.text_frame.paragraphs:
            ptxt = p.text.strip()
            if ptxt:
                lines.append(ptxt)
    return title_text, all_texts, lines


def _slide_notes(slide) -> str:
    try:
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
            return slide.notes_slide.notes_text_frame.text.strip()
    except Exception:
        pass
    return ""


def _heading_text(slide) -> str:
    """Title placeholder text, or the first text near the top when the deck uses plain text boxes."""
    title_text, _, _ = _slide_texts(slide)
    if title_text:
        return title_text
    tops = sorted(
        (s for s in slide.shapes if s.has_text_frame and s.text_frame.text.strip() and s.top.inches < 1.6),
        key=lambda s: s.top,
    )
    return tops[0].text_frame.text.strip() if tops else ""


def _is_appendix_slide(slide) -> bool:
    """Heading (title placeholder or any text in the top band) names an appendix / annex / backup page."""
    if APPENDIX_RE.search(_heading_text(slide)):
        return True
    return any(
        s.has_text_frame and s.top.inches < 1.6 and APPENDIX_RE.match(s.text_frame.text.strip())
        for s in slide.shapes
    )


def _is_toc_slide(slide, idx: int) -> bool:
    if idx > 3:
        return False
    title_text, all_texts, _ = _slide_texts(slide)
    if TOC_TITLE_RE.search(title_text):
        return True
    # Also recognize explicit toc_* card structures from template builders
    toc_cards = [s for s in slide.shapes if s.name.startswith("toc_") or "agenda" in s.name.lower()]
    if len(toc_cards) >= 2:
        return True
    # Fallback: short top heading shape containing 目录/Agenda
    for shp in slide.shapes:
        if shp.has_text_frame and shp.top.inches < 1.5 and TOC_TITLE_RE.search(shp.text_frame.text):
            return True
    return False


def _toc_module_count(slide) -> int:
    toc_cards = [s for s in slide.shapes if re.match(r"^toc_\d+$", s.name)]
    if toc_cards:
        return len(toc_cards)
    badges = [s for s in slide.shapes if re.match(r"^toc_badge_\d+$", s.name)]
    if badges:
        return len(badges)
    # Number badges ("1".."9", "①".."⑨") as the only text of a shape in the body area: one per module.
    badge_texts = {
        s.text_frame.text.strip()
        for s in slide.shapes
        if s.has_text_frame and 1.0 <= s.top.inches <= 6.6 and BADGE_TEXT_RE.match(s.text_frame.text)
    }
    if 2 <= len(badge_texts) <= 8:
        return len(badge_texts)
    # Heuristic: count top-level card headings or circled numbers in body area
    body_circled = set()
    cards = []
    for s in slide.shapes:
        if s.top.inches >= 1.3 and s.top.inches <= 6.4 and s.width.inches >= 1.5 and s.height.inches >= 1.5:
            if not s.has_text_frame or not s.text_frame.text.strip():
                cards.append(s)
        if s.has_text_frame and s.top.inches >= 1.2 and s.top.inches <= 6.5:
            for m in CIRCLED_OR_BADGE_RE.findall(s.text_frame.text):
                body_circled.add(m)
    if 2 <= len(body_circled) <= 8:
        return len(body_circled)
    if 2 <= len(cards) <= 8:
        return len(cards)
    return 0


def _toc_page_ranges(slide) -> list[tuple[int, int]]:
    """Parse '第 3-7 页', '第 4 页', 'P3-10', 'p. 5' ranges from TOC shapes (title excluded), in reading order."""
    title = slide.shapes.title
    shapes = sorted(
        (s for s in slide.shapes if s.has_text_frame and (title is None or s.shape_id != title.shape_id)),
        key=lambda s: (round(s.left.inches, 1), s.top.inches),
    )
    ranges: list[tuple[int, int]] = []
    for s in shapes:
        for m in PAGE_RANGE_RE.finditer(s.text_frame.text):
            a = m.group(1) or m.group(3)
            b = m.group(2) or m.group(4) or a
            ranges.append((int(a), int(b)))
    # Cards laid out left-to-right or top-to-bottom: sort by start page for validation.
    return sorted(ranges)


def _has_breadcrumb_shape(slide) -> bool:
    return any(BREADCRUMB_NAME_RE.match(s.name) for s in slide.shapes)


def _breadcrumb_texts(slide, sw: float) -> list[str]:
    texts = []
    for s in slide.shapes:
        if not s.has_text_frame:
            continue
        t = s.text_frame.text.strip()
        if not t:
            continue
        named = bool(BREADCRUMB_NAME_RE.match(s.name))
        geometric = s.top.inches <= 0.65 and (s.left.inches + s.width.inches) >= sw * 0.52 and len(t) <= 35
        if named or geometric:
            texts.append(t)
    return texts


def _has_top_right_breadcrumb(slide, sw: float) -> bool:
    return bool(_breadcrumb_texts(slide, sw))


def _is_section_layout(slide) -> bool:
    layout_name = (slide.slide_layout.name or "").lower()
    return "节标题" in layout_name or "section" in layout_name


def _is_chapter_divider(slide, idx: int, total: int) -> bool:
    if idx == 0 or idx == total - 1:
        return False
    # A body slide that carries a section breadcrumb (breadcrumb_* / chapter_tag) is never a divider.
    if _has_breadcrumb_shape(slide):
        return False
    if _is_section_layout(slide):
        return True
    names = [s.name for s in slide.shapes]
    if any(n.startswith("divider_") for n in names):
        return True
    if any(n.startswith(LEGACY_DIVIDER_NAMES) for n in names):
        return True  # legacy builder output before the divider_* rename
    title_text, _, _ = _slide_texts(slide)
    if CHAPTER_TITLE_RE.search(title_text) and len(slide.shapes) <= 16:
        return True
    return False


def _has_icon_line_text(slide) -> bool:
    has_icon_or_pic = any(
        s.shape_type == PICTURE or "icon" in s.name.lower() or "badge" in s.name.lower()
        for s in slide.shapes
    )
    has_sep_line = any(
        "line" in s.name.lower() or "sep" in s.name.lower()
        or (not s.has_text_frame and (s.width.inches <= 0.12 or s.height.inches <= 0.12) and max(s.width.inches, s.height.inches) >= 0.8)
        for s in slide.shapes
    )
    has_text = any(s.has_text_frame and len(s.text_frame.text.strip()) >= 2 for s in slide.shapes)
    return has_icon_or_pic and has_sep_line and has_text


def _divider_is_valid(slide) -> bool:
    """Template section layout (e.g. Section Header / 节标题) or the Icon + Separation Line + Text pattern."""
    return _is_section_layout(slide) or _has_icon_line_text(slide)


def _is_connector(shape) -> bool:
    return shape._element.tag.endswith("}cxnSp")


def _is_smartart(shape) -> bool:
    try:
        uri = shape._element.graphic.graphicData.get("uri", "")
    except AttributeError:
        return False
    return "diagram" in uri


def _iter_shapes(shapes):
    for s in shapes:
        if s.shape_type == 6:  # GROUP
            yield from _iter_shapes(s.shapes)
        else:
            yield s


def _visual_profile(slide, sw: float, sh: float) -> dict[str, Any]:
    """Classify the visual support of one slide.

    Containers (cards, header bars, takeaway bands), icons, glyphs, logos and badges never count.
    A slide is visual when it holds a native chart, table or SmartArt, a structured diagram
    (>= 3 named timeline/flow/node/... parts, or >= 2 real connectors), or content pictures.
    Pictures that are all small (max < 6% and sum < 8% of the slide) count, but are reported
    as thumbnail-light so the reviewer can judge whether the imagery carries the page.
    """
    slide_area = max(sw * sh, 1.0)
    chart = table = smartart = False
    diagram_parts = 0
    connectors = 0
    pics: list[float] = []
    for s in _iter_shapes(slide.shapes):
        if getattr(s, "has_chart", False):
            chart = True
        if getattr(s, "has_table", False):
            table = True
        if _is_smartart(s):
            smartart = True
        name = s.name or ""
        if s.shape_type == PICTURE:
            ratio = (s.width.inches * s.height.inches) / slide_area
            in_footer = s.top.inches >= sh - 0.7
            if DECOR_NAME_RE.search(name) or ratio < MIN_PICTURE_RATIO or in_footer:
                continue
            pics.append(ratio)
            continue
        if _is_connector(s):
            if not NON_DIAGRAM_LINE_RE.search(name):
                connectors += 1
            continue
        if DIAGRAM_NAME_RE.search(name) and not DECOR_NAME_RE.search(name):
            diagram_parts += 1
    max_pic = max(pics, default=0.0)
    sum_pic = sum(pics)
    hero = max_pic >= HERO_PICTURE_RATIO or sum_pic >= HERO_PICTURE_SUM
    light = bool(pics) and not hero
    structured = diagram_parts >= 3 or connectors >= 2
    kinds = [k for k, v in (("chart", chart), ("table", table), ("smartart", smartart),
                            ("picture", hero), ("diagram", structured), ("thumbnail", light)) if v]
    return {
        "visual": bool(kinds),
        "kinds": kinds,
        "light": light,
        "max_pic": round(max_pic, 3),
        "sum_pic": round(sum_pic, 3),
    }


def _has_substantive_visual(slide, sw: float, sh: float) -> tuple[bool, float]:
    """Backward-compatible wrapper: (has_visual, max_picture_area_ratio)."""
    prof = _visual_profile(slide, sw, sh)
    return prof["visual"], prof["max_pic"]


def _generated_pictures(slide):
    for s in _iter_shapes(slide.shapes):
        if s.shape_type != PICTURE:
            continue
        name = s.name or ""
        if DECOR_NAME_RE.search(name) or PHOTO_NAME_RE.search(name):
            continue
        if GENERATED_NAME_RE.search(name):
            yield s


def _picture_has_alpha(shape) -> bool | None:
    """True if the image has an alpha channel with transparent corners; None if it cannot be read."""
    try:
        import io
        from PIL import Image
        im = Image.open(io.BytesIO(shape.image.blob))
        im.load()
    except Exception:
        return None
    if im.mode == "P" and "transparency" in im.info:
        im = im.convert("RGBA")
    if im.mode not in ("RGBA", "LA"):
        return False
    alpha = im.getchannel("A")
    w, h = alpha.size
    corners = [alpha.getpixel((0, 0)), alpha.getpixel((w - 1, 0)), alpha.getpixel((0, h - 1)), alpha.getpixel((w - 1, h - 1))]
    return min(corners) < 32


def _add(expectations: list[dict[str, Any]], text: str, passed: bool, evidence: str) -> None:
    expectations.append({"text": text, "passed": bool(passed), "evidence": evidence})


def evaluate_pptx(pptx_path: Path, audience_role: str = "general") -> dict[str, Any]:
    prs = Presentation(str(pptx_path))
    slides = list(prs.slides)
    total = len(slides)
    sw = prs.slide_width.inches
    sh = prs.slide_height.inches
    expectations: list[dict[str, Any]] = []
    warnings: list[str] = []

    if total == 0:
        return {
            "expectations": [{"text": "Deck contains slides", "passed": False, "evidence": "0 slides"}],
            "warnings": [],
            "summary": {"passed": 0, "failed": 1, "total": 1, "pass_rate": 0.0},
        }

    # Special slides: TOC, trailing appendix, closing, chapter dividers, body.
    toc_indices = [i for i, s in enumerate(slides) if _is_toc_slide(s, i)]
    closing_idx = total - 1
    appendix_indices: list[int] = []
    while closing_idx > 1 and _is_appendix_slide(slides[closing_idx]):
        appendix_indices.append(closing_idx)
        closing_idx -= 1
    chapter_indices = [i for i, s in enumerate(slides) if i < closing_idx and _is_chapter_divider(s, i, total)]
    body_indices = [
        i for i in range(1, closing_idx)
        if i not in toc_indices and i not in chapter_indices
    ]

    # 1. TOC present (for decks >= 5 slides) and module count 2..5
    text_toc = "TOC/Agenda slide present within first 4 slides with <= 5 modules"
    if total >= 5:
        if not toc_indices:
            _add(expectations, text_toc, False, f"No TOC/Agenda slide detected in first 4 slides of {total}-slide deck")
        else:
            toc_idx = toc_indices[0]
            mod_cnt = _toc_module_count(slides[toc_idx])
            _add(expectations, text_toc, 2 <= mod_cnt <= 5, f"TOC at slide {toc_idx + 1} with detected module count={mod_cnt}")
    else:
        _add(expectations, text_toc, True, f"Deck has {total} slides (<5); TOC optional")

    # 2. TOC page ranges consistent with the real slide order
    text_rng = "TOC page ranges stay in bounds, ascend without overlap, start at dividers and cover every body slide"
    if toc_indices:
        ranges = _toc_page_ranges(slides[toc_indices[0]])
        if not ranges:
            _add(expectations, text_rng, True, "TOC declares no page ranges")
        else:
            problems = []
            for a, b in ranges:
                if a < 1 or b > total or a > b:
                    problems.append(f"range {a}-{b} out of bounds (deck has {total} slides)")
            for (a1, b1), (a2, b2) in zip(ranges, ranges[1:]):
                if a2 <= b1:
                    problems.append(f"ranges {a1}-{b1} and {a2}-{b2} overlap")
            starts = {a for a, _ in ranges}
            for ci in chapter_indices:
                if ci + 1 not in starts:
                    problems.append(f"divider slide {ci + 1} is not the start of a TOC range")
            first_start = ranges[0][0]
            for bi in body_indices:
                n = bi + 1
                if n >= first_start and not any(a <= n <= b for a, b in ranges):
                    problems.append(f"body slide {n} not covered by any TOC range")
            _add(expectations, text_rng, not problems,
                 f"ranges={ranges}; problems={problems[:6]}")
    else:
        _add(expectations, text_rng, True, "No TOC slide; page-range check not applicable")

    # 3. Top-right breadcrumbs on body slides
    text_bc = "Body slides carry top-right section breadcrumbs (>= 85% coverage)"
    bc_slides = [i for i in body_indices if _has_top_right_breadcrumb(slides[i], sw)]
    if body_indices:
        ratio = len(bc_slides) / len(body_indices)
        _add(expectations, text_bc, ratio >= 0.85,
             f"{len(bc_slides)}/{len(body_indices)} body slides ({ratio:.0%}) have top-right breadcrumbs")
    else:
        _add(expectations, text_bc, True, "No intermediate body slides")

    # 4. Long decks: breadcrumbs show chapter + sub-segment
    text_sub = "Long decks (> 20 slides): breadcrumbs show active chapter + sub-segment (e.g. '② 核心需求 ｜ 2.1 字段')"
    if total > 20 and bc_slides:
        sub_hits = [i + 1 for i in bc_slides if any(SUBSEGMENT_RE.search(t) for t in _breadcrumb_texts(slides[i], sw))]
        sub_ratio = len(sub_hits) / len(bc_slides)
        missing = [i + 1 for i in bc_slides if i + 1 not in sub_hits]
        _add(expectations, text_sub, sub_ratio >= 0.85,
             f"{len(sub_hits)}/{len(bc_slides)} breadcrumb slides ({sub_ratio:.0%}) show a sub-segment; missing={missing[:8]}")
    elif total > 20:
        _add(expectations, text_sub, False, f"Total={total} (>20) but no body slide carries a breadcrumb")
    else:
        _add(expectations, text_sub, True, f"Total={total} (<=20); sub-segment breadcrumbs not required")

    # 5. Dynamic chapter divider threshold (<=12 omit, >20 required with Icon+Line+Text)
    text_ch = "Dynamic chapter-divider threshold respected (<=12 omit; >20 Icon+Line+Text required)"
    valid_dividers = [i + 1 for i in chapter_indices if _divider_is_valid(slides[i])]
    if total <= 12:
        passed_ch = len(chapter_indices) == 0
        ev_ch = f"Total={total} (<=12): found {len(chapter_indices)} chapter divider(s) (expected 0)"
    elif total > 20:
        passed_ch = len(chapter_indices) >= 2 and len(valid_dividers) == len(chapter_indices)
        ev_ch = (f"Total={total} (>20): {len(chapter_indices)} chapter divider(s) at {[i + 1 for i in chapter_indices]}, "
                 f"{len(valid_dividers)} with section layout or Icon+Line+Text")
    else:
        passed_ch = (len(chapter_indices) == 0) or (len(valid_dividers) == len(chapter_indices))
        ev_ch = f"Total={total} (13..20 optional): {len(chapter_indices)} divider(s), {len(valid_dividers)} valid"
    _add(expectations, text_ch, passed_ch, ev_ch)

    # 6. Closing Thank You + Takeaway/Summary (not bare, not merged onto Next Steps); trailing appendix allowed
    last_title, last_texts, last_lines = _slide_texts(slides[closing_idx])
    last_joined = "\n".join(last_texts)
    has_thanks = bool(THANKS_RE.search(last_joined))
    has_takeaway = bool(TAKEAWAY_RE.search(last_joined)) or any("tk_" in s.name for s in slides[closing_idx].shapes)
    substantive_lines = [l for l in last_lines if not THANKS_RE.fullmatch(l) and len(l) >= 12]
    merged_next_step = bool(NEXT_STEP_TITLE_RE.search(last_title))
    passed_close = has_thanks and (has_takeaway or len(substantive_lines) >= 2) and not merged_next_step
    _add(expectations,
         "Dedicated closing slide carries Thank You + 2-3 Takeaways/Summary (not bare or merged onto Next Steps)",
         passed_close,
         f"Closing slide #{closing_idx + 1} (trailing appendix slides skipped: {sorted(i + 1 for i in appendix_indices)}): "
         f"has_thanks={has_thanks}, has_takeaway={has_takeaway}, substantive_lines={len(substantive_lines)}, "
         f"merged_next_step={merged_next_step}")

    # 7. Visual-first coverage across body slides
    text_vis = "Visual-first body coverage >= 60% (no default dry text-wall slides)"
    if body_indices:
        vis_pages, dry_pages, light_pages = [], [], []
        for i in body_indices:
            prof = _visual_profile(slides[i], sw, sh)
            if prof["visual"]:
                vis_pages.append(i + 1)
            else:
                dry_pages.append(i + 1)
            if prof["light"]:
                light_pages.append(f"{i + 1}(max {prof['max_pic']:.1%}, sum {prof['sum_pic']:.1%})")
        cov = len(vis_pages) / len(body_indices)
        _add(expectations, text_vis, cov >= VISUAL_COVERAGE_MIN,
             f"{len(vis_pages)}/{len(body_indices)} body slides ({cov:.0%}) have substantive visuals; "
             f"dry pages={dry_pages}; thumbnail-light pages={light_pages}")
        if light_pages:
            warnings.append(
                "Generated or evidence pictures are thumbnail-sized (max < 6% and sum < 8% of the slide) on "
                f"slides {light_pages}; check that the imagery carries the page, not just decorates it."
            )
    else:
        _add(expectations, text_vis, True, "No intermediate body slides")

    # 8. Advise-not-decide & zero process-leakage meta-language
    overreach_hits = []
    leak_hits = []
    for i, s in enumerate(slides, 1):
        _, texts, _ = _slide_texts(s)
        notes = _slide_notes(s)
        combined = "\n".join(texts + ([notes] if notes else []))
        m = OVERREACH_RE.search(combined)
        if m:
            overreach_hits.append(f"slide {i}: {m.group(0)}")
        m = PROCESS_LEAK_RE.search(combined) or SLIDE_ONLY_LEAK_RE.search("\n".join(texts))
        if m:
            leak_hits.append(f"slide {i}: {m.group(0)}")
    overreach_blocks = audience_role in ("advisor", "decision")
    if overreach_hits and not overreach_blocks:
        warnings.append(
            f"Overreach wording found under audience_role='{audience_role}': {overreach_hits}. "
            "Declare the audience role (advisor / decision) in the Outline and pass --audience-role; "
            "these hits fail the gate for advisor and decision audiences."
        )
    _add(expectations, "Stakeholder authority boundary (advise-not-decide) and process-trace cleanliness",
         (not overreach_hits or not overreach_blocks) and not leak_hits,
         f"audience_role={audience_role}; overreach_hits={overreach_hits}"
         f"{'' if overreach_blocks else ' (warning only)'}; process_leak_hits={leak_hits}")

    # 9. Anti-confusion list numbering near legal citations / years
    confusion_hits = []
    for i, s in enumerate(slides, 1):
        _, texts, lines = _slide_texts(s)
        joined = "\n".join(texts)
        if LEGAL_METRIC_RE.search(joined):
            bare = [l[:30] for l in lines if BARE_LIST_RE.match(l)]
            if bare:
                confusion_hits.append(f"slide {i}: {bare[:2]}")
    _add(expectations, "No bare Arabic list numerals colliding with legal citations/years (use circled numerals or badges)",
         not confusion_hits, f"bare_list_near_legal={confusion_hits}")

    # 10. Banned / non-standard wording
    banned_hits = []
    for i, s in enumerate(slides, 1):
        _, texts, _ = _slide_texts(s)
        combined = "\n".join(texts + [_slide_notes(s)])
        found = sorted(set(BANNED_WORDING_RE.findall(combined)))
        if found:
            banned_hits.append(f"slide {i}: {found}")
    _add(expectations, "No banned wording (竞对 -> 竞争对手/友商; 同一攻击 -> 同一场景) on slides or notes",
         not banned_hits, f"banned_wording_hits={banned_hits}")

    # 11-12. CJK line-break hygiene and language tags
    cjk_paras = cjk_good_paras = 0
    cjk_runs = cjk_lang_runs = 0
    for s in slides:
        for shp in _iter_shapes(s.shapes):
            if not shp.has_text_frame or not CJK_RE.search(shp.text_frame.text):
                continue
            for p in shp.text_frame.paragraphs:
                if not p.text.strip() or not CJK_RE.search(p.text):
                    continue
                cjk_paras += 1
                ppr = p._p.find(qn("a:pPr"))
                if ppr is not None and ppr.get("eaLnBrk") == "1" and ppr.get("hangingPunct") == "1":
                    cjk_good_paras += 1
                for r in p.runs:
                    if not CJK_RE.search(r.text):
                        continue
                    cjk_runs += 1
                    rpr = r._r.find(qn("a:rPr"))
                    if rpr is not None and rpr.get("lang") == "zh-CN":
                        cjk_lang_runs += 1
    text_lb = "CJK line-break attributes (eaLnBrk=1, hangingPunct=1) set on Chinese paragraphs"
    text_lang = "Chinese text runs carry lang=\"zh-CN\" so PowerPoint applies Chinese line-breaking"
    if cjk_paras:
        r1 = cjk_good_paras / cjk_paras
        _add(expectations, text_lb, r1 >= 0.90,
             f"{cjk_good_paras}/{cjk_paras} ({r1:.0%}) CJK paragraphs have eaLnBrk=1 & hangingPunct=1")
        r2 = cjk_lang_runs / cjk_runs if cjk_runs else 1.0
        _add(expectations, text_lang, r2 >= 0.90, f"{cjk_lang_runs}/{cjk_runs} ({r2:.0%}) CJK runs have lang=zh-CN")
    else:
        _add(expectations, text_lb, True, "Non-CJK deck (0 CJK paragraphs)")
        _add(expectations, text_lang, True, "Non-CJK deck (0 CJK runs)")

    # 13. Generated visuals are transparent cut-outs
    gen_total = 0
    opaque = []
    unreadable = []
    for i, s in enumerate(slides, 1):
        for pic in _generated_pictures(s):
            gen_total += 1
            ok = _picture_has_alpha(pic)
            if ok is None:
                unreadable.append(f"slide {i}: {pic.name}")
            elif not ok:
                opaque.append(f"slide {i}: {pic.name}")
    text_alpha = "Generated visuals are transparent cut-outs (alpha channel with transparent corners)"
    if gen_total:
        _add(expectations, text_alpha, not opaque,
             f"{gen_total - len(opaque) - len(unreadable)}/{gen_total} generated pictures transparent; "
             f"opaque={opaque[:8]}; unreadable={unreadable[:4]}")
    else:
        _add(expectations, text_alpha, True,
             "No pictures named as generated assets (luna/gen_/illus/asset/visual...); check not applicable")

    # 14. Speaker notes and source references
    missing_notes = []
    missing_sources = []
    for i, s in enumerate(slides, 1):
        notes = _slide_notes(s)
        if not notes:
            missing_notes.append(i)
        elif not SOURCE_RE.search(notes) and not re.search(r"\bS\d+\b", notes):
            missing_sources.append(i)
    _add(expectations, "Every slide carries speaker notes and source references",
         not missing_notes and not missing_sources,
         f"missing_notes={missing_notes}; missing_sources_in_notes={missing_sources}")

    assert len(expectations) == len(PPTX_CHECK_IDS), "deck checks and PPTX_CHECK_IDS out of sync"
    expectations = [{"id": cid, **e} for cid, e in zip(PPTX_CHECK_IDS, expectations)]
    passed_cnt = sum(1 for e in expectations if e["passed"])
    total_cnt = len(expectations)
    return {
        "target": str(pptx_path),
        "mode": "pptx",
        "audience_role": audience_role,
        "slide_count": total,
        "expectations": expectations,
        "warnings": warnings,
        "summary": {
            "passed": passed_cnt,
            "failed": total_cnt - passed_cnt,
            "total": total_cnt,
            "pass_rate": round(passed_cnt / total_cnt, 4),
        },
    }


def evaluate_outline(outline_path: Path, audience_role: str = "general") -> dict[str, Any]:
    text = outline_path.read_text(encoding="utf-8")
    expectations: list[dict[str, Any]] = []
    warnings: list[str] = []

    # 1. TOC modules <= 5
    has_toc = bool(re.search(r"(?:目录|Agenda|TOC|Contents)", text, re.IGNORECASE))
    toc_section = ""
    m_toc = re.search(r"(?:目录|Agenda|TOC|Contents).*?\n(.*?)(?:\n##\s|\Z)", text, re.DOTALL | re.IGNORECASE)
    if m_toc:
        toc_section = m_toc.group(1)
    toc_items = re.findall(r"^\s*(?:[-*]|\d+\.|[①②③④⑤⑥⑦])\s+\*\*.+", toc_section, re.MULTILINE)
    mod_count = len(toc_items) if toc_items else len(set(re.findall(r"[①②③④⑤⑥⑦]", toc_section)))
    passed_toc = has_toc and (mod_count == 0 or 2 <= mod_count <= 5)
    expectations.append({
        "text": "Outline plans a TOC/Agenda with <= 5 modules",
        "passed": passed_toc,
        "evidence": f"has_toc={has_toc}, detected_toc_modules={mod_count}",
    })

    # 2. Top-right breadcrumbs planned
    has_bc = bool(re.search(r"(?:右上角|角标|章节导航|breadcrumb|section\s+indicator)", text, re.IGNORECASE))
    expectations.append({
        "text": "Outline specifies top-right section breadcrumbs aligned with TOC",
        "passed": has_bc,
        "evidence": f"breadcrumb_mentioned={has_bc}",
    })

    # 3. Dynamic chapter divider rule awareness
    slide_nums = [int(n) for n in re.findall(r"(?:^|\n)#{2,4}\s*(?:Slide|P|第)\s*(\d{1,2})\b", text, re.IGNORECASE)]
    approx_pages = max(slide_nums) if slide_nums else 0
    m_total = re.search(r"(?:总页数|Total\s+slides?)[^\d]{0,12}(\d{1,2})", text, re.IGNORECASE)
    if m_total:
        approx_pages = max(approx_pages, int(m_total.group(1)))
    has_ch_div = bool(re.search(r"(?:章节页|章节过渡|section_divider|chapter\s+divider|Icon\s*\+\s*Separation\s*Line|图标\s*\+\s*分割线)", text, re.IGNORECASE))
    mentions_omit = bool(re.search(r"(?:不设章节页|省略章节页|无需章节页|omit\s+chapter)", text, re.IGNORECASE))
    if approx_pages > 20:
        ch_ok = has_ch_div
        ch_ev = f"approx_pages={approx_pages} (>20): chapter_divider_planned={has_ch_div}"
    elif 1 <= approx_pages <= 12:
        ch_ok = mentions_omit or not bool(re.search(r"pattern:\s*(?:section_divider|chapter)\b", text, re.IGNORECASE))
        ch_ev = f"approx_pages={approx_pages} (<=12): mentions_omit={mentions_omit}, explicit_chapter_pattern={not ch_ok}"
    else:
        ch_ok = True
        ch_ev = f"approx_pages={approx_pages} (mid/unspecified): chapter_divider_planned={has_ch_div}"
    expectations.append({
        "text": "Outline honors dynamic chapter-divider threshold (<=12 omit; >20 Icon+Line+Text required)",
        "passed": ch_ok,
        "evidence": ch_ev,
    })

    # 4. Closing Thank You + Takeaway
    has_close = bool(re.search(r"(?:Thank\s*You|致谢|封底)", text, re.IGNORECASE)) and bool(
        re.search(r"(?:Takeaway|Summary|核心结论|总结)", text, re.IGNORECASE)
    )
    expectations.append({
        "text": "Outline includes dedicated Thank You + Takeaway/Summary closing slide",
        "passed": has_close,
        "evidence": f"closing_thank_you_and_takeaway={has_close}",
    })

    # 5. Visual-first + Codex / Anti-Gravity ImageGen plan
    has_vis_plan = bool(re.search(r"(?:Codex|gpt-6-luna|Luna|Anti-Gravity|image-generator|Nano\s*Banana)", text, re.IGNORECASE)) and bool(
        re.search(r"(?:infographic|diagram|illustration|architecture|chart|信息图|架构图|示意图|透明抠底|transparent)", text, re.IGNORECASE)
    )
    expectations.append({
        "text": "Outline declares visual-first forms and Codex/Anti-Gravity ImageGen routing",
        "passed": has_vis_plan,
        "evidence": f"visual_first_and_imagegen_planned={has_vis_plan}",
    })

    # 6. Advise-not-decide & zero process leakage
    overreach = OVERREACH_RE.findall(text)
    overreach_blocks = audience_role in ("advisor", "decision")
    leaks = PROCESS_LEAK_RE.findall(text)
    if overreach and not overreach_blocks:
        warnings.append(
            f"Overreach wording found under audience_role='{audience_role}': {overreach}. "
            "Declare the audience role in the Outline and pass --audience-role advisor/decision."
        )
    expectations.append({
        "text": "Outline keeps stakeholder authority boundary (advise-not-decide) and zero process leakage",
        "passed": (not overreach or not overreach_blocks) and len(leaks) == 0,
        "evidence": f"audience_role={audience_role}; overreach={overreach}"
                    f"{'' if overreach_blocks else ' (warning only)'}; process_leaks={leaks}",
    })

    # 7. Fact & Boundary / Lexicon / Anti-confusion numbering
    has_fact_table = bool(re.search(r"(?:口径|Fact\s*(?:&|and)\s*Boundary|权威来源|conflict|冲突)", text, re.IGNORECASE))
    uses_circled = bool(CIRCLED_OR_BADGE_RE.search(text))
    expectations.append({
        "text": "Outline checks fact authority/conflicts and uses circled numerals or badges",
        "passed": has_fact_table and uses_circled,
        "evidence": f"has_fact_table={has_fact_table}; uses_circled_numerals={uses_circled}",
    })

    passed_cnt = sum(1 for e in expectations if e["passed"])
    total_cnt = len(expectations)
    return {
        "target": str(outline_path),
        "mode": "outline",
        "audience_role": audience_role,
        "approx_pages": approx_pages,
        "expectations": expectations,
        "warnings": warnings,
        "summary": {
            "passed": passed_cnt,
            "failed": total_cnt - passed_cnt,
            "total": total_cnt,
            "pass_rate": round(passed_cnt / total_cnt, 4),
        },
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Deterministic evaluator for Martin PPTX decks and Outlines.")
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--pptx", type=Path, help="Path to built .pptx deck")
    group.add_argument("--outline", type=Path, help="Path to Deck Outline .md")
    ap.add_argument("--audience-role", choices=["general", "advisor", "decision"], default="general",
                    help="Audience role from the Outline's Audience & Authority Profile. Overreach wording "
                         "(请…判断/拍板/决定/把关, 请示) fails for 'advisor' and 'decision' and is a warning for 'general'")
    ap.add_argument("--out", type=Path, help="Write grading JSON to this path")
    args = ap.parse_args()

    if args.pptx:
        if not args.pptx.is_file():
            print(f"missing pptx: {args.pptx}", file=sys.stderr)
            return 2
        res = evaluate_pptx(args.pptx, audience_role=args.audience_role)
    else:
        if not args.outline.is_file():
            print(f"missing outline: {args.outline}", file=sys.stderr)
            return 2
        res = evaluate_outline(args.outline, audience_role=args.audience_role)

    payload = json.dumps(res, ensure_ascii=False, indent=2)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(payload + "\n", encoding="utf-8")
    print(payload)
    return 0 if res["summary"]["failed"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
