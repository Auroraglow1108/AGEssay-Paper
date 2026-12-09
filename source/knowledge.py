"""Published reference PDFs and their compact editorial guidance."""
from functools import cache
import json

from project import RESOURCE

LIBRARY = RESOURCE / "assets" / "knowledge"
SKILL = RESOURCE / "assets" / "skills" / "scientific-english-review" / "SKILL.md"
WRITING_REFERENCES = LIBRARY / "writing-references.md"


@cache
def articles():
    with (LIBRARY / "library.json").open(encoding="utf-8") as stream:
        return json.load(stream)


@cache
def instructions():
    skill = SKILL.read_text(encoding="utf-8").split("---", 2)[2].strip()
    skill = skill.partition("\n\n## Grammar and recommended expressions")[0]
    patterns = "\n".join(f"- {item['pattern']}" for item in articles())
    return skill + "\n\nPublished examples distilled into editorial checks:\n" + patterns


@cache
def language_instructions():
    return SKILL.with_name("language.md").read_text(encoding="utf-8").strip()
