"""A4 manuscript reports adapted from the original embedded-font layout."""
from html import escape
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
import os

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    HRFlowable, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)

from findings import CATEGORIES, LEVELS, expression_label
from peer_review import DIMENSIONS, SEVERITY_LABELS
from project import RESOURCE
from redline import DELETE_BG, DELETE_FG, EVIDENCE_BG, HIGHLIGHT_BG, HIGHLIGHT_FG, finding_lines


def fonts():
    cn, en, bold, cnb = "AGChinese", "AGEnglish", "AGBold", "AGChineseBold"
    if cn not in pdfmetrics.getRegisteredFontNames():
        windows = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
        assets = RESOURCE / "assets" / "fonts"
        choices = (windows / "msyh.ttc", windows / "simsun.ttc", assets / "cjk.ttf")
        chinese = next((path for path in choices if path.exists()), None)
        if chinese is None:
            raise ValueError("中文字体未找到，无法导出 PDF。")
        chinese_bold = windows / "msyhbd.ttc"
        pdfmetrics.registerFont(TTFont(cn, str(chinese), subfontIndex=0))
        pdfmetrics.registerFont(TTFont(cnb, str(chinese_bold if chinese_bold.exists() else chinese), subfontIndex=0))
        pdfmetrics.registerFont(TTFont(en, str(assets / "SourceSerif4-Regular.ttf")))
        pdfmetrics.registerFont(TTFont(bold, str(assets / "SourceSerif4-Semibold.ttf")))
    return cn, en, bold, cnb


def export(report, path):
    cn, en, bold, cnb = fonts()
    body = ParagraphStyle(
        "body", fontName=cn, fontSize=10.5, leading=14.5,
        textColor=colors.HexColor("#242930"), spaceAfter=5, wordWrap="CJK",
    )
    heading = ParagraphStyle(
        "heading", parent=body, fontName=cnb, fontSize=11.5, leading=16,
        spaceBefore=9, spaceAfter=4, keepWithNext=True,
    )
    item_heading = ParagraphStyle("itemHeading", parent=heading, fontSize=10.5, leading=14.5, spaceBefore=6)
    small = ParagraphStyle("small", parent=body, fontSize=8, leading=10.5, textColor=colors.HexColor("#69717c"))
    english = ParagraphStyle("english", parent=body, wordWrap=None)
    location = ParagraphStyle("location", parent=small, keepWithNext=True, spaceAfter=2)
    title = ParagraphStyle("title", parent=body, fontName=bold, fontSize=23, leading=27)
    english_glyphs = pdfmetrics.getFont(en).face.charWidths
    chinese_glyphs = pdfmetrics.getFont(cn).face.charWidths

    def markup(text, style):
        strong = style.fontName in {cnb, bold}
        current, run, output = None, [], []
        for character in str(text or ""):
            code = ord(character)
            if character in ("\n", "\t"):
                font = current or (cnb if strong else cn)
            elif code < 32:
                continue
            elif code in english_glyphs:
                font = bold if strong else en
            elif code in chinese_glyphs:
                font = cnb if strong else cn
            else:
                font = bold if strong else en
                character = "□" if ord("□") in english_glyphs else "?"
            if font != current and run:
                output.append(f'<font name="{current}">{escape("".join(run)).replace(chr(10), "<br/>")}</font>')
                run = []
            current = font
            run.append(character)
        if run:
            output.append(f'<font name="{current}">{escape("".join(run)).replace(chr(10), "<br/>")}</font>')
        return "".join(output)

    def paragraph(text, style=body):
        return Paragraph(markup(text, style), style)

    def marked(parts, style=body, prefix=""):
        marks = {
            "delete": (DELETE_FG, DELETE_BG, "strike"),
            "add": (HIGHLIGHT_FG, HIGHLIGHT_BG, "u"),
            "evidence": (HIGHLIGHT_FG, EVIDENCE_BG, ""),
        }
        runs = [markup(prefix, style)]
        for text, kind in parts:
            safe = markup(text, style)
            if kind in marks and safe:
                color, background, tag = marks[kind]
                if tag:
                    safe = f"<{tag}>{safe}</{tag}>"
                safe = f'<span color="{color}" backColor="{background}">{safe}</span>'
            runs.append(safe)
        return Paragraph("".join(runs), style)

    story = [paragraph("AGEssay", title), paragraph("英文期刊论文 / 审阅与同行评议报告", small), Spacer(1, 7)]
    pr = report.get("peer_review")
    review_task = report.get("review_task", "polish")
    counts = report["counts"]
    if pr and review_task == "peer_review":
        prc = pr["counts"]
        numbers = f"{pr['decision_label']}\n致命硬伤 {prc['fatal']}  ·  主要缺陷 {prc['major']}  ·  次要意见 {prc['minor']}"
    elif pr:
        prc = pr["counts"]
        numbers = (
            f"{pr['decision_label']}  （均分 {pr['avg_score']:.2f}/5.0）\n"
            f"硬伤/主要 {prc['fatal'] + prc['major']}  ·  语法 {counts['grammar']}  ·  逻辑 {counts['logic']}  ·  表达 {counts['style']}"
        )
    else:
        numbers = f"语法 {counts['grammar']}  ·  逻辑 {counts['logic']}  ·  推荐表达 {counts['style']}"
    info = Table(
        [[paragraph(numbers, item_heading), paragraph(f"审阅方式  {report['engine']}\n时间  {report['created']}", small)]],
        colWidths=[235, 276],
    )
    info.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f2f4f6")),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#dce1e7")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 14), ("RIGHTPADDING", (0, 0), (-1, -1), 14),
        ("TOPPADDING", (0, 0), (-1, -1), 10), ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
    ]))
    story.extend([
        info,
        paragraph("01  论文信息", heading), paragraph(report["title"]), paragraph(f"来源  {report['source']}", small),
    ])

    section_no = 2
    if pr:
        story.append(paragraph(f"{section_no:02d}  期刊同行审稿裁决与五维评分", heading))
        section_no += 1
        story.append(paragraph(
            f"目标档次：{pr['journal_tier_label']}  ·  学科领域：{pr['domain']}  ·  综合均分：{pr['avg_score']:.2f} / 5.0",
            small,
        ))
        if pr.get("verdict_one_liner"):
            story.append(paragraph(f"审稿结论（{pr['decision_label']}）：{pr['verdict_one_liner']}", item_heading))
        for n in pr.get("notices") or []:
            story.append(paragraph(n, small))
        score_rows = [[paragraph("评议维度", item_heading), paragraph("得分", item_heading), paragraph("评议说明", item_heading)]]
        for key, dim_name in DIMENSIONS:
            info_d = pr["scores"].get(key, {})
            score_rows.append([
                paragraph(dim_name, body),
                paragraph(f"{float(info_d.get('score', 3.0)):.1f} / 5.0", item_heading),
                paragraph(info_d.get("reason", ""), body),
            ])
        stbl = Table(score_rows, colWidths=[165, 62, 284])
        stbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef1f5")),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#dce1e7")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 8), ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        story.extend([stbl, Spacer(1, 6)])

        if pr.get("editor_comments_zh") or pr.get("editor_comments_en"):
            story.append(paragraph(f"{section_no:02d}  致编辑意见（Confidential Comments to Editor）", heading))
            section_no += 1
            if pr.get("editor_comments_zh"):
                story.append(paragraph(pr["editor_comments_zh"], body))
            if pr.get("editor_comments_en"):
                story.append(paragraph(pr["editor_comments_en"], english))

        story.append(paragraph(f"{section_no:02d}  主要意见与致命硬伤（Major Comments）", heading))
        section_no += 1
        if not pr["major_comments"]:
            story.append(paragraph("本次未检出致命硬伤或主要缺陷。", small))
        for num, c in enumerate(pr["major_comments"], 1):
            sev = SEVERITY_LABELS.get(c["severity"], c["severity"])
            story.append(paragraph(f"{num}.  [{sev} · {c['aspect']}]  {c['title']}", item_heading))
            story.append(paragraph(c["detail"], body))
            if c.get("action"):
                story.append(paragraph(f"修改/补实验建议：{c['action']}", body))
            for ref in (c.get("evidence") or [])[:3]:
                story.append(paragraph(ref["location"], location))
                story.append(marked([(ref["quote"], "evidence")], english, "原文  "))
            story.append(HRFlowable(width="100%", thickness=0.35, color=colors.HexColor("#e2e6eb")))
            story.append(Spacer(1, 4))

        story.append(paragraph(f"{section_no:02d}  次要意见（Minor Comments）", heading))
        section_no += 1
        if not pr["minor_comments"]:
            story.append(paragraph("本次未检出次要格式或细节瑕疵。", small))
        for num, c in enumerate(pr["minor_comments"], 1):
            story.append(paragraph(f"{num}.  [{c['aspect']}]  {c['title']}", item_heading))
            story.append(paragraph(c["detail"], body))
            if c.get("action"):
                story.append(paragraph(f"建议：{c['action']}", body))
            for ref in (c.get("evidence") or [])[:2]:
                story.append(paragraph(ref["location"], location))
                story.append(marked([(ref["quote"], "evidence")], english, "原文  "))
            story.append(HRFlowable(width="100%", thickness=0.35, color=colors.HexColor("#e2e6eb")))
            story.append(Spacer(1, 3))

        if pr.get("english_letter"):
            story.append(paragraph(f"{section_no:02d}  英文标准审稿信（English Peer-Review Letter）", heading))
            section_no += 1
            story.append(paragraph(pr["english_letter"], english))

    issue_groups = []
    if review_task != "peer_review":
        story.extend([
            paragraph(f"{section_no:02d}  语言与逻辑润色摘要", heading), paragraph(report["summary"]),
        ])
        section_no += 1
        for notice in report["notices"]:
            story.append(paragraph(notice, small))
        story.append(marked([("删改处", "delete"), ("  ·  ", "plain"), ("新增或替换", "add"), ("  ·  ", "plain"), ("逻辑证据", "evidence")], small, "标记说明  "))

        section_titles = {"grammar": "语法问题", "logic": "逻辑问题", "style": "推荐表达"}
        for index, category in enumerate(CATEGORIES, section_no):
            items = [item for item in report["items"] if item["category"] == category]
            section_start = len(story)
            story.append(paragraph(f"{index:02d}  {section_titles[category]}", heading))
            if not items:
                story.append(paragraph("本次未检出此类问题。", small))
            for number, item in enumerate(items, 1):
                flags = expression_label(item) if category == "style" else f"重要程度 {LEVELS[item['level']]}"
                if item["verify"]:
                    flags += "  ·  待作者核实"
                first = section_start if number == 1 else len(story)
                story.append(paragraph(f"{number}.  {flags}", item_heading))
                prefixes = {"location": "", "original": "原文  ", "message": "说明  ", "suggestion": "改写示例  " if category == "style" else "建议  "}
                for role, parts in finding_lines(item):
                    style = body
                    if role == "location":
                        style = location
                    elif role == "original" or (role == "suggestion" and category != "logic"):
                        style = english
                    story.append(marked(parts, style, prefixes[role]))
                story.append(HRFlowable(width="100%", thickness=0.35, color=colors.HexColor("#e2e6eb")))
                story.append(Spacer(1, 4))
                issue_groups.append(story[first:])

    usable_width = A4[0] - 84
    usable_height = A4[1] - 92
    def height(flow):
        return flow.wrap(usable_width, 10000)[1] + flow.getSpaceBefore() + flow.getSpaceAfter()

    measured, total = [], 0
    for flow in story:
        measured.append(total)
        total += height(flow)
    if usable_height < total < 2 * usable_height:
        midpoint = total / 2
        candidates = [
            index for index, flow in enumerate(story)
            if isinstance(flow, Paragraph) and flow.style.name == "heading"
            and re.match(r"0[1-5] ", flow.getPlainText())
            and total - usable_height + 35 < measured[index] < usable_height - 35
            and abs(measured[index] - midpoint) < total * 0.17
        ]
        if candidates:
            split = min(candidates, key=lambda index: abs(measured[index] - midpoint))
            story.insert(split, PageBreak())

    group_starts = {id(group[0]): group for group in issue_groups if sum(map(height, group)) <= 190}
    paginated = []
    index = 0
    while index < len(story):
        group = group_starts.get(id(story[index]))
        if group:
            paginated.append(KeepTogether(group))
            index += len(group)
        else:
            paginated.append(story[index])
            index += 1

    def footer(canvas, document):
        canvas.setStrokeColor(colors.HexColor("#dfe4ea"))
        canvas.line(36, 35, A4[0] - 36, 35)
        canvas.setFont(en, 8)
        canvas.setFillColor(colors.HexColor("#747d89"))
        canvas.drawString(36, 22, "AGEssay  |  Manuscript Review")
        canvas.drawRightString(A4[0] - 36, 22, str(document.page))

    destination = Path(path).with_suffix(".pdf")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=destination.parent, suffix=".pdf.tmp", delete=False) as stream:
        temporary = Path(stream.name)
    try:
        SimpleDocTemplate(
            str(temporary), pagesize=A4, rightMargin=36, leftMargin=36,
            topMargin=32, bottomMargin=48, title=f"AGEssay - {report['title']}", author="AGEssay",
        ).build(paginated, onFirstPage=footer, onLaterPages=footer)
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)
    return str(destination)
