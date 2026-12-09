"""Extract manuscript paragraphs while retaining navigable source locations."""
from dataclasses import dataclass
from pathlib import Path
import re

SECTION_NAMES = r"abstract|summary|keywords?|introduction|background|literature review|related work|materials and methods|methods and materials|materials|methodology|methods?|study design|experimental design|data and methods|participants|statistical analysis|experiments?|experimental results|results and discussion|results|findings|discussion and conclusions?|discussion|limitations?|concluding remarks|conclusions?|references|bibliography|acknowledg(?:e)?ments?|funding|declarations?|appendix|supplementary materials?"
SECTION = re.compile(
    rf"^\s*(?:(?:\d+(?:\.\d+)*[.)]?|[IVX]+\.)\s+)?({SECTION_NAMES})(?:\s*[:.]\s*(.*))?\s*$",
    re.IGNORECASE,
)
END_SECTIONS = re.compile(
    r"references|bibliography|acknowledg(?:e)?ments?|funding|declarations?|appendix|supplementary materials?",
    re.IGNORECASE,
)
MAX_FILE_BYTES = 80_000_000
MAX_TEXT_CHARS = 700_000
MAX_PARAGRAPHS = 4_000


@dataclass(frozen=True)
class Block:
    text: str
    page: int | None = None
    heading: bool = False


@dataclass(frozen=True)
class Paragraph:
    id: str
    section: str
    text: str
    page: int | None
    kind: str

    @property
    def location(self):
        page = f"第 {self.page} 页 · " if self.page is not None else ""
        return f"{page}{self.section} · {self.id}"


@dataclass(frozen=True)
class Manuscript:
    title: str
    source: str
    paragraphs: tuple[Paragraph, ...]
    notes: tuple[str, ...]
    file_path: str = ""

    def editable_text(self):
        return "\n\n".join(paragraph.text for paragraph in self.paragraphs)


def text_blocks(text, page=None):
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    blocks = []
    lines = []

    def flush():
        if lines:
            blocks.append(Block(" ".join(lines), page))
            lines.clear()

    for line in text.split("\n"):
        line = line.strip()
        if not line:
            flush()
        elif SECTION.fullmatch(line):
            flush()
            blocks.append(Block(line, page))
        else:
            lines.append(line)
    flush()
    return blocks


def docx_blocks(path):
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph as WordParagraph

    document = Document(path)
    blocks = []
    title = document.core_properties.title.strip() if document.core_properties.title else ""
    for item in document.iter_inner_content():
        if isinstance(item, WordParagraph):
            text = item.text.strip()
            if text:
                style = item.style.name.casefold() if item.style else ""
                if style == "title":
                    title = text
                blocks.append(Block(text, heading=style.startswith("heading") or style == "title"))
        elif isinstance(item, Table):
            for row in item.rows:
                cells = tuple(dict.fromkeys(cell.text.strip() for cell in row.cells if cell.text.strip()))
                if cells:
                    blocks.append(Block(" | ".join(cells)))
    return blocks, title


def pdf_page_blocks(page):
    blocks = [block for block in page.get_text("blocks") if block[6] == 0 and block[4].strip()]
    if not blocks:
        return []
    center = page.rect.x0 + page.rect.width / 2
    left = [block for block in blocks if block[2] < center + 5]
    right = [block for block in blocks if block[0] > center - 5]
    two_columns = (
        len(left) >= 2 and len(right) >= 2
        and sum(len(block[4]) for block in left) >= 250
        and sum(len(block[4]) for block in right) >= 250
        and min(max(block[3] for block in left), max(block[3] for block in right))
        > max(min(block[1] for block in left), min(block[1] for block in right))
    )

    def by_y(items):
        return sorted(items, key=lambda block: (block[1], block[0]))

    if two_columns:
        wide = [block for block in blocks if block not in left and block not in right]
        ordered = []
        for full in by_y(wide):
            for column in (left, right):
                above = [block for block in column if block[1] < full[1]]
                ordered.extend(by_y(above))
                column[:] = [block for block in column if block not in above]
            ordered.append(full)
        ordered.extend(by_y(left) + by_y(right))
    else:
        ordered = by_y(blocks)

    result = []
    for block in ordered:
        text = block[4].strip()
        if re.fullmatch(r"\d{1,4}", text):
            continue
        result.extend(text_blocks(text, page.number + 1))
    return result


def pdf_blocks(path):
    import pymupdf

    blocks, missing = [], []
    with pymupdf.open(path) as document:
        if document.needs_pass:
            raise ValueError("PDF 受密码保护，请先解锁后导入。")
        title = (document.metadata.get("title") or "").strip()
        for page in document:
            page_blocks = pdf_page_blocks(page)
            if not page_blocks:
                missing.append(page.number + 1)
            blocks.extend(page_blocks)
            if len(blocks) > MAX_PARAGRAPHS:
                raise ValueError("稿件段落太多，请分成几份导入。")
    notes = ["PDF 按可提取文本导入。请在预览中核对双栏阅读顺序、图表和公式。"]
    if missing:
        pages = "、".join(map(str, missing[:12]))
        if len(missing) > 12:
            pages += f" 等 {len(missing)} 页"
        notes.append(f"PDF 第 {pages} 未提取到正文。请核对扫描页或图片。")
    return blocks, title, notes


def build(blocks, source, title="", notes=(), file_path=""):
    paragraphs = []
    section = "正文"
    end_matter = False
    total_chars = 0
    for index, block in enumerate(blocks):
        text = re.sub(r"\s+", " ", block.text).strip()
        if not text:
            continue
        match = SECTION.fullmatch(text)
        if match:
            section = match[1]
            end_matter = bool(END_SECTIONS.fullmatch(section))
        elif block.heading:
            section = text
        kind = "supplement" if end_matter else "body"
        if (match and not match[2]) or block.heading:
            kind = "heading"
        next_is_section = index + 1 < len(blocks) and SECTION.fullmatch(blocks[index + 1].text)
        inferred_title = not paragraphs and not match and len(text) < 220 and len(text.split()) >= 3 and not text.endswith(".")
        if inferred_title and (block.heading or next_is_section):
            title = title or text
            kind = "heading"
        paragraphs.append(Paragraph(f"P{len(paragraphs) + 1:04d}", section, text, block.page, kind))
        total_chars += len(text)
        if total_chars > MAX_TEXT_CHARS or len(paragraphs) > MAX_PARAGRAPHS:
            raise ValueError("稿件超过 70 万字符或 4,000 段，请分成几份导入。")
    if not paragraphs:
        raise ValueError("未提取到可选中文字。请使用带文本层的 PDF、DOCX、TXT 或粘贴正文。")
    if not any(paragraph.kind == "body" for paragraph in paragraphs):
        raise ValueError("稿件中没有可审阅的正文段落。")
    fallback_title = "未命名论文" if source == "粘贴文本" else Path(source).stem
    return Manuscript(title or fallback_title, source, tuple(paragraphs), tuple(notes), file_path)


def from_text(text):
    return build(text_blocks(text), "粘贴文本")


def from_file(path):
    path = Path(path)
    if path.stat().st_size > MAX_FILE_BYTES:
        raise ValueError("文件超过 80 MB，请分成几份导入。")
    suffix = path.suffix.lower()
    if suffix == ".txt":
        raw = path.read_bytes()
        try:
            encoding = "utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
            text = raw.decode(encoding)
        except UnicodeDecodeError as exc:
            raise ValueError("TXT 编码无法读取，请另存为 UTF-8 文件。") from exc
        return build(text_blocks(text), path.name, file_path=str(path))
    if suffix == ".docx":
        blocks, title = docx_blocks(path)
        return build(blocks, path.name, title, file_path=str(path))
    if suffix == ".pdf":
        blocks, title, notes = pdf_blocks(path)
        return build(blocks, path.name, title, notes, file_path=str(path))
    raise ValueError("请选择 DOCX、TXT 或带文本层的 PDF 文件。")


def extract_figure_pages(pdf_path, max_pages=8, dpi=120):
    """Render PDF pages containing figures/tables to JPEG data URLs for multimodal peer review."""
    import base64
    import pymupdf

    if not pdf_path or not Path(pdf_path).is_file() or Path(pdf_path).suffix.lower() != ".pdf":
        return []
    caption_re = re.compile(r"\b(?:Fig(?:ure)?\.?\s*\d+|Table\s*\d+|Scheme\s*\d+)\b", re.IGNORECASE)
    results = []
    try:
        with pymupdf.open(pdf_path) as doc:
            for page in doc:
                text = page.get_text("text") or ""
                if END_SECTIONS.search(text[:240]) and not caption_re.search(text):
                    continue
                has_img = bool(page.get_images())
                has_cap = bool(caption_re.search(text))
                if not (has_img or has_cap):
                    continue
                pix = page.get_pixmap(dpi=dpi)
                jpeg = pix.tobytes("jpeg", jpg_quality=78)
                b64 = base64.b64encode(jpeg).decode("ascii")
                caps = caption_re.findall(text)[:3]
                tag = ", ".join(dict.fromkeys(caps))
                label = f"第 {page.number + 1} 页" + (f" ({tag})" if tag else "")
                results.append({"page": page.number + 1, "label": label, "data_url": f"data:image/jpeg;base64,{b64}"})
                if len(results) >= max_pages:
                    break
    except Exception:
        return []
    return results
