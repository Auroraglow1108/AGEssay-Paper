"""Conservative offline grammar rules and explicit evidence consistency checks."""
import re

from findings import evidence, finding
from language_review import ADDITIONAL_GRAMMAR_RULES, expression_findings

NOUNS = r"participants|patients|samples|studies|observations|experiments|variables|methods|groups|datasets|models|factors|outcomes|measurements"
RESEARCH_VERBS = r"show|suggest|indicate|demonstrate|examine|investigate|evaluate|reveal|find|provide|confirm|report|use|include|require|allow|help|reduce|increase|improve|affect"
RULES = [
    (r"^(This|The) study (aim|show|suggest|demonstrate|reveal|indicate|report|examine|investigate)\b",
     r"\1 study \2s", "单数主语 study 需要第三人称单数谓语。"),
    (rf"^(The|These) (results|findings) ({RESEARCH_VERBS})s\b",
     r"\1 \2 \3", "复数主语 results 或 findings 需要复数谓语。"),
    (r"^(This|That) (results|findings) (show|suggest|demonstrate|indicate|confirm)\b",
     r"These \2 \3", "复数名词前需使用复数指示词。"),
    (rf"^(These|Those|Both) ({NOUNS}) (is|was|has)\b",
     lambda match: f"{match[1]} {match[2]} " + {"is": "are", "was": "were", "has": "have"}[match[3].lower()],
     "复数主语与谓语不一致。"),
    (r"^(Each|Every) (participant|patient|sample|group|dataset|model|study) (were|are|have)\b",
     lambda match: f"{match[1]} {match[2]} " + {"were": "was", "are": "is", "have": "has"}[match[3].lower()],
     "Each 或 Every 引导的单数主语需要单数谓语。"),
    (rf"\b(There) (is|was) ((?:[2-9]\d*|1\d+|several|many|multiple|two|three) (?:{NOUNS}))\b",
     lambda match: f"{match[1]} " + {"is": "are", "was": "were"}[match[2].lower()] + f" {match[3]}",
     "there be 结构后面是复数名词，be 动词需相应变化。"),
    (rf"\b(can|could|may|might|must|should|will|would) ({RESEARCH_VERBS})s\b",
     r"\1 \2", "情态动词后接动词原形。"),
    (r"\b(a) (effect|outcome|association|increase|analysis|experiment|estimate|observation|approach|intervention)\b",
     r"an \2", "元音音素开头的词前使用 an。"),
    (r"\b(an) (method|model|sample|participant|result|procedure|group|dataset|study)\b",
     r"a \2", "辅音音素开头的词前使用 a。"),
    (r"\b(consists?|consisted|consisting) (in) (\d+\s+(?:participants|patients|samples|groups))\b",
     r"\1 of \3", "列举组成部分时用 consist of。"),
    (r"\b(disccuss(?:es|ed|ing)?)\b",
     lambda match: match[1].replace("cc", "c"), "discuss 的拼写有误。"),
    (r"\b(the|of|and|in|to|for) \1\b",
     r"\1", "相邻的功能词重复，请核对是否应删去一个。"),
]
RULES = [
    (re.compile(pattern, re.IGNORECASE), replacement, reason)
    for pattern, replacement, reason in RULES + ADDITIONAL_GRAMMAR_RULES
]
SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+(?=[A-Z]|\[|\()")
TOTAL = re.compile(
    r"\b(?:the\s+)?(?:final|total|overall|analytic|analytical)\s+sample\s+"
    r"(?:size\s+)?(?:was|is|included|comprised|consisted of|contained|of|:|=)\s*"
    r"(\d[\d,]*)\s*(participants|patients|subjects|individuals)\b",
    re.IGNORECASE,
)
OBSERVATIONAL = re.compile(
    r"\b(?:(?:this|our|the) (?:study|analysis) (?:was|is) (?:an? )?"
    r"(?:observational|cross-sectional|retrospective)(?: study| analysis)?|"
    r"(?:we|this study) (?:used|conducted) an? (?:observational|cross-sectional|retrospective) "
    r"(?:design|study|analysis))\b", re.IGNORECASE,
)
CAUSAL = re.compile(
    r"\b(?:our|these|the) (?:results|findings) (?:directly |clearly )?"
    r"(?:prove|confirm|demonstrate|establish) that.{1,110}\b(?:causes?|caused|directly leads? to)\b",
    re.IGNORECASE,
)
QUALIFIED = re.compile(r"\b(?:does not|did not|cannot|can not|never|not|may|might|could|whether|hypothesi[sz]e)\b", re.IGNORECASE)


def sentences(text):
    return SENTENCE_BREAK.split(text)


def grammar_findings(paragraph):
    for sentence in sentences(paragraph["text"]):
        for pattern, replacement, reason in RULES:
            for match in pattern.finditer(sentence):
                revised = replacement(match) if callable(replacement) else match.expand(replacement)
                if match[0][0].isupper():
                    revised = revised[0].upper() + revised[1:]
                if revised != match[0]:
                    quote = sentence
                    if len(quote) > 750:
                        quote = match[0]
                        suggestion = revised
                    else:
                        suggestion = quote[:match.start()] + revised + quote[match.end():]
                    yield finding("grammar", "medium", reason, suggestion, [evidence(paragraph["id"], quote)])


def language_findings(paragraph):
    yield from grammar_findings(paragraph)
    yield from expression_findings(paragraph, sentences(paragraph["text"]))


def logic_findings(paragraphs):
    totals = []
    observational = None
    causal = []
    for paragraph in paragraphs:
        section = paragraph["section"].casefold()
        for sentence in sentences(paragraph["text"]):
            for match in TOTAL.finditer(sentence):
                totals.append((int(match[1].replace(",", "")), match[2].casefold(), evidence(paragraph["id"], match[0])))
            match = OBSERVATIONAL.search(sentence)
            if observational is None and match and not QUALIFIED.search(sentence[:match.end()]):
                observational = evidence(paragraph["id"], match[0])
            if any(word in section for word in ("result", "finding", "discussion", "conclu", "abstract")):
                match = CAUSAL.search(sentence)
                if match and not QUALIFIED.search(sentence):
                    causal.append(evidence(paragraph["id"], sentence if len(sentence) <= 750 else match[0]))

    first_by_unit = {}
    reported = set()
    for count, unit, ref in totals:
        original_count, original_ref = first_by_unit.setdefault(unit, (count, ref))
        if count == original_count or (unit, count) in reported:
            continue
        reported.add((unit, count))
        yield finding(
            "logic", "high", f"两处均描述总样本或最终样本，人数分别为 {original_count:,} 和 {count:,}。",
            "核对两处是否指同一分析样本。若筛选、缺失值处理或分析人群不同，请在对应段落写明口径及人数变化。",
            [original_ref, ref], verify=True,
        )

    if observational:
        for ref in causal:
            yield finding(
                "logic", "high", "文中将研究描述为观察性设计，随后以确定措辞声称研究结果证实了因果关系。",
                "请核对是否有足以支持因果推断的设计、假设和分析。若证据仅支持关联，建议将因果表述改为关联，并说明限制。",
                [observational, ref], verify=True,
            )


def review(paragraphs, progress):
    items = []
    for index, paragraph in enumerate(paragraphs, 1):
        items.extend(language_findings(paragraph))
        if index == 1 or index % 100 == 0:
            progress(f"正在检查语法 · {index}/{len(paragraphs)} 段")
    progress("正在对照样本数量和因果表述")
    items.extend(logic_findings(paragraphs))
    return items
