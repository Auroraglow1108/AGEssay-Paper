"""Polished PySide6 widgets for the 6-stage AI Peer Review workflow and report."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication, QFrame, QGridLayout, QHBoxLayout, QLabel, QMessageBox,
    QPlainTextEdit, QProgressBar, QPushButton, QScrollArea, QTabWidget, QVBoxLayout, QWidget,
)

from peer_review import DECISION_LABELS, DIMENSIONS, SEVERITY_LABELS
from style_helpers import button, card, label
from ui_adaptation import FlowLayout

STAGES = (
    "0 解析结构",
    "1 参数账本",
    "2 硬伤审计",
    "3 证据闭环",
    "4 档次裁决",
    "5 校验输出",
)

DECISION_STYLES = {
    "Accept": ("#059669", "#ffffff"),
    "Minor Revision": ("#2563eb", "#ffffff"),
    "Major Revision": ("#d97706", "#ffffff"),
    "Reject": ("#dc2626", "#ffffff"),
}

SEVERITY_STYLES = {
    "fatal": ("#dc2626", "#ffffff"),
    "major": ("#d97706", "#ffffff"),
    "minor": ("#4b5563", "#ffffff"),
}


def pill_badge(text, bg, fg="#ffffff", font_px=14, pad="5px 12px"):
    w = QLabel(text)
    w.setTextFormat(Qt.TextFormat.PlainText)
    w.setStyleSheet(
        f"background:{bg};color:{fg};border-radius:7px;padding:{pad};"
        f"font-size:{font_px}px;font-weight:600;"
    )
    return w


class WorkflowTracker(QFrame):
    """Horizontal 6-stage visual progress bar for the AI peer-review workflow."""

    def __init__(self):
        super().__init__()
        self.setObjectName("subcard")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 14, 16, 14)
        outer.setSpacing(10)
        outer.addWidget(label("6 阶段 AI 审稿工作流进度", "muted"))
        row = FlowLayout()
        self.pills = []
        for text in STAGES:
            p = QLabel(text)
            p.setObjectName("stagePill")
            p.setTextFormat(Qt.TextFormat.PlainText)
            row.addWidget(p)
            self.pills.append(p)
        outer.addLayout(row)
        self.reset()

    def _restyle(self, widget, name):
        widget.setObjectName(name)
        widget.style().unpolish(widget)
        widget.style().polish(widget)

    def reset(self):
        for i, p in enumerate(self.pills):
            p.setText(STAGES[i])
            self._restyle(p, "stagePill")

    def set_stage(self, active_index):
        for i, p in enumerate(self.pills):
            if i < active_index:
                p.setText("√ " + STAGES[i])
                self._restyle(p, "stagePillDone")
            elif i == active_index:
                p.setText("● " + STAGES[i])
                self._restyle(p, "stagePillActive")
            else:
                p.setText(STAGES[i])
                self._restyle(p, "stagePill")

    def mark_all_done(self):
        for i, p in enumerate(self.pills):
            p.setText("√ " + STAGES[i])
            self._restyle(p, "stagePillDone")

    def update_from_message(self, message):
        for idx in range(len(STAGES)):
            if f"[Stage {idx}/5]" in message:
                self.set_stage(idx)
                return True
        return False


def _score_color(score):
    if score >= 4.0:
        return "#10b981"
    if score >= 3.0:
        return "#3b82f6"
    if score >= 2.5:
        return "#f59e0b"
    return "#ef4444"


def _clear_layout(layout):
    while layout.count():
        item = layout.takeAt(0)
        w = item.widget()
        if w is not None:
            w.deleteLater()
        elif item.layout() is not None:
            _clear_layout(item.layout())


class PeerReviewPanel(QScrollArea):
    """Aesthetic, structured journal peer-review report viewer."""

    def __init__(self, host, evidence_opener):
        super().__init__()
        self.host = host
        self.evidence_opener = evidence_opener
        self.pr = None
        self.paper = None
        self.setWidgetResizable(True)
        self.container = QWidget()
        self.setWidget(self.container)
        self.box = QVBoxLayout(self.container)
        self.box.setContentsMargins(6, 10, 12, 16)
        self.box.setSpacing(14)
        self.show_empty()

    def show_empty(self):
        _clear_layout(self.box)
        self.pr = None
        panel, content = card()
        content.addWidget(label("尚未生成期刊同行审稿报告", "heading"))
        content.addWidget(label("在「审阅中心」选择「期刊同行审稿」或「综合审阅」并运行后，这里将展示 6 阶段审稿结论、五维评分与逐条审稿意见。", "muted"))
        self.box.addWidget(panel)
        self.box.addStretch()

    def populate(self, pr, paper):
        _clear_layout(self.box)
        self.pr = pr
        self.paper = paper

        # ---- 1. Decision Hero Card ----
        hero, hc = card()
        top_row = QHBoxLayout()
        top_row.setSpacing(10)
        bg, fg = DECISION_STYLES.get(pr["decision"], ("#4b5563", "#ffffff"))
        top_row.addWidget(pill_badge(pr["decision_label"], bg, fg, font_px=16, pad="7px 16px"))
        tier_pill = label(pr["journal_tier_label"], "pillTag")
        tier_pill.setWordWrap(False)
        top_row.addWidget(tier_pill)
        dom = pr["domain"] if len(pr["domain"]) <= 30 else pr["domain"][:29] + "…"
        domain_pill = label(f"领域：{dom}", "pillTag")
        domain_pill.setWordWrap(False)
        top_row.addWidget(domain_pill)
        score_pill = label(f"综合均分：{pr['avg_score']:.2f} / 5.0", "pillTag")
        score_pill.setWordWrap(False)
        top_row.addWidget(score_pill)
        top_row.addStretch()
        hc.addLayout(top_row)

        verdict = label(pr["verdict_one_liner"] or "已完成 6 阶段同行评议。")
        verdict.setStyleSheet("font-size:18px;font-weight:600;padding-top:4px;")
        verdict.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        hc.addWidget(verdict)

        counts = pr["counts"]
        meta_txt = (
            f"致命硬伤 {counts['fatal']}  ·  主要缺陷 {counts['major']}  ·  次要意见 {counts['minor']}"
            f"    |    {pr['engine']}  ·  {pr['created']}"
        )
        hc.addWidget(label(meta_txt, "muted"))
        if pr.get("notices"):
            hc.addWidget(label("\n".join(pr["notices"]), "muted"))

        act_row = QHBoxLayout()
        act_row.setSpacing(10)
        if pr.get("english_letter"):
            act_row.addWidget(button("复制英文审稿信", self.copy_english_letter, True))
        act_row.addWidget(button("复制中文审稿报告", self.copy_chinese_report))
        act_row.addWidget(button("导出 PDF 报告", self.host.export_report))
        act_row.addStretch()
        hc.addLayout(act_row)
        self.box.addWidget(hero)

        # ---- 2. Five-Dimension Score Card ----
        sc_card, sc_box = card()
        sc_box.addWidget(label("五维学术评议打分（满分 5.0）", "heading"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(12)
        for row_i, (key, dim_name) in enumerate(DIMENSIONS):
            info = pr["scores"].get(key, {"score": 3.0, "reason": ""})
            val = float(info.get("score", 3.0))
            reason = info.get("reason", "")

            name_lbl = label(dim_name)
            name_lbl.setWordWrap(False)
            name_lbl.setMinimumWidth(215)
            bar = QProgressBar()
            bar.setRange(0, 50)
            bar.setValue(int(round(val * 10)))
            bar.setTextVisible(False)
            bar.setFixedHeight(10)
            bar.setFixedWidth(150)
            bar.setStyleSheet(
                f"QProgressBar{{border:0;background:#262930;border-radius:5px;}}"
                f"QProgressBar::chunk{{background:{_score_color(val)};border-radius:5px;}}"
            )
            num_lbl = label(f"{val:.1f} / 5.0")
            num_lbl.setWordWrap(False)
            num_lbl.setStyleSheet(f"font-weight:600;color:{_score_color(val)};")
            num_lbl.setMinimumWidth(82)
            reason_lbl = label(reason, "muted")

            grid.addWidget(name_lbl, row_i, 0, Qt.AlignmentFlag.AlignVCenter)
            grid.addWidget(bar, row_i, 1, Qt.AlignmentFlag.AlignVCenter)
            grid.addWidget(num_lbl, row_i, 2, Qt.AlignmentFlag.AlignVCenter)
            grid.addWidget(reason_lbl, row_i, 3, Qt.AlignmentFlag.AlignVCenter)
        grid.setColumnStretch(3, 1)
        sc_box.addLayout(grid)
        self.box.addWidget(sc_card)

        # ---- 3. Detailed Comments Tabs ----
        tabs = QTabWidget()
        tabs.setMinimumHeight(420)
        tabs.addTab(self._build_comment_list(pr["major_comments"], empty_text="本次未检出致命硬伤或主要缺陷。"),
                    f"主要意见与硬伤 ({len(pr['major_comments'])})")
        tabs.addTab(self._build_comment_list(pr["minor_comments"], empty_text="本次未检出次要格式或细节瑕疵。"),
                    f"次要意见 ({len(pr['minor_comments'])})")
        tabs.addTab(self._build_editor_tab(pr), "致编辑意见")
        if pr.get("english_letter"):
            tabs.addTab(self._build_letter_tab(pr["english_letter"]), "英文审稿信")
        self.box.addWidget(tabs, 1)

    def _build_comment_list(self, comments, empty_text):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        scroll.setWidget(inner)
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(12)
        if not comments:
            lay.addWidget(label(empty_text, "muted"))
            lay.addStretch()
            return scroll

        for idx, item in enumerate(comments, 1):
            sub = QFrame()
            sub.setObjectName("subcard")
            sb = QVBoxLayout(sub)
            sb.setContentsMargins(16, 14, 16, 14)
            sb.setSpacing(8)

            hdr = FlowLayout()
            sev_bg, sev_fg = SEVERITY_STYLES.get(item["severity"], ("#4b5563", "#ffffff"))
            hdr.addWidget(pill_badge(f"{idx}. {SEVERITY_LABELS.get(item['severity'], item['severity'])}", sev_bg, sev_fg, 13, "3px 9px"))
            hdr.addWidget(label(item["aspect"], "pillTag"))
            title_lbl = label(item["title"])
            title_lbl.setStyleSheet("font-weight:600;font-size:17px;")
            hdr.addWidget(title_lbl)
            sb.addLayout(hdr)

            detail_lbl = label(item["detail"])
            detail_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            sb.addWidget(detail_lbl)

            if item.get("action"):
                act_lbl = label(f"修改 / 补实验建议：{item['action']}", "muted")
                act_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                sb.addWidget(act_lbl)

            ev = item.get("evidence") or []
            if ev:
                ev_row = FlowLayout()
                locs = "  |  ".join(ref["location"] for ref in ev[:3])
                ev_row.addWidget(label(f"原文依据：{locs}", "muted"))
                loc_btn = QPushButton("定位所引原文")
                loc_btn.clicked.connect(lambda _=False, refs=ev: self.evidence_opener(refs))
                ev_row.addWidget(loc_btn)
                sb.addLayout(ev_row)

            lay.addWidget(sub)
        lay.addStretch()
        return scroll

    def _build_editor_tab(self, pr):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)
        lay.addWidget(label("中文致编辑简评（Confidential Comments to Editor）", "muted"))
        ed_zh = QPlainTextEdit(pr.get("editor_comments_zh") or "（无）")
        ed_zh.setReadOnly(True)
        ed_zh.setMaximumHeight(170)
        lay.addWidget(ed_zh)
        if pr.get("editor_comments_en"):
            lay.addWidget(label("English Confidential Comments to Editor", "muted"))
            ed_en = QPlainTextEdit(pr["editor_comments_en"])
            ed_en.setObjectName("englishEdit")
            ed_en.setReadOnly(True)
            lay.addWidget(ed_en, 1)
        return w

    def _build_letter_tab(self, text):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)
        edit = QPlainTextEdit(text)
        edit.setObjectName("englishEdit")
        edit.setReadOnly(True)
        lay.addWidget(edit, 1)
        return w

    def copy_english_letter(self):
        if not self.pr or not self.pr.get("english_letter"):
            return
        QApplication.clipboard().setText(self.pr["english_letter"])
        QMessageBox.information(self, "已复制", "英文标准审稿信已复制到剪贴板，可直接粘贴到期刊审稿系统。")

    def copy_chinese_report(self):
        if not self.pr:
            return
        pr = self.pr
        lines = [
            f"【论文审稿报告】{pr['title']}",
            f"目标期刊档次：{pr['journal_tier_label']}  |  审稿建议：{pr['decision_label']}  |  综合均分：{pr['avg_score']:.2f}/5.0",
            f"核心结论：{pr['verdict_one_liner']}",
            "",
            "【五维评分】",
        ]
        for key, dim_name in DIMENSIONS:
            info = pr["scores"].get(key, {})
            lines.append(f"- {dim_name}: {info.get('score', 0):.1f}/5.0 — {info.get('reason', '')}")
        lines.append("\n【致编辑意见】\n" + (pr.get("editor_comments_zh") or ""))
        lines.append("\n【主要意见与致命硬伤】")
        for i, c in enumerate(pr["major_comments"], 1):
            lines.append(f"{i}. [{SEVERITY_LABELS.get(c['severity'], c['severity'])}/{c['aspect']}] {c['title']}")
            lines.append(f"   问题：{c['detail']}")
            if c.get("action"):
                lines.append(f"   建议：{c['action']}")
        lines.append("\n【次要意见】")
        for i, c in enumerate(pr["minor_comments"], 1):
            lines.append(f"{i}. [{c['aspect']}] {c['title']}：{c['detail']}（建议：{c.get('action', '')}）")
        QApplication.clipboard().setText("\n".join(lines))
        QMessageBox.information(self, "已复制", "中文审稿报告已复制到剪贴板。")
