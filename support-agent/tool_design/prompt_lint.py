"""Lesson 3.3: review a system prompt for keyword-sensitive instructions that can override tool descriptions.

This is a reviewing aid, not an enforcement mechanism: it flags sentences that pair an absolute
("always", "whenever", "every time", "first") with a word taken from a tool's name. A person decides
whether each flag is a real problem.

    python -m tool_design.prompt_lint
"""
import re

ABSOLUTES = re.compile(r"\b(always|whenever|every time|any time|must|first|immediately)\b", re.I)


def tool_keywords(tools):
    """lookup_order -> {'lookup', 'look up', 'order'}; get_customer -> {'customer'} (generic verbs dropped)."""
    generic = {"get", "set", "do", "run", "process", "the"}
    words = set()
    for t in tools:
        parts = [p for p in t["name"].lower().split("_") if p and p not in generic]
        words.update(parts)
        if "lookup" in parts:
            words.add("look up")
    return words


def lint(system_prompt, tools):
    """Return [(sentence, matched_keywords)] for sentences that make an absolute rule out of a tool word."""
    keys = tool_keywords(tools)
    flags = []
    for sentence in re.split(r"(?<=[.!?])\s+", system_prompt):
        if not ABSOLUTES.search(sentence):
            continue
        hits = sorted(k for k in keys if re.search(rf"\b{re.escape(k)}\b", sentence, re.I))
        if hits:
            flags.append((sentence.strip(), hits))
    return flags


if __name__ == "__main__":
    from .support_tools import SYSTEM_AFTER, SYSTEM_BEFORE, TOOLS
    for label, prompt in (("BEFORE", SYSTEM_BEFORE), ("AFTER", SYSTEM_AFTER)):
        found = lint(prompt, TOOLS)
        print(f"{label}: {len(found)} flagged sentence(s)")
        for sentence, hits in found:
            print(f"  - {sentence!r}  <- {', '.join(hits)}")
