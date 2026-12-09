"""Manuscript preview and review report widgets."""
from html import escape

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QTextCursor
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QDialog, QHeaderView, QHBoxLayout, QPlainTextEdit, QSplitter,
    QTableWidget, QTableWidgetItem, QTabWidget, QTextEdit, QVBoxLayout, QWidget,
)

from findings import CATEGORIES, LEVELS, expression_label
from peer_review_ui import PeerReviewPanel
from redline import DELETE_BG, DELETE_FG, EVIDENCE_BG, HIGHLIGHT_BG, HIGHLIGHT_FG, finding_lines
from style_helpers import Page, button, label
from ui_adaptation import FlowLayout


def utf16_length(text):
    return len(text.encode("utf-16-le")) // 2


class PaperView(QPlainTextEdit):
    def __init__(self):
        super().__init__()
        self.setObjectName("englishEdit")
        self.setReadOnly(True)
        self.setPlaceholderText("导入或粘贴论文后，将在这里显示章节与原文。")
        self.positions = {}

    def show_paper(self, paper):
        position = 0
        pieces = []
        self.positions.clear()
        for row in paper["paragraphs"]:
            page = f"  ·  第 {row['page']} 页" if row["page"] is not None else ""
            prefix = f"[{row['id']}]  {row['section']}{page}\n"
            self.positions[row["id"]] = position + utf16_length(prefix), row["text"]
            part = prefix + row["text"] + "\n\n"
            position += utf16_length(part)
            pieces.append(part)
        self.setPlainText("".join(pieces).rstrip())

    def select_quote(self, ref):
        start, text = self.positions[ref["id"]]
        offset = text.find(ref["quote"])
        if offset < 0:
            return
        start += utf16_length(text[:offset])
        cursor = self.textCursor()
        cursor.setPosition(start)
        cursor.setPosition(start + utf16_length(ref["quote"]), QTextCursor.MoveMode.KeepAnchor)
        self.setTextCursor(cursor)
        highlight = QTextEdit.ExtraSelection()
        highlight.cursor = cursor
        highlight.format.setBackground(QColor(EVIDENCE_BG))
        highlight.format.setForeground(QColor(HIGHLIGHT_FG))
        self.setExtraSelections([highlight])
        self.centerCursor()
        self.setFocus()


class EvidenceDialog(QDialog):
    def __init__(self, paper, evidence, parent):
        super().__init__(parent)
        self.setWindowTitle("定位原文")
        self.resize(920, 620)
        layout = QVBoxLayout(self)
        layout.addWidget(label(paper["title"], "heading"))
        positions = QComboBox()
        for ref in evidence:
            positions.addItem(ref["location"])
        layout.addWidget(positions)
        view = PaperView()
        view.show_paper(paper)
        layout.addWidget(view, 1)
        positions.currentIndexChanged.connect(lambda index: view.select_quote(evidence[index]))
        actions = QHBoxLayout()
        actions.addStretch()
        actions.addWidget(button("关闭", self.accept))
        layout.addLayout(actions)
        view.select_quote(evidence[0])


class ReportPage(Page):
    def __init__(self, host):
        super().__init__("审阅报告", "查看期刊同行审稿结论、五维评分与语言逻辑逐条建议，支持定位原文与导出 PDF。")
        self.host = host
        self.report = None
        self.paper = None
        self.visible_items = []

        self.report_tabs = QTabWidget()
        self.peer_panel = PeerReviewPanel(host, self.open_evidence_refs)
        self.report_tabs.addTab(self.peer_panel, "期刊同行审稿报告")

        polish_widget = QWidget()
        pbox = QVBoxLayout(polish_widget)
        pbox.setContentsMargins(12, 12, 12, 12)
        pbox.setSpacing(12)

        self.summary = label("完成一次论文审阅后，报告会显示在这里。", "muted")
        self.summary.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        pbox.addWidget(self.summary)
        actions = FlowLayout()
        self.category = QComboBox()
        self.category.addItem("所有类型", "")
        for code, text in CATEGORIES.items():
            self.category.addItem(text, code)
        self.level = QComboBox()
        self.level.addItem("所有重要程度", "")
        for code, text in LEVELS.items():
            self.level.addItem(f"重要程度 {text}", code)
        self.section = QComboBox()
        self.section.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.section.setMinimumContentsLength(13)
        self.section.addItem("所有章节", "")
        for control in (self.category, self.level, self.section):
            control.currentIndexChanged.connect(self.refilter)
            actions.addWidget(control)
        self.export_button = button("导出 PDF 报告", host.export_report, True)
        self.export_button.setEnabled(False)
        actions.addWidget(self.export_button)
        pbox.addLayout(actions)
        pbox.addWidget(label("红色删除线标出删改处，黄色标出新增、替换和逻辑证据。", "muted"))

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["类型", "重要程度", "位置", "说明"])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.table.itemSelectionChanged.connect(self.show_detail)

        self.detail = QTextEdit()
        self.detail.setReadOnly(True)
        self.detail.setPlaceholderText("选择一条问题查看详情。")
        self.detail.setMinimumHeight(200)
        split = QSplitter(Qt.Orientation.Vertical)
        split.addWidget(self.table)
        split.addWidget(self.detail)
        split.setSizes([250, 300])
        split.setMinimumHeight(310)
        pbox.addWidget(split, 1)

        self.locate = button("定位所引原文", self.open_evidence)
        self.locate.setEnabled(False)
        footer = QHBoxLayout()
        footer.addWidget(self.locate)
        self.shown_count = label("", "muted")
        footer.addWidget(self.shown_count, 1)
        pbox.addLayout(footer)

        self.report_tabs.addTab(polish_widget, "语言与逻辑润色明细")
        self.box.addWidget(self.report_tabs, 1)

    def open_evidence_refs(self, refs):
        if self.paper and refs:
            EvidenceDialog(self.paper, refs, self).exec()

    def populate(self, report, paper):
        self.report = report
        self.paper = paper
        self.locations = {row["id"]: row["section"] for row in paper["paragraphs"]}
        pr = report.get("peer_review")
        if pr:
            self.peer_panel.populate(pr, paper)
            self.report_tabs.setCurrentIndex(0)
        else:
            self.peer_panel.show_empty()
            self.report_tabs.setCurrentIndex(1)
        self.summary.setText(
            f"{report['title']}\n{report['engine']}  ·  {report['created']}\n{report['summary']}"
            + ("\n" + "\n".join(report["notices"]) if report["notices"] else "")
        )
        self.export_button.setEnabled(True)
        self.section.blockSignals(True)
        self.section.clear()
        self.section.addItem("所有章节", "")
        used = {self.locations[ref["id"]] for item in report["items"] for ref in item["evidence"]}
        for name in dict.fromkeys(row["section"] for row in paper["paragraphs"] if row["section"] in used):
            self.section.addItem(name if len(name) <= 38 else name[:37] + "…", name)
        self.section.blockSignals(False)
        self.category.setCurrentIndex(0)
        self.level.setCurrentIndex(0)
        self.refilter()

    def refilter(self, *_):
        if not self.report:
            return
        category, level, section = self.category.currentData(), self.level.currentData(), self.section.currentData()
        self.visible_items = [
            item for item in self.report["items"]
            if (not category or item["category"] == category)
            and (not level or item["level"] == level)
            and (not section or any(self.locations[ref["id"]] == section for ref in item["evidence"]))
        ]
        self.table.blockSignals(True)
        self.table.clearContents()
        self.table.setRowCount(len(self.visible_items))
        for index, item in enumerate(self.visible_items):
            location = " / ".join(ref["id"] for ref in item["evidence"])
            values = CATEGORIES[item["category"]], LEVELS[item["level"]], location, item["message"]
            for column, value in enumerate(values):
                cell = QTableWidgetItem(value)
                cell.setToolTip(value)
                self.table.setItem(index, column, cell)
        if self.visible_items:
            self.table.selectRow(0)
        self.table.blockSignals(False)
        self.shown_count.setText(f"显示 {len(self.visible_items)} / {len(self.report['items'])} 条")
        self.show_detail()

    def current(self):
        index = self.table.currentRow()
        if 0 <= index < len(self.visible_items):
            return self.visible_items[index]
        return None

    def show_detail(self):
        item = self.current()
        self.locate.setEnabled(item is not None)
        if item is None:
            self.detail.clear()
            return
        if item["category"] == "style":
            flags = f"推荐表达  ·  {expression_label(item)}"
        else:
            flags = f"{CATEGORIES[item['category']]}  ·  重要程度 {LEVELS[item['level']]}"
        if item["verify"]:
            flags += "  ·  待作者核实"
        styles = {
            "delete": f"background-color:{DELETE_BG};color:{DELETE_FG};text-decoration:line-through",
            "add": f"background-color:{HIGHLIGHT_BG};color:{HIGHLIGHT_FG};text-decoration:underline",
            "evidence": f"background-color:{EVIDENCE_BG};color:{HIGHLIGHT_FG}",
        }
        prefixes = {"location": "", "original": "原文　", "message": "说明　", "suggestion": "改写示例　" if item["category"] == "style" else "建议　"}
        blocks = [f"<p><b>{escape(flags)}</b></p>"]
        for role, parts in finding_lines(item):
            runs = []
            for text, mark in parts:
                safe = escape(text).replace("\n", "<br>")
                runs.append(f'<span style="{styles[mark]}">{safe}</span>' if mark in styles else safe)
            blocks.append(f"<p>{prefixes[role]}{''.join(runs)}</p>")
        self.detail.setHtml("".join(blocks))

    def open_evidence(self):
        item = self.current()
        if item:
            EvidenceDialog(self.paper, item["evidence"], self).exec()
