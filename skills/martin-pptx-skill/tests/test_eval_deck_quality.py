"""Unit tests for eval_deck_quality.py and optional organization template navigation patterns.

Synthetic decks cover every rule; the optional regression matrix (evals/regression-matrix.json) runs
when present with its binary fixtures and is skipped cleanly otherwise.
"""
import importlib
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.util import Inches

SKILL_ROOT = Path(__file__).resolve().parents[1]
VAULT_ROOT = Path(__file__).resolve().parents[4]
TEMPLATE_SCRIPTS = Path(__file__).resolve().parents[2] / "artifact-template-org-default-deck/scripts"
EVAL_PATH = SKILL_ROOT / "scripts/eval_deck_quality.py"
SCAN_PATH = SKILL_ROOT / "scripts/scan_external_traces.py"
MATRIX_PATH = SKILL_ROOT / "evals/regression-matrix.json"
EVALS_PATH = SKILL_ROOT / "evals/evals.json"

spec = importlib.util.spec_from_file_location("eval_deck_quality", EVAL_PATH)
eval_mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(eval_mod)


def _by_id(res):
    return {e["id"]: e for e in res["expectations"]}


def _blank_deck():
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    return prs


def _textbox(slide, text, x=0.8, y=1.5, w=10.0, h=1.0, name=None):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tb.text_frame.text = text
    if name:
        tb.name = name
    return tb


def _png(mode="RGBA", size=(64, 48)):
    if mode == "RGBA":
        im = Image.new("RGBA", size, (0, 0, 0, 0))
        for x in range(16, 48):
            for y in range(12, 36):
                im.putpixel((x, y), (165, 12, 11, 255))
    else:
        im = Image.new("RGB", size, (255, 255, 255))
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    buf.seek(0)
    return buf


class TemplateDeckMixin:
    def _build_template_deck(self, slides_spec, out_name="deck.pptx"):
        if not TEMPLATE_SCRIPTS.is_dir():
            self.skipTest("optional organization template builder not present")
        sys.path.insert(0, str(TEMPLATE_SCRIPTS))
        import build_reference_deck as B
        import style_c2

        importlib.reload(B)
        importlib.reload(style_c2)
        style_c2.install(B)

        spec_path = self.root / f"{out_name}.json"
        spec_path.write_text(json.dumps({
            "footer": "Org & Team ｜ 回归测试",
            "confidentiality": "Internal",
            "language": "zh",
            "slides": slides_spec,
        }, ensure_ascii=False), encoding="utf-8")
        out_path = self.root / out_name
        B.build(spec_path, out_path)
        prs = Presentation(str(out_path))
        B.apply_zh_linebreak(prs)
        prs.save(str(out_path))
        return out_path

    @staticmethod
    def _cover():
        return {"pattern": "cover", "title": "双法规协同需求测试稿", "subtitle": "结构导航与中文排版闭环测试",
                "org": "Org & Team", "date": "2026-12-20", "notes": "封面背景介绍。\nSources: S1", "sources": ["S1"]}

    @staticmethod
    def _thanks(n=3):
        items = [
            {"head": "明确适用时点", "body": "对齐 2027-12-11 全面适用边界。"},
            {"head": "一号前提高亮", "body": "待法务出具纯二维码载体书面定论。", "alert": True},
            {"head": "专家审视协同", "body": "请包装合规专家审视适配路径并提供建议。"},
        ][:n]
        return {"pattern": "thanks", "title": "总结与致谢", "takeaways": items,
                "thanks_line": "感谢审阅，期待您的专业建议。", "notes": "封底收口。\nSources: S1", "sources": ["S1"]}

    @staticmethod
    def _chart(section, title, sub=None):
        sp = {"pattern": "chart", "section": section, "title": title,
              "facts": [{"icon": "globe", "head": "① 法规节点", "body": "2027-12-11 全面适用。"},
                        {"icon": "file", "head": "② 标识载体", "body": "产品、包装或随附文件三选一。"}],
              "chart": {"categories": ["2025", "2026", "2027"], "series": [["产品线（条）", [4, 9, 15]]],
                        "number_format": "0"},
              "notes": "图表页。\nSources: S2", "sources": ["S2"]}
        if sub:
            sp["sub_section"] = sub
        return sp

    @staticmethod
    def _table(section, title, sub=None):
        sp = {"pattern": "table", "section": section, "title": title,
              "rows": [["维度", "现状", "增量"], ["载体", "扫码页", "补齐字段"], ["留存", "按包装执行", "十年取长"]],
              "widths": [3.0, 4.4, 4.48], "highlight_col": 2, "notes": "表格页。\nSources: S3", "sources": ["S3"]}
        if sub:
            sp["sub_section"] = sub
        return sp

    @staticmethod
    def _timeline(section, title, sub=None):
        sp = {"pattern": "timeline", "section": section, "title": title,
              "items": [{"date": "第 1 周", "head": "① 审视", "body": "请专家提出适配建议。", "owner": "本组", "highlight": True},
                        {"date": "第 2 周", "head": "② 定论", "body": "推动法务书面确认。", "owner": "本组"},
                        {"date": "第 3 周", "head": "③ 立项", "body": "形成需求基线。", "owner": "本组"}],
              "notes": "时间轴页。\nSources: S4", "sources": ["S4"]}
        if sub:
            sp["sub_section"] = sub
        return sp

    @staticmethod
    def _summary(section, title, sub=None):
        sp = {"pattern": "summary", "section": section, "title": title,
              "columns": [{"icon": "target", "head": "① 关键进展", "body": "已完成重点项目基线核查。"},
                          {"icon": "check", "head": "② 下步动作", "body": "按月度节奏推进验证闭环。"}],
              "takeaway": "总结：保持节奏稳步推进。", "notes": "正文页。\nSources: S2", "sources": ["S2"]}
        if sub:
            sp["sub_section"] = sub
        return sp

    def _long_slides(self, toc_last="第 18-22 页", with_sub=True):
        sections = ["① 背景", "② 洞察", "③ 规划", "④ 保障"]
        slides = [self._cover(), {
            "pattern": "toc", "title": "汇报目录：四大战略篇章", "breadcrumb_labels": sections,
            "sections": [
                {"icon": "globe", "head": "宏观背景", "pages": "第 3-7 页", "items": ["欧洲监管趋势"]},
                {"icon": "bulb", "head": "关键洞察", "pages": "第 8-12 页", "items": ["客户诉求模型"]},
                {"icon": "target", "head": "年度规划", "pages": "第 13-17 页", "items": ["核心战役设计"]},
                {"icon": "shield", "head": "组织保障", "pages": toc_last, "items": ["资源与交付护航"]},
            ],
            "notes": "目录。\nSources: S1", "sources": ["S1"]}]
        makers = [self._timeline, self._chart, self._table, self._summary]
        for ch in range(4):
            slides.append({"pattern": "section_divider", "num": str(ch + 1), "icon": "layers",
                           "title": f"第 {ch + 1} 篇：聚焦核心业务目标", "subtitle": "本章节系统阐述关键结论与落地动作。",
                           "scope": ["核心目标", "落地抓手"], "notes": f"章节页 {ch + 1}。\nSources: S1", "sources": ["S1"]})
            for p_i, make in enumerate(makers):
                sub = f"{ch + 1}.{p_i + 1}" if with_sub else None
                slides.append(make(ch, f"篇章 {ch + 1} 第 {p_i + 1} 项结论已对齐", sub))
        slides.append(self._thanks(2))
        return slides


class EvalDeckQualityTests(TemplateDeckMixin, unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    # ---- full template decks ---------------------------------------------------------------------

    def test_short_template_deck_passes_all_checks(self):
        sections = ["① 法规范围", "② 核心需求", "③ 适配建议"]
        slides = [self._cover(), {
            "pattern": "toc", "title": "本次汇报目录：三大核心模块", "breadcrumb_labels": sections,
            "sections": [
                {"icon": "globe", "head": "法规范围", "pages": "第 3 页", "items": ["明确法规适用时点"]},
                {"icon": "shield", "head": "核心需求", "pages": "第 4 页", "items": ["界定进口商核心义务"]},
                {"icon": "target", "head": "适配建议", "pages": "第 5 页", "items": ["请专家审视并建议"]},
            ],
            "takeaway": "总结：全篇围绕法规范围、核心需求与适配建议闭环展开。",
            "notes": "目录总览。\nSources: S1", "sources": ["S1"]},
            self._chart(0, "EU 2024/01 Art. 12(4) 要求产品或包装载明进口商信息"),
            self._table(1, "两项能力可复用底座，法规增量需逐项补齐"),
            self._timeline(2, "本组按三步节奏推进审视与路径对齐"),
            self._thanks()]
        pptx = self._build_template_deck(slides, "good_short.pptx")
        res = eval_mod.evaluate_pptx(pptx, audience_role="advisor")
        self.assertEqual(res["summary"]["failed"], 0, res)
        self.assertEqual(len(res["expectations"]), len(eval_mod.PPTX_CHECK_IDS))

    def test_long_deck_with_dividers_and_subsegments_passes(self):
        slides = self._long_slides()
        self.assertGreater(len(slides), 20)
        pptx = self._build_template_deck(slides, "good_long.pptx")
        res = eval_mod.evaluate_pptx(pptx)
        self.assertEqual(res["summary"]["failed"], 0, res)

    def test_long_deck_without_subsegments_fails(self):
        pptx = self._build_template_deck(self._long_slides(with_sub=False), "nosub_long.pptx")
        checks = _by_id(eval_mod.evaluate_pptx(pptx))
        self.assertFalse(checks["breadcrumb_subsegment"]["passed"], checks["breadcrumb_subsegment"])

    def test_toc_page_range_typo_is_caught(self):
        pptx = self._build_template_deck(self._long_slides(toc_last="第 18-21 页"), "typo_long.pptx")
        checks = _by_id(eval_mod.evaluate_pptx(pptx))
        self.assertFalse(checks["toc_page_ranges"]["passed"])
        self.assertIn("body slide 22 not covered", checks["toc_page_ranges"]["evidence"])

    def test_text_only_body_slides_fail_visual_first(self):
        sections = ["① 范围", "② 需求", "③ 建议"]
        slides = [self._cover(), {
            "pattern": "toc", "title": "目录", "breadcrumb_labels": sections,
            "sections": [{"icon": "globe", "head": h, "items": ["要点"]} for h in ("范围", "需求", "建议")],
            "notes": "目录。\nSources: S1", "sources": ["S1"]}]
        slides += [self._summary(i, f"第 {i + 1} 部分结论已对齐") for i in range(3)]
        slides.append(self._thanks())
        pptx = self._build_template_deck(slides, "dry.pptx")
        checks = _by_id(eval_mod.evaluate_pptx(pptx))
        self.assertFalse(checks["visual_first"]["passed"], checks["visual_first"])

    # ---- optional template navigation patterns ---------------------------------------------------

    def test_divider_has_no_meta_label_and_divider_names(self):
        pptx = self._build_template_deck(self._long_slides(), "divider_long.pptx")
        prs = Presentation(str(pptx))
        divider = prs.slides[2]
        names = [s.name for s in divider.shapes]
        self.assertTrue(any(n.startswith("divider_") for n in names), names)
        self.assertFalse(any(n.startswith("chapter_") for n in names), names)
        texts = " ".join(s.text_frame.text for s in divider.shapes if s.has_text_frame)
        self.assertNotIn("章节过渡", texts)
        self.assertEqual(divider.shapes.title.text_frame.text, "第 1 篇：聚焦核心业务目标")
        # The title placeholder sits above the panel in z-order so the panel does not hide it.
        order = [s.shape_id for s in divider.shapes]
        panel_id = next(s.shape_id for s in divider.shapes if s.name == "divider_panel")
        self.assertGreater(order.index(divider.shapes.title.shape_id), order.index(panel_id))

    def test_breadcrumb_subsegment_and_length_guard(self):
        if not TEMPLATE_SCRIPTS.is_dir():
            self.skipTest("optional organization template builder not present")
        sys.path.insert(0, str(TEMPLATE_SCRIPTS))
        import build_reference_deck as B
        import style_c2

        importlib.reload(B)
        importlib.reload(style_c2)
        style_c2.install(B)
        prs = Presentation(str(B.TEMPLATE)) if hasattr(B, "TEMPLATE") else _blank_deck()
        slide = prs.slides.add_slide(prs.slide_layouts[6 if len(prs.slide_layouts) > 6 else 0])
        B.breadcrumb(slide, ["① 背景", "② 需求", "③ 建议"], 1, sub="2.1 字段")
        crumbs = {s.name: s for s in slide.shapes if s.name.startswith("breadcrumb_")}
        self.assertEqual(crumbs["breadcrumb_1"].text_frame.text, "② 需求 ｜ 2.1 字段")
        self.assertLessEqual(crumbs["breadcrumb_1"].height.inches, 0.38)
        with self.assertRaises(B.SpecError):
            B.breadcrumb(slide, ["① 背景", "② 需求"], 0, sub="这是一个刻意写得非常非常长以至于超过三十五个字符上限的子分段标签")

    def test_toc_hard_cap_is_enforced(self):
        if not TEMPLATE_SCRIPTS.is_dir():
            self.skipTest("optional organization template builder not present")
        sections = [f"{c} 模块" for c in "①②③④⑤⑥"]
        slides = [self._cover(), {
            "pattern": "toc", "title": "目录", "breadcrumb_labels": sections,
            "sections": [{"icon": "globe", "head": f"模块 {i}", "items": ["要点"]} for i in range(6)],
            "notes": "目录。\nSources: S1", "sources": ["S1"]}, self._thanks()]
        sys.path.insert(0, str(TEMPLATE_SCRIPTS))
        with self.assertRaises(Exception):
            self._build_template_deck(slides, "toc6.pptx")

    # ---- synthetic decks for individual rules ----------------------------------------------------

    def test_defect_pptx_caught_by_evaluator(self):
        prs = _blank_deck()
        blank = prs.slide_layouts[5]
        for i in range(6):
            s = prs.slides.add_slide(blank)
            if i == 5:
                _textbox(s, "谢谢")
            else:
                _textbox(s, "请合规专家判断 EU 2024/01 Art. 12(4) 能否承载\n1、第一项条款\n2 第二项条款\n竞对与同一攻击场景")
        bad = self.root / "bad.pptx"
        prs.save(str(bad))
        checks = _by_id(eval_mod.evaluate_pptx(bad, audience_role="advisor"))
        for cid in ("toc", "closing", "authority_and_leak", "numbering", "banned_wording", "notes_sources"):
            self.assertFalse(checks[cid]["passed"], cid)
        self.assertIn("1、第一项条款", checks["numbering"]["evidence"])
        self.assertIn("2 第二项条款", checks["numbering"]["evidence"])

    def test_bare_numeral_regex(self):
        hits = ["1、留存 10 年", "1 法规 Art. 12(4)", "1. 条款", "1．条款", "2) 字段", "1 适配性"]
        misses = ["2027-12-11 生效", "8 个代表处", "6 月旗舰会", "3 方", "7 + 10", "6 张 Substantial",
                  "10 年留存", "12 月", "6 支导入视频", "① 法规"]
        for t in hits:
            self.assertTrue(eval_mod.BARE_LIST_RE.match(t), t)
        for t in misses:
            self.assertFalse(eval_mod.BARE_LIST_RE.match(t), t)

    def test_overreach_role_handling(self):
        prs = _blank_deck()
        for i in range(3):
            s = prs.slides.add_slide(prs.slide_layouts[5])
            _textbox(s, "请专家判断能否承载" if i == 1 else "说明")
        p = self.root / "over.pptx"
        prs.save(str(p))
        gen = eval_mod.evaluate_pptx(p, audience_role="general")
        self.assertTrue(_by_id(gen)["authority_and_leak"]["passed"])
        self.assertTrue(any("Overreach" in w for w in gen["warnings"]), gen["warnings"])
        for role in ("advisor", "decision"):
            self.assertFalse(_by_id(eval_mod.evaluate_pptx(p, audience_role=role))["authority_and_leak"]["passed"], role)

    def test_divider_detection_vs_chapter_tag(self):
        prs = _blank_deck()
        lay = prs.slide_layouts[5]
        cover = prs.slides.add_slide(lay)
        body = prs.slides.add_slide(lay)
        _textbox(body, "Ch1 · Executive Summary", x=10.0, y=0.2, w=2.5, h=0.3, name="chapter_tag")
        new_div = prs.slides.add_slide(lay)
        _textbox(new_div, "第一篇", name="divider_title")
        legacy = prs.slides.add_slide(lay)
        _textbox(legacy, "第二篇", name="chapter_panel")
        last = prs.slides.add_slide(lay)
        slides = list(prs.slides)
        total = len(slides)
        self.assertFalse(eval_mod._is_chapter_divider(slides[1], 1, total))
        self.assertTrue(eval_mod._has_top_right_breadcrumb(slides[1], 13.333))
        self.assertTrue(eval_mod._is_chapter_divider(slides[2], 2, total))
        self.assertTrue(eval_mod._is_chapter_divider(slides[3], 3, total))
        del cover, last

    def test_toc_module_count_from_number_badges(self):
        prs = _blank_deck()
        s = prs.slides.add_slide(prs.slide_layouts[5])
        s.shapes.title.text = "目录 / Contents"
        for i in range(4):
            b = s.shapes.add_shape(MSO_SHAPE.OVAL, Inches(4.3), Inches(1.3 + i * 1.3), Inches(0.6), Inches(0.6))
            b.name = f"ct_num{i}"
            b.text_frame.text = str(i + 1)
            _textbox(s, f"模块 {i + 1}", x=5.3, y=1.2 + i * 1.3, w=5.9, h=0.46, name=f"ct_name{i}")
            _textbox(s, f"P{3 + i * 3}-{5 + i * 3}", x=11.3, y=1.14 + i * 1.3, w=1.2, h=0.9, name=f"ct_page{i}")
        self.assertEqual(eval_mod._toc_module_count(s), 4)
        self.assertEqual(eval_mod._toc_page_ranges(s), [(3, 5), (6, 8), (9, 11), (12, 14)])

    def test_appendix_after_closing_is_tolerated(self):
        prs = _blank_deck()
        lay = prs.slide_layouts[5]
        for title in ("封面", "正文"):
            prs.slides.add_slide(lay).shapes.title.text = title
        closing = prs.slides.add_slide(lay)
        closing.shapes.title.text = "致谢"
        _textbox(closing, "总结：三方在同一场景下跑通双轨上报。\n总结：借势取果，持续复制推广。")
        prs.slides.add_slide(lay).shapes.title.text = "附录 · 全套原始材料目录"
        p = self.root / "appendix.pptx"
        prs.save(str(p))
        closing_check = _by_id(eval_mod.evaluate_pptx(p))["closing"]
        self.assertTrue(closing_check["passed"], closing_check)
        self.assertIn("#3", closing_check["evidence"])

    def test_visual_profile_rules(self):
        prs = _blank_deck()
        lay = prs.slide_layouts[6]
        cards = prs.slides.add_slide(lay)
        for i in range(4):
            c = cards.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.8 + i * 3), Inches(2), Inches(2.8), Inches(3))
            c.name = f"card_{i}"
        h = cards.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.8), Inches(1.4), Inches(11), Inches(0.4))
        h.name = "hbar"
        self.assertFalse(eval_mod._visual_profile(cards, 13.333, 7.5)["visual"])

        diagram = prs.slides.add_slide(lay)
        for i in range(3):
            st = diagram.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.8 + i * 4), Inches(3), Inches(3), Inches(2))
            st.name = f"step_{i}"
        self.assertIn("diagram", eval_mod._visual_profile(diagram, 13.333, 7.5)["kinds"])

        connected = prs.slides.add_slide(lay)
        for i in range(2):
            ln = connected.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(2 + i * 4), Inches(3), Inches(5 + i * 4), Inches(3))
            ln.name = f"Connector {i}"
        rule = connected.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(0.8), Inches(1.3), Inches(12), Inches(1.3))
        rule.name = "rule-top"
        self.assertIn("diagram", eval_mod._visual_profile(connected, 13.333, 7.5)["kinds"])

        thumbs = prs.slides.add_slide(lay)
        for i in range(3):
            thumbs.shapes.add_picture(_png(), Inches(1 + i * 2), Inches(3), Inches(1.0), Inches(0.75)).name = f"luna_a{i}"
        prof = eval_mod._visual_profile(thumbs, 13.333, 7.5)
        self.assertTrue(prof["visual"] and prof["light"], prof)

        hero = prs.slides.add_slide(lay)
        hero.shapes.add_picture(_png(), Inches(1), Inches(1.5), Inches(6.0), Inches(4.5)).name = "luna_hero"
        prof = eval_mod._visual_profile(hero, 13.333, 7.5)
        self.assertIn("picture", prof["kinds"])
        self.assertFalse(prof["light"])

        icons = prs.slides.add_slide(lay)
        for i in range(5):
            icons.shapes.add_picture(_png(), Inches(1 + i), Inches(3), Inches(0.3), Inches(0.3)).name = f"cicon_{i}_glyph"
        self.assertFalse(eval_mod._visual_profile(icons, 13.333, 7.5)["visual"])

    def test_generated_alpha_and_cjk_lang(self):
        prs = _blank_deck()
        lay = prs.slide_layouts[6]
        ok = prs.slides.add_slide(lay)
        ok.shapes.add_picture(_png("RGBA"), Inches(1), Inches(2), Inches(5), Inches(3.75)).name = "luna_ok"
        _textbox(ok, "中文正文段落")
        p_ok = self.root / "alpha_ok.pptx"
        prs.save(str(p_ok))
        checks = _by_id(eval_mod.evaluate_pptx(p_ok))
        self.assertTrue(checks["generated_alpha"]["passed"], checks["generated_alpha"])
        self.assertFalse(checks["cjk_lang"]["passed"], checks["cjk_lang"])

        bad = prs.slides.add_slide(lay)
        bad.shapes.add_picture(_png("RGB"), Inches(1), Inches(2), Inches(5), Inches(3.75)).name = "visual_L03_journey"
        evid = prs.slides.add_slide(lay)
        evid.shapes.add_picture(_png("RGB"), Inches(1), Inches(2), Inches(5), Inches(3.75)).name = "visual"
        p_bad = self.root / "alpha_bad.pptx"
        prs.save(str(p_bad))
        alpha = _by_id(eval_mod.evaluate_pptx(p_bad))["generated_alpha"]
        self.assertFalse(alpha["passed"])
        self.assertIn("visual_L03_journey", alpha["evidence"])
        self.assertNotIn("'slide 3: visual'", alpha["evidence"])

    def _meta_label_decks(self):
        """Two 3-slide decks: '章节过渡' only in speaker notes, and '章节过渡' printed on the slide."""
        paths = {}
        for kind in ("notes", "slide"):
            prs = _blank_deck()
            for i in range(3):
                s = prs.slides.add_slide(prs.slide_layouts[5])
                _textbox(s, "章节过渡" if (kind == "slide" and i == 1) else "正文说明")
                s.notes_slide.notes_text_frame.text = "章节过渡页：第 1 部分。\nSources: S1" if i == 1 else "Sources: S1"
            p = self.root / f"meta_{kind}.pptx"
            prs.save(str(p))
            paths[kind] = p
        return paths

    def test_meta_label_allowed_in_notes_flagged_on_slide(self):
        paths = self._meta_label_decks()
        notes_only = _by_id(eval_mod.evaluate_pptx(paths["notes"]))["authority_and_leak"]
        self.assertTrue(notes_only["passed"], notes_only)
        on_slide = _by_id(eval_mod.evaluate_pptx(paths["slide"]))["authority_and_leak"]
        self.assertFalse(on_slide["passed"], on_slide)
        self.assertIn("章节过渡", on_slide["evidence"])

    def test_scan_external_traces_meta_label_slide_only(self):
        import subprocess
        spec_s = importlib.util.spec_from_file_location("scan_external_traces", SCAN_PATH)
        scan = importlib.util.module_from_spec(spec_s)
        spec_s.loader.exec_module(scan)
        self.assertIn(r"章节过渡", scan.SLIDE_ONLY_DENY)
        self.assertNotIn(r"章节过渡", scan.DEFAULT_DENY)
        paths = self._meta_label_decks()
        notes_run = subprocess.run([sys.executable, "-B", str(SCAN_PATH), str(paths["notes"])],
                                   capture_output=True, text=True)
        self.assertEqual(notes_run.returncode, 0, notes_run.stdout)
        slide_run = subprocess.run([sys.executable, "-B", str(SCAN_PATH), str(paths["slide"])],
                                   capture_output=True, text=True)
        self.assertEqual(slide_run.returncode, 1, slide_run.stdout)
        self.assertIn("ppt/slides/slide2.xml", slide_run.stdout)

    def test_outline_may_plan_section_transitions(self):
        md = self.root / "long_outline.md"
        md.write_text("# Outline\n总页数：23 页\n## 目录\n- ① **背景**\n- ② **规划**\n"
                      "### Slide 3 章节过渡页（Icon + Separation Line + Text）\n", encoding="utf-8")
        leak = [e for e in eval_mod.evaluate_outline(md)["expectations"] if "advise-not-decide" in e["text"]][0]
        self.assertTrue(leak["passed"], leak)

    # ---- outline evaluator ------------------------------------------------------------------------

    def test_outline_evaluator(self):
        good_md = self.root / "good_outline.md"
        good_md.write_text("""# Deck Outline
总页数：11 页（≤ 12 页，省略章节页，仅保留目录与正文右上角角标）
受众角色：advisor（合规专家）
## 口径与边界表
| 维度 | 口径 | 权威来源 |
|---|---|---|
| 生效日 | 2027-12-11 | EU 2024/01 |

## 目录 (TOC)
- ① **背景与法规范围**
- ② **核心需求与载体前提**
- ③ **适配分析与专家审视议题**

## 逐页设计
### Slide 1 封面
### Slide 2 目录
### Slide 3 正文
- 视觉：调用 Codex gpt-6-luna 生成透明抠底示意图 (illustration, integrated_native)
- 请合规专家审视与建议
### Slide 11 Thank You & Takeaway Summary
- 总结核心结论与一号前提。
""", encoding="utf-8")
        res = eval_mod.evaluate_outline(good_md, audience_role="advisor")
        self.assertEqual(res["summary"]["failed"], 0, res)

        bad_md = self.root / "spec_overreach.md"
        bad_md.write_text("# spec\n## 目录\n- ① **范围**\n请合规专家判断 7 个问题。\n", encoding="utf-8")
        gen = eval_mod.evaluate_outline(bad_md, audience_role="general")
        self.assertTrue(any("Overreach" in w for w in gen["warnings"]))
        adv = eval_mod.evaluate_outline(bad_md, audience_role="advisor")
        self.assertTrue(any(not e["passed"] and "advise-not-decide" in e["text"] for e in adv["expectations"]))

    # ---- eval suite files -------------------------------------------------------------------------

    def test_evals_json_has_expectations(self):
        data = json.loads(EVALS_PATH.read_text(encoding="utf-8"))
        self.assertTrue(data["evals"])
        for case in data["evals"]:
            self.assertIsInstance(case.get("expectations"), list, case["id"])
            self.assertGreaterEqual(len(case["expectations"]), 3, case["id"])

    def test_regression_matrix(self):
        if not MATRIX_PATH.is_file():
            self.skipTest("optional regression matrix is not present in this repo")
        matrix = json.loads(MATRIX_PATH.read_text(encoding="utf-8"))
        ids = set(eval_mod.PPTX_CHECK_IDS)
        ran = 0
        for case in matrix["cases"]:
            for cid in case.get("expect", {}):
                self.assertIn(cid, ids, f"{case['id']}: unknown check id {cid}")
            fixture = VAULT_ROOT / case["fixture"]
            if not fixture.is_file():
                continue
            ran += 1
            res = eval_mod.evaluate_pptx(fixture, audience_role=case.get("audience_role", "general"))
            checks = _by_id(res)
            with self.subTest(case=case["id"]):
                if case.get("expect_all_pass"):
                    failed = [c for c, e in checks.items() if not e["passed"]]
                    self.assertEqual(failed, [], {c: checks[c]["evidence"] for c in failed})
                for cid, want in case.get("expect", {}).items():
                    self.assertEqual(checks[cid]["passed"], want, f"{cid}: {checks[cid]['evidence']}")
                for needle in case.get("expect_warning_contains", []):
                    self.assertTrue(any(needle in w for w in res["warnings"]), res["warnings"])
        if ran == 0:
            self.skipTest("regression fixtures are not present on this host")


if __name__ == "__main__":
    unittest.main()
