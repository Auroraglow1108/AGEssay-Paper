"""Evidence and report primitives shared by local and AI review."""
from datetime import datetime
import re

from redline import changes

CATEGORIES = {"grammar": "语法", "logic": "逻辑", "style": "推荐表达"}
EXPRESSION_PATTERNS = {
    "postmodifier": "后置定语",
    "non_defining": "非限制性定语从句",
    "anticipatory_it": "it 形式主语",
    "section_expression": "章节表达",
}
LEVELS = {"high": "高", "medium": "中", "low": "低"}
LEVEL_RANK = {key: rank for rank, key in enumerate(LEVELS)}
CATEGORY_RANK = {key: rank for rank, key in enumerate(CATEGORIES)}


def finding(category, level, message, suggestion, evidence, *, verify=False, pattern=None):
    item = {
        "category": category, "level": level, "message": message, "suggestion": suggestion,
        "evidence": evidence, "verify": verify,
    }
    if category == "style" and isinstance(pattern, str) and pattern in EXPRESSION_PATTERNS:
        item["pattern"] = pattern
    return item


def expression_label(item):
    return EXPRESSION_PATTERNS.get(item.get("pattern"), "学术表达")


def evidence(paragraph_id, quote):
    return {"id": paragraph_id, "quote": quote}


def normalized(text):
    return re.sub(r"\s+", " ", text).strip()


def localize(items, paragraphs):
    positions = {paragraph["id"]: paragraph for paragraph in paragraphs}
    for item in items:
        for ref in item["evidence"]:
            paragraph = positions[ref["id"]]
            page = f"第 {paragraph['page']} 页 · " if paragraph["page"] is not None else ""
            ref["location"] = f"{page}{paragraph['section']} · {ref['id']}"
    return sorted(
        items, key=lambda item: (
            CATEGORY_RANK[item["category"]], LEVEL_RANK[item["level"]], item["evidence"][0]["id"],
        ),
    )


def first_changed(parts, mark):
    offset = 0
    for text, kind in parts:
        if kind == mark:
            return offset
        offset += len(text)
    return None


def deduplicate(items, paragraphs):
    texts = {paragraph["id"]: paragraph["text"] for paragraph in paragraphs}
    seen = set()
    unique = []
    for item in items:
        if item["category"] in {"grammar", "style"}:
            first = item["evidence"][0]
            before, after = changes(first["quote"], item["suggestion"])
            removed = normalized("".join(text for text, mark in before if mark == "delete"))
            inserted = normalized("".join(text for text, mark in after if mark == "add"))
            offsets = (first_changed(before, "delete"), first_changed(after, "add"))
            offset = min((value for value in offsets if value is not None), default=0)
            start = texts[first["id"]].find(first["quote"])
            signature = item["category"], first["id"], start + offset, removed, inserted
        else:
            signature = item["category"], tuple(sorted((ref["id"], ref["quote"]) for ref in item["evidence"]))
        if signature not in seen:
            unique.append(item)
            seen.add(signature)
    return unique


def compatible_expressions(items, paragraphs):
    texts = {row["id"]: row["text"] for row in paragraphs}

    def span(item):
        ref = item["evidence"][0]
        start = texts[ref["id"]].find(ref["quote"])
        return ref["id"], start, start + len(ref["quote"])

    errors = {}
    for item in items:
        if item["category"] == "grammar":
            pid, start, end = span(item)
            errors.setdefault(pid, []).append((start, end))
    for item in items:
        if item["category"] == "style":
            pid, start, end = span(item)
            if any(start < right and left < end for left, right in errors.get(pid, [])):
                continue
        yield item


def build_report(payload, items, engine, reviewed_paragraphs, notices, overview=""):
    paragraphs = payload["paragraphs"]
    unique = deduplicate(items, paragraphs)
    items = localize(list(compatible_expressions(unique, paragraphs)), paragraphs)
    counts = {key: sum(item["category"] == key for item in items) for key in CATEGORIES}
    thesis = (
        f"已审阅 {reviewed_paragraphs} 个正文段落。"
        f"发现 {counts['grammar']} 条语法问题、{counts['logic']} 条逻辑疑点和 {counts['style']} 条推荐表达。"
    )
    return {
        "title": payload["title"], "source": payload["source"], "engine": engine,
        "created": datetime.now().astimezone().isoformat(sep=" ", timespec="minutes"),
        "summary": thesis + ("\n" + overview if overview else ""),
        "notices": list(payload.get("notes", [])) + list(notices),
        "items": items, "counts": counts,
    }
