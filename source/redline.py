"""Word-level evidence and replacement markings shared by the UI and PDF."""
from difflib import SequenceMatcher
import re

TOKENS = re.compile(r"\w+(?:[’'-]\w+)*|\s+|[^\w\s]", re.UNICODE)
DELETE_FG = "#af2133"
DELETE_BG = "#ffe5e8"
HIGHLIGHT_BG = "#fff0a4"
HIGHLIGHT_FG = "#282411"
EVIDENCE_BG = "#fff0a4"


def changes(original, replacement):
    before, after = TOKENS.findall(original), TOKENS.findall(replacement)
    if len(before) + len(after) > 1_500:
        return [(original, "delete")], [(replacement, "add")]
    removed, added = [], []
    matcher = SequenceMatcher(None, before, after, autojunk=False)
    for operation, i, j, x, y in matcher.get_opcodes():
        if j > i:
            removed.append(("".join(before[i:j]), "plain" if operation == "equal" else "delete"))
        if y > x:
            added.append(("".join(after[x:y]), "plain" if operation == "equal" else "add"))
    return removed, added


def finding_lines(item):
    language_edit = item["category"] in {"grammar", "style"}
    edited = None
    for index, ref in enumerate(item["evidence"]):
        if index == 0 and language_edit:
            original, edited = changes(ref["quote"], item["suggestion"])
        else:
            original = [(ref["quote"], "evidence")]
        yield "location", [(ref["location"], "plain")]
        yield "original", original
    yield "message", [(item["message"], "plain")]
    yield "suggestion", edited if edited is not None else [(item["suggestion"], "plain")]
