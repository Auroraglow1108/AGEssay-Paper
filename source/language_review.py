"""Conservative academic grammar rules and meaning-preserving expression edits."""
from collections import Counter
import re

from findings import evidence, finding

PLURAL = r"(?:samples|models|measurements|results|observations|experiments|variables|datasets|participants|values|conditions|methods|devices|sensors|parameters|trials|estimates|groups|tests|analyses|specimens|replicates)"
SINGULAR = r"(?:sample|model|experiment|variable|method|device|sensor|parameter|measurement|trial|estimate|group|test)"
PAST_BASE = {
    "measured": "measure", "recorded": "record", "collected": "collect", "showed": "show",
    "increased": "increase", "decreased": "decrease", "observed": "observe", "found": "find",
    "used": "use", "detected": "detect", "included": "include", "affected": "affect",
    "changed": "change", "produced": "produce", "compared": "compare", "occurred": "occur",
    "improved": "improve", "performed": "perform", "analyzed": "analyze", "analysed": "analyse",
}
PARTICIPLES = {"went": "gone", "took": "taken", "wrote": "written", "began": "begun", "ran": "run", "chose": "chosen"}
SINGULAR_VERBS = {"are": "is", "were": "was", "have": "has"}
PLURAL_VERBS = {"is": "are", "was": "were", "has": "have"}
PRESENT_FORMS = {
    "show": "shows", "suggest": "suggests", "indicate": "indicates", "predict": "predicts",
    "provide": "provides", "reveal": "reveals", "explain": "explains", "demonstrate": "demonstrates",
    "require": "requires", "report": "reports", "appear": "appears", "represent": "represents",
    "identify": "identifies", "vary": "varies", "apply": "applies", "affect": "affects",
}
PRESENT_BASES = {value: key for key, value in PRESENT_FORMS.items()}
MEASURED = r"(?:measured|recorded|collected|stored|prepared|heated|tested|calibrated|estimated|calculated|determined|analyzed|analysed|obtained|selected|used|evaluated|compared|observed)"
BASE_PASSIVE = {
    "measure": "measured", "record": "recorded", "collect": "collected", "store": "stored",
    "compare": "compared", "observe": "observed", "obtain": "obtained", "determine": "determined",
    "analyze": "analyzed", "analyse": "analysed", "calculate": "calculated", "perform": "performed",
}

ADDITIONAL_GRAMMAR_RULES = [
    (rf"^((?:the|this|our|each) {SINGULAR}) ({'|'.join(PRESENT_FORMS)})\b",
     lambda m: f"{m[1]} {PRESENT_FORMS[m[2].lower()]}", "单数主语需要第三人称单数的现在时谓语。"),
    (rf"^((?:the|these|those|our) {PLURAL}) ({'|'.join(PRESENT_BASES)})\b",
     lambda m: f"{m[1]} {PRESENT_BASES[m[2].lower()]}", "复数主语使用无第三人称单数词尾的现在时谓语。"),
    (rf"^((?:the|this) (?:number|mean|average|range|effect|performance|accuracy|proportion) of (?:the |these |all )?{PLURAL}) (are|were|have)\b",
     lambda m: f"{m[1]} {SINGULAR_VERBS[m[2].lower()]}", "谓语与介词短语前的单数中心词一致。"),
    (rf"^((?:each|every one) of (?:the |these |those )?{PLURAL}) (are|were|have)\b",
     lambda m: f"{m[1]} {SINGULAR_VERBS[m[2].lower()]}", "each 或 every one 作主语时使用单数谓语。"),
    (rf"^((?:the|these|those|our) {PLURAL} (?:of|from|in|under) (?:the |this |that )?{SINGULAR}) (is|was|has)\b",
     lambda m: f"{m[1]} {PLURAL_VERBS[m[2].lower()]}", "修饰语里的单数名词不决定谓语，主语的中心词为复数。"),
    (rf"^((?:a number of|several|both of the) {PLURAL}) (is|was|has)\b",
     lambda m: f"{m[1]} {PLURAL_VERBS[m[2].lower()]}", "这个短语指多个对象，需要复数谓语。"),
    (rf"^((?:this|that|the) {SINGULAR}) (are|were|have)\b",
     lambda m: f"{m[1]} {SINGULAR_VERBS[m[2].lower()]}", "单数主语与谓语的数不一致。"),
    (rf"^((?:the|these|those|our) {PLURAL}) (is|was|has)\b",
     lambda m: f"{m[1]} {PLURAL_VERBS[m[2].lower()]}", "复数主语与谓语的数不一致。"),
    (rf"\b((?:these|those) (?:new |additional )?)({SINGULAR})(?= (?:were|are|have)\b)",
     lambda m: m[1] + m[2] + "s", "复数指示词和谓语要求名词使用复数。"),
    (rf"^((?:the|these|those|our) {PLURAL} (?:that|which)) (is|was|has)\b",
     lambda m: f"{m[1]} {PLURAL_VERBS[m[2].lower()]}", "作主语的关系代词指代复数名词，定语从句的谓语应为复数。"),
    (rf"\b((?:did|does|do)(?: not)?|can|could|may|might|must|should|will|would) ({'|'.join(PAST_BASE)})\b",
     lambda m: f"{m[1]} {PAST_BASE[m[2].lower()]}", "助动词 do 或情态动词后需要动词原形。"),
    (rf"\b((?:has|have|had)(?: not)?) ({'|'.join(PARTICIPLES)})\b",
     lambda m: f"{m[1]} {PARTICIPLES[m[2].lower()]}", "完成时需要过去分词。"),
    (rf"\b((?:was|were|is|are|been)(?: not)?) ({'|'.join(BASE_PASSIVE)})(?= (?:by|with|using|under|at|before|after|from|in)\b)",
     lambda m: f"{m[1]} {BASE_PASSIVE[m[2].lower()]}", "这里是被动结构，be 后应接过去分词。"),
    (r"\b((?:was|were|is|are|been)(?: not)?) (took|wrote|chose)(?= (?:by|from|in|as|before|after)\b)",
     lambda m: f"{m[1]} {PARTICIPLES[m[2].lower()]}", "这里是被动结构，应使用该动词的不规则过去分词。"),
    (r"\b(can|could|may|might|must|should|will|would) to (be|have|occur|increase|decrease|show|affect)\b",
     r"\1 \2", "情态动词后接不带 to 的动词原形。"),
    (r"\b(the) (equipment|information|evidence) (are|were|have)\b",
     lambda m: f"{m[1]} {m[2]} {SINGULAR_VERBS[m[3].lower()]}", "此处不可数名词按单数处理。"),
    (r"\b(several|these|those) (equipments|informations)\b",
     lambda m: f"{m[1]} pieces of {m[2][:-1]}", "不可数名词可借助 pieces of 表示多个单位。"),
    (r"\b(an?) (hour|honest)(?= |[.,;:!?]|$)",
     r"an \2", "hour 和 honest 以元音音素开头。"),
    (r"\ban (university|uniform|user)(?= |[.,;:!?]|$)",
     r"a \1", "这些词以辅音音素 /j/ 开头。"),
    (r"\ba (MRI|X-ray|XRD|FTIR|NMR)(?= |[.,;:!?]|$)",
     r"an \1", "按逐字母或 X-ray 的读法，这个缩写以元音音素开头。"),
    (r"\bmore (higher|lower|stronger|weaker|better|worse|larger|smaller|greater|faster|slower)\b",
     r"\1", "已经使用比较级，删去重复的 more。"),
    (r"\b(between [+-]?\d+(?:\.\d+)?) to ([+-]?\d+(?:\.\d+)?)(?![\d.])",
     r"\1 and \2", "between 表示范围时使用 between A and B。"),
    (r"\b(an? \d+) (minute|hour|day|week|month)s ((?:period|interval|duration|trial|session)s?)\b",
     r"\1-\2 \3", "数量短语作前置定语时，用连字符和单数计量名词。"),
    (r"\b(we|they) (discuss|discussed) about (the|a|our|these|their)\b",
     r"\1 \2 \3", "此处 discuss 直接接讨论的对象。"),
    (r"\b(depend|depends|depended|depending) of (the|a|these|their|our|whether)\b",
     r"\1 on \2", "表示依赖条件时使用 depend on。"),
    (r"\b(based) in ((?:the|these|our) (?:data|results|observations|measurements|findings))\b",
     r"\1 on \2", "以数据或结果为依据时用 based on。"),
    (r"\b(according) with (?:the )?(previous studies|prior research)\b",
     r"\1 to \2", "引述已有研究时使用 according to。"),
    (rf"\b((?:the|this|our) {SINGULAR}), that(?= (?:was|were|is|are|has|had)\b[^.!?]{{1,150}},)",
     r"\1, which", "逗号隔开的非限制性定语从句可以用 which 指代事物。"),
    (r"^Is (clear|likely|possible|important|unclear|necessary)(?= that\b[^!?]*\.$)",
     r"It is \1", "这个陈述句缺少形式主语 it，真正的主语是后面的 that 从句。"),
]

POSTMODIFIER = re.compile(
    rf"\b((?:the|these|those) {PLURAL}) (?:that|which) (?:was|were) ({MEASURED})"
    r"(?= (?:at|in|under|from|using|with|before|after|during)\b)",
    re.IGNORECASE,
)
NON_DEFINING = re.compile(
    r"\b(We used an? ((?:[A-Za-z][\w-]* ){0,3}(sensor|spectrometer|microscope|detector|camera|thermometer)))"
    r"\. This \3 ((?:was (?:calibrated|positioned|mounted|installed)|had a resolution of|has a resolution of)"
    r"(?: [^.!?]{1,140})?)\.",
    re.IGNORECASE,
)
ANTICIPATORY = re.compile(
    r"^(That|Whether) (.{8,190}) (is|was) "
    r"(noteworthy|surprising|important|possible|likely|unlikely|unclear|unknown|uncertain)\.$",
    re.IGNORECASE,
)
NUMBER = re.compile(r"[+−-]?\d+(?:[.,]\d+)*")
PROTECTED = re.compile(
    r"\[[\d\s,;–-]+\]|\b[A-Z]{2,}[A-Z0-9₀-₉-]*\b|"
    r"(?<=\d)\s*(?:%|‰|°\s*[CF]|[µμ]m|nm|mm|cm|km|kPa|MPa|mL|mg|kg|Hz|g/L|mol/L)(?!\w)"
)
CLAIM = re.compile(
    r"\b(?:not|no|never|without|only|unless|except|all|each|both|some|none|can|may|might|could|must|should|would|cannot|at least|at most|up to|"
    r"possibly|probably|likely|unlikely|potentially|significantly|statistically|caus\w*|because|therefore|"
    r"correlat\w*|associat\w*|depend\w*|suggest\w*|prov(?:e|es|ed|ing)|demonstrat\w*|confirm\w*|"
    r"measur\w*|estimat\w*|predict\w*|observ\w*|simulat\w*|randomi[sz]\w*|adjust\w*|"
    r"increas\w*|decreas\w*|reduc\w*|improv\w*|suppress\w*|inhibit\w*|"
    r"positive|negative|higher|lower|baseline|control group|placebo)\b",
    re.IGNORECASE,
)
SCOPE = re.compile(r"\b(?:only|solely|exclusively|except|unless|without|not|never|no)\b(?:\s+\w+){0,2}", re.IGNORECASE)
CLAIM_STEM = re.compile(
    r"^(caus|correlat|associat|depend|suggest|prov|demonstrat|confirm|"
    r"measur|estimat|predict|observ|simulat|randomi[sz]|adjust|"
    r"increas|decreas|reduc|improv|suppress|inhibit)[a-z]*$"
)


def claim_terms(text):
    terms = []
    for token in CLAIM.findall(text):
        token = token.casefold()
        match = CLAIM_STEM.fullmatch(token)
        terms.append(match[1] if match else token)
    return Counter(terms)


def preserves_claim(original, replacement, *, style=False):
    return (
        NUMBER.findall(original) == NUMBER.findall(replacement)
        and Counter(re.sub(r"\s+", "", item) for item in PROTECTED.findall(original))
        == Counter(re.sub(r"\s+", "", item) for item in PROTECTED.findall(replacement))
        and claim_terms(original) == claim_terms(replacement)
        and (not style or SCOPE.findall(original.casefold()) == SCOPE.findall(replacement.casefold()))
    )


def expression_findings(paragraph, sentences):
    pid, text = paragraph["id"], paragraph["text"]
    for match in NON_DEFINING.finditer(text):
        yield finding("style", "low", "将同一仪器的补充信息写入非限制性定语从句，仪器的指代和测量条件保持一致。",
                      f"{match[1]}, which {match[4]}.", [evidence(pid, match[0])], pattern="non_defining")
    for sentence in sentences:
        match = POSTMODIFIER.search(sentence)
        if match and len(sentence) <= 750:
            replacement = sentence[:match.start()] + f"{match[1]} {match[2]}" + sentence[match.end():]
            yield finding("style", "low", "保留相同的限定范围，用后置分词短语简洁说明样本、数据或实验条件。",
                          replacement, [evidence(pid, sentence)], pattern="postmodifier")
        match = ANTICIPATORY.fullmatch(sentence)
        if match:
            connector = match[1].lower()
            adjective = match[4].lower()
            if (connector == "whether") != (adjective in {"unclear", "unknown", "uncertain"}):
                continue
            yield finding("style", "low", "用 it 作形式主语，将较长的从句放在评价词之后，原有确定程度保持一致。",
                          f"It {match[3].lower()} {adjective} {connector} {match[2]}.",
                          [evidence(pid, sentence)], pattern="anticipatory_it")
