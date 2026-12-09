"""AGEssay Windows desktop entry point."""
from dataclasses import asdict
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

if len(sys.argv) > 1 and sys.argv[1] == "--worker":
    from worker import main
    main()
    raise SystemExit

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QFont, QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout,
    QFrame, QHBoxLayout, QLineEdit, QMainWindow, QMessageBox, QPlainTextEdit, QScrollArea,
    QStackedWidget, QTabWidget, QVBoxLayout, QWidget,
)

import api
import credentials
from indicator import BusyIndicator
from jobs import Job
from knowledge import LIBRARY, SKILL, WRITING_REFERENCES, articles
from manuscript import from_text
from peer_review import JOURNAL_TIERS, REVIEW_LANGS
from peer_review_ui import WorkflowTracker
import project
from style_helpers import Page, apply_theme, button, card, label
from ui_adaptation import FlowLayout, install
from ui_pages import PaperView, ReportPage

ENTRY = Path(__file__)
ICON = project.RESOURCE / "icons" / "AGEssay.ico"


class Window(QMainWindow):
    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.paper = None
        self.job = None
        self.job_type = None
        self.setWindowTitle("AGEssay")
        self.setWindowIcon(QIcon(str(ICON)))
        self.resize(1480, 960)
        self.setMinimumSize(760, 480)
        self.stack = QStackedWidget()
        self.navigation = []
        self.group = QButtonGroup(self)
        self.papers_page = self.build_import()
        self.review_page = self.build_review()
        self.report_page = ReportPage(self)
        self.settings_page = self.build_settings()
        root = QWidget()
        self.setCentralWidget(root)
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.build_sidebar())
        layout.addWidget(self.stack, 1)
        apply_theme(settings["theme"])
        self.go(0)
        self.update_controls()

    def build_sidebar(self):
        self.sidebar = QFrame()
        self.sidebar.setObjectName("sidebar")
        self.sidebar_layout = column = QVBoxLayout(self.sidebar)
        column.setContentsMargins(17, 27, 17, 22)
        column.setSpacing(8)
        row = QHBoxLayout()
        logo = label()
        pixmap = QPixmap(str(project.RESOURCE / "icons" / "AGEssay.png"))
        logo.setPixmap(pixmap.scaled(36, 36, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        row.addWidget(logo)
        brand = label("AGEssay")
        brand.setFont(QFont("Segoe UI", 14, QFont.Weight.Bold))
        row.addWidget(brand, 1)
        column.addLayout(row)
        column.addWidget(label("英文期刊论文审阅", "muted"))
        column.addSpacing(28)
        for index, (name, page) in enumerate((
            ("导入论文", self.papers_page), ("审阅中心", self.review_page),
            ("审阅报告", self.report_page), ("设置", self.settings_page),
        )):
            control = button(name, lambda _, page_index=index: self.go(page_index))
            control.setObjectName("nav")
            control.setCheckable(True)
            self.group.addButton(control)
            self.navigation.append(control)
            column.addWidget(control)
            self.stack.addWidget(page)
        column.addStretch()
        self.mode_label = label("", "muted")
        column.addWidget(self.mode_label)
        column.addWidget(button("论文知识库", self.open_library))
        self.sidebar_scroll = QScrollArea()
        self.sidebar_scroll.setWidgetResizable(True)
        self.sidebar_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.sidebar_scroll.setWidget(self.sidebar)
        self.sidebar_scroll.setFixedWidth(205)
        return self.sidebar_scroll

    def build_import(self):
        page = Page("导入论文", "选择 DOCX、TXT 或带文本层的 PDF，也可以粘贴正文。")
        actions = FlowLayout()
        self.pick = button("打开论文文件", self.pick_file, True)
        actions.addWidget(self.pick)
        actions.addWidget(button("粘贴论文", lambda: self.input_tabs.setCurrentIndex(1)))
        self.continue_button = button("前往审阅", lambda: self.go(1))
        actions.addWidget(self.continue_button)
        page.box.addLayout(actions)
        self.import_status = label("等待导入。", "muted")
        page.box.addWidget(self.import_status)
        self.title = QLineEdit()
        self.title.setPlaceholderText("论文标题")
        self.title.textChanged.connect(self.update_controls)
        title_form = QFormLayout()
        title_form.addRow("论文标题", self.title)
        page.box.addLayout(title_form)

        self.input_tabs = QTabWidget()
        self.preview = PaperView()
        self.preview.setMinimumHeight(280)
        self.input_tabs.addTab(self.preview, "原文预览")
        paste = QWidget()
        paste_layout = QVBoxLayout(paste)
        self.editor = QPlainTextEdit()
        self.editor.setObjectName("englishEdit")
        self.editor.setPlaceholderText("在此粘贴英文论文。请保留章节标题，段落之间留空行。")
        paste_layout.addWidget(self.editor, 1)
        self.paste_confirm = button("生成预览", self.use_paste, True)
        paste_layout.addWidget(self.paste_confirm, alignment=Qt.AlignmentFlag.AlignLeft)
        self.input_tabs.addTab(paste, "粘贴输入")
        page.box.addWidget(self.input_tabs, 1)
        return page

    def build_review(self):
        page = Page("审阅中心", "可单独执行语言逻辑润色、6 阶段期刊同行审稿，或一键综合审阅。")
        panel, content = card()
        self.review_name = label("请先导入论文。", "heading")
        self.review_mode = label("", "muted")
        content.addWidget(self.review_name)
        content.addWidget(self.review_mode)

        # 3-mode switcher cards
        content.addWidget(label("选择审阅模式", "muted"))
        self.task_group = QButtonGroup(self)
        self.task_buttons = {}
        mode_row = QHBoxLayout()
        mode_row.setSpacing(12)
        mode_defs = (
            ("polish", "语言与逻辑润色\n检查语法、表达与段落逻辑"),
            ("peer_review", "期刊同行审稿\n6 阶段工作流 · 审稿裁决与打分"),
            ("both", "综合审阅（同时执行）\n语言逻辑润色 + 6 阶段同行审稿"),
        )
        cur_task = self.settings.get("review_task", "polish")
        for code, caption in mode_defs:
            btn = button(caption, lambda _=False, c=code: self.choose_review_task(c))
            btn.setObjectName("modeBtn")
            btn.setCheckable(True)
            btn.setChecked(code == cur_task)
            self.task_group.addButton(btn)
            self.task_buttons[code] = btn
            mode_row.addWidget(btn, 1)
        content.addLayout(mode_row)

        # Peer-review workflow configuration subcard
        self.pr_config_box = QFrame()
        self.pr_config_box.setObjectName("subcard")
        pr_lay = QFormLayout(self.pr_config_box)
        pr_lay.setContentsMargins(16, 14, 16, 14)
        pr_lay.setSpacing(10)
        self.journal_tier = QComboBox()
        for code, text in JOURNAL_TIERS.items():
            self.journal_tier.addItem(text, code)
        self.journal_tier.setCurrentIndex(max(0, self.journal_tier.findData(self.settings.get("journal_tier", "q1"))))
        self.journal_tier.currentIndexChanged.connect(self.save_pr_prefs)

        self.review_lang = QComboBox()
        for code, text in REVIEW_LANGS.items():
            self.review_lang.addItem(text, code)
        self.review_lang.setCurrentIndex(max(0, self.review_lang.findData(self.settings.get("review_lang", "bilingual"))))
        self.review_lang.currentIndexChanged.connect(self.save_pr_prefs)

        self.vision_enabled = QCheckBox("启用 PDF 图表视觉核查（需多模态模型；纯文本模型自动降级为文本+图题）")
        self.vision_enabled.setChecked(bool(self.settings.get("vision_enabled", False)))
        self.vision_enabled.toggled.connect(self.save_pr_prefs)

        pr_lay.addRow("目标期刊档次", self.journal_tier)
        pr_lay.addRow("审稿报告语言", self.review_lang)
        pr_lay.addRow("图表视觉兼容", self.vision_enabled)
        content.addWidget(self.pr_config_box)

        actions = FlowLayout()
        self.start_button = button("开始审阅", self.start_review, True)
        self.stop_button = button("停止审阅", self.stop_review)
        actions.addWidget(self.start_button)
        actions.addWidget(self.stop_button)
        actions.addWidget(button("AI 接入设置", lambda: self.go(3)))
        content.addLayout(actions)
        page.box.addWidget(panel)

        state, status = card()
        self.workflow_tracker = WorkflowTracker()
        status.addWidget(self.workflow_tracker)
        self.indicator = BusyIndicator()
        self.indicator.hide()
        row = QHBoxLayout()
        row.addWidget(self.indicator)
        self.stage = label("审阅完成后可在报告页查看详情。")
        row.addWidget(self.stage, 1)
        status.addLayout(row)
        page.box.addWidget(state)
        page.box.addStretch()
        self.sync_pr_visibility()
        return page

    def choose_review_task(self, code):
        self.settings["review_task"] = code
        self.sync_pr_visibility()
        self.save_pr_prefs()
        self.update_controls()

    def sync_pr_visibility(self):
        task = self.settings.get("review_task", "polish")
        needs_pr = task in ("peer_review", "both")
        self.pr_config_box.setVisible(needs_pr)
        self.workflow_tracker.setVisible(needs_pr)

    def save_pr_prefs(self, *_):
        if not hasattr(self, "journal_tier"):
            return
        self.settings["journal_tier"] = self.journal_tier.currentData()
        self.settings["review_lang"] = self.review_lang.currentData()
        self.settings["vision_enabled"] = self.vision_enabled.isChecked()
        try:
            project.save_settings(self.settings)
        except OSError:
            pass

    def build_settings(self):
        page = Page("设置", "选择审阅方式、配置 AI 服务和界面主题。")
        panel, content = card()
        content.addWidget(label("审阅方式与 AI 接入", "heading"))
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.mode = QComboBox()
        self.mode.addItem("本地规则审阅", "local")
        self.mode.addItem("AI 深度审阅", "ai")
        self.mode.setCurrentIndex(max(0, self.mode.findData(self.settings["mode"])))
        self.api_url = QLineEdit(self.settings["api_url"])
        self.api_url.setPlaceholderText("https://服务地址/v1 或 http://127.0.0.1:端口/v1")
        self.model = QLineEdit(self.settings["api_model"])
        self.model.setPlaceholderText("填写服务商提供的模型名称")
        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        self.key.setPlaceholderText("留空保留本机已保存密钥")
        self.clear_key = QCheckBox("清除已保存的密钥")
        self.json_mode = QCheckBox("请求 JSON 格式响应")
        self.json_mode.setChecked(self.settings["json_mode"])
        for name, widget in (
            ("审阅方式", self.mode), ("兼容 API 地址", self.api_url), ("模型名称", self.model),
            ("API Key", self.key), ("", self.clear_key), ("", self.json_mode),
        ):
            form.addRow(name, widget)
        content.addLayout(form)
        content.addWidget(label(
            "本地规则直接在这台电脑上运行。AI 深度审阅会发送论文正文到所选服务，提交前会请你确认。"
            "支持兼容 Chat Completions 的服务和本机模型接口，密钥由 Windows 加密保存。", "muted",
        ))
        controls = FlowLayout()
        self.test_button = button("测试 AI 连接", self.test_ai)
        self.save_button = button("保存审阅设置", self.save_ai, True)
        controls.addWidget(self.test_button)
        controls.addWidget(self.save_button)
        content.addLayout(controls)
        self.settings_status = label("", "muted")
        content.addWidget(self.settings_status)
        page.box.addWidget(panel)

        theme_card, theme_content = card()
        theme_content.addWidget(label("外观", "heading"))
        theme = QComboBox()
        for name, value in (("Midnight · 黑白极简", "midnight"), ("Contrast · 高对比黑白", "contrast"), ("Paper · 白底黑字", "paper")):
            theme.addItem(name, value)
        theme.setCurrentIndex(max(0, theme.findData(self.settings["theme"])))
        theme.currentIndexChanged.connect(lambda _: self.choose_theme(theme.currentData()))
        theme_content.addWidget(theme)
        page.box.addWidget(theme_card)
        page.box.addStretch()
        return page

    def go(self, index):
        self.stack.setCurrentIndex(index)
        self.navigation[index].setChecked(True)

    def update_controls(self, *_):
        if not hasattr(self, "mode_label"):
            return
        busy = self.job is not None
        ready = self.paper is not None
        for action in (self.pick, self.paste_confirm, self.test_button, self.save_button):
            action.setEnabled(not busy)
        self.continue_button.setEnabled(ready)
        self.start_button.setEnabled(ready and not busy)
        self.stop_button.setEnabled(busy and self.job_type == "review" and not self.job.stopped)
        for btn in getattr(self, "task_buttons", {}).values():
            btn.setEnabled(not busy)
        if hasattr(self, "pr_config_box"):
            self.pr_config_box.setEnabled(not busy)
        self.report_page.export_button.setEnabled(self.report_page.report is not None and not busy)
        mode = "AI 深度审阅" if self.settings["mode"] == "ai" else "本地规则审阅"
        task_names = {"polish": "语言与逻辑润色", "peer_review": "期刊同行审稿", "both": "综合审阅（润色+审稿）"}
        task_label = task_names.get(self.settings.get("review_task", "polish"), "语言与逻辑润色")
        self.mode_label.setText(f"{mode}\n{task_label}")
        if self.settings["mode"] == "ai":
            self.review_mode.setText(f"{mode} · {self.settings['api_model']}  |  当前模式：{task_label}")
        else:
            extra = "（提示：期刊同行审稿需在设置中启用 AI 模型）" if self.settings.get("review_task") in ("peer_review", "both") else ""
            self.review_mode.setText(f"本地规则检查常见语法、推荐表达和部分跨段落疑点。{extra}")
        self.review_name.setText(self.title.text().strip() or (self.paper["title"] if ready else "请先导入论文。"))

    def launch(self, request, success, failure, progress=None, cancelled=None):
        if self.job:
            return
        self.job_type = request["task"]
        job = Job(request, ENTRY, self)
        self.job = job
        job.success.connect(success)
        job.failure.connect(failure)
        if progress:
            job.progress.connect(progress)
        if cancelled:
            job.cancelled.connect(cancelled)

        def clear():
            self.job = None
            self.job_type = None
            self.update_controls()
            job.deleteLater()

        job.done.connect(clear)
        self.update_controls()
        job.start()

    def pick_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "打开英文论文", "", "论文文件 (*.docx *.pdf *.txt)")
        if not path:
            return
        self.import_status.setText("正在读取论文…")
        self.launch({"task": "import", "path": path}, self.show_paper, self.import_failed)

    def import_failed(self, message):
        self.import_status.setText(message)

    def use_paste(self):
        try:
            self.show_paper(asdict(from_text(self.editor.toPlainText())))
        except ValueError as error:
            self.import_failed(str(error))

    def show_paper(self, paper):
        self.paper = paper
        self.title.setText(paper["title"])
        self.preview.show_paper(paper)
        self.input_tabs.setCurrentIndex(0)
        count = sum(row["kind"] == "body" for row in paper["paragraphs"])
        details = [f"{paper['source']}  ·  {count} 个可审阅正文段落", *paper["notes"]]
        self.import_status.setText("\n".join(details))
        self.update_controls()

    def start_review(self):
        paper = {**self.paper, "title": self.title.text().strip() or self.paper["title"]}
        settings = self.settings.copy()
        task = settings.get("review_task", "polish")
        if task in ("peer_review", "both") and settings["mode"] != "ai":
            QMessageBox.information(
                self, "需要 AI 模型",
                "「期刊同行审稿」工作流需要 AI 大模型支持。请在「设置」中将审阅方式切换为「AI 深度审阅」并配置 API。",
            )
            self.go(3)
            return
        if settings["mode"] == "ai":
            try:
                _, host = api.endpoint(settings["api_url"])
            except ValueError as error:
                self.stage.setText(str(error))
                return
            vision_tip = "（含 PDF 图表页截图）" if (task in ("peer_review", "both") and settings.get("vision_enabled")) else ""
            answer = QMessageBox.question(
                self, "确认 AI 审阅",
                f"本次将把论文标题和正文{vision_tip}发送至 {host} 的所选模型。是否继续？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        self.workflow_tracker.reset()
        self.stage.setText("正在启动审阅…")
        self.indicator.show()

        def on_progress(message):
            self.stage.setText(message)
            self.workflow_tracker.update_from_message(message)

        def ready(report):
            self.indicator.hide()
            if report.get("peer_review"):
                self.workflow_tracker.mark_all_done()
            self.stage.setText("审阅完成。")
            self.report_page.populate(report, paper)
            self.go(2)

        def failed(message):
            self.indicator.hide()
            self.stage.setText(message)

        self.launch(
            {"task": "review", "manuscript": paper, "settings": settings},
            ready, failed, on_progress, lambda: failed("本次审阅已停止。"),
        )

    def stop_review(self):
        if self.job_type == "review":
            self.stage.setText("正在停止审阅…")
            self.job.stop()
            self.update_controls()

    def export_report(self):
        report = self.report_page.report
        if not report:
            return
        try:
            project.REPORTS.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            QMessageBox.information(self, "无法创建报告目录", str(error))
            return
        name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", report["title"])[:70].rstrip(". ")
        path, _ = QFileDialog.getSaveFileName(
            self, "导出审阅报告", str(project.REPORTS / f"{name or '论文'}-审阅报告.pdf"), "PDF 文件 (*.pdf)",
        )
        if not path:
            return

        def exported(destination):
            QMessageBox.information(self, "PDF 已导出", destination)

        self.launch(
            {"task": "export", "report": report, "path": path}, exported,
            lambda message: QMessageBox.information(self, "PDF 导出失败", message),
        )

    def form_settings(self, require_api=False):
        value = {
            **self.settings, "mode": self.mode.currentData(), "api_url": self.api_url.text().strip(),
            "api_model": self.model.text().strip(), "json_mode": self.json_mode.isChecked(),
        }
        if require_api or value["mode"] == "ai" or value["api_url"] or self.key.text().strip():
            api.endpoint(value["api_url"])
        if (require_api or value["mode"] == "ai") and not value["api_model"]:
            raise ValueError("请填写模型名称。")
        if self.clear_key.isChecked() and self.key.text().strip():
            raise ValueError("请选择清除密钥或填写新密钥。")
        return value

    def save_ai(self):
        try:
            settings = self.form_settings()
            if self.clear_key.isChecked():
                credentials.save_key("", "")
            elif self.key.text().strip():
                credentials.save_key(urlsplit(settings["api_url"]).hostname, self.key.text().strip())
            project.save_settings(settings)
        except (OSError, ValueError) as error:
            self.settings_status.setText(str(error))
            return
        self.settings = settings
        self.key.clear()
        self.clear_key.setChecked(False)
        self.settings_status.setText("审阅设置已保存。")
        self.update_controls()

    def test_ai(self):
        try:
            settings = self.form_settings(require_api=True)
        except ValueError as error:
            self.settings_status.setText(str(error))
            return
        self.settings_status.setText("正在连接模型，只发送测试指令…")
        request = {"task": "connection", "settings": settings}
        if self.key.text().strip() or self.clear_key.isChecked():
            request["key"] = self.key.text().strip()
        self.launch(
            request, lambda _: self.settings_status.setText("连接和模型响应正常。"), self.settings_status.setText,
        )

    def choose_theme(self, value):
        try:
            settings = {**self.settings, "theme": value}
            project.save_settings(settings)
        except OSError as error:
            self.settings_status.setText(str(error))
            return
        self.settings = settings
        apply_theme(value)

    def open_library(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("论文知识库")
        dialog.resize(910, 760)
        layout = QVBoxLayout(dialog)
        layout.addWidget(label("论文知识库", "heading"))
        row = FlowLayout()
        row.addWidget(button("查看基础提示词", lambda: self.view_reference(dialog, "科技英语基础提示词", SKILL)))
        row.addWidget(button("语法与写作教材", lambda: self.view_reference(dialog, "语法与写作教材", WRITING_REFERENCES)))
        row.addWidget(button("查看 CC BY 4.0", lambda: self.open_url(QUrl("https://creativecommons.org/licenses/by/4.0/"))))
        layout.addLayout(row)
        for article in articles():
            panel, deck = card()
            deck.addWidget(label(article["title"]))
            deck.addWidget(label(f"{article['journal']}  ·  {article['year']}  ·  {article['volume']}\n{article['authors']}", "muted"))
            deck.addWidget(label(article["focus"]))
            links = FlowLayout()
            pdf_path = LIBRARY / "papers" / article["file"]
            links.addWidget(button("打开原文 PDF", lambda _, path=pdf_path: self.open_url(QUrl.fromLocalFile(str(path)))))
            doi = f"https://doi.org/{article['doi']}"
            links.addWidget(button("出版方页面", lambda _, url=doi: self.open_url(QUrl(url))))
            deck.addLayout(links)
            layout.addWidget(panel)
        layout.addWidget(button("关闭", dialog.accept))
        dialog.exec()

    def view_reference(self, parent, title, path):
        dialog = QDialog(parent)
        dialog.setWindowTitle(title)
        dialog.resize(840, 620)
        layout = QVBoxLayout(dialog)
        editor = QPlainTextEdit()
        editor.setReadOnly(True)
        editor.setPlainText(path.read_text(encoding="utf-8"))
        layout.addWidget(editor, 1)
        layout.addWidget(button("关闭", dialog.accept), alignment=Qt.AlignmentFlag.AlignRight)
        dialog.exec()

    def open_url(self, url):
        if not QDesktopServices.openUrl(url):
            QMessageBox.information(self, "无法打开", url.toLocalFile() if url.isLocalFile() else url.toString())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "sidebar_scroll"):
            width = 180 if self.width() < 1100 else 205
            self.sidebar_scroll.setFixedWidth(width)
            margin = 10 if width == 180 else 17
            self.sidebar_layout.setContentsMargins(margin, 20, margin, 18)

    def closeEvent(self, event):
        if self.job:
            answer = QMessageBox.question(
                self, "后台任务正在运行", "停止当前任务并退出 AGEssay？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self.job.stop()
            if self.job:
                self.job.child.waitForFinished(1500)
        super().closeEvent(event)


def main():
    application = QApplication(sys.argv)
    application.setApplicationName("AGEssay")
    application.setStyle("Fusion")
    application.setWindowIcon(QIcon(str(ICON)))
    application.setFont(QFont("Segoe UI Variable", 11))
    install(application)
    try:
        settings = project.load_settings()
    except ValueError as error:
        QMessageBox.information(None, "AGEssay 设置", str(error))
        settings = project.DEFAULTS.copy()
    window = Window(settings)
    window.show()
    return application.exec()


if __name__ == "__main__":
    raise SystemExit(main())
