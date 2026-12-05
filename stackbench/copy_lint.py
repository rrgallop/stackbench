from __future__ import annotations

import re

BANNED_PHRASES: tuple[str, ...] = (
    "in today's market",
    "in today's fast-paced",
    "ever-changing",
    "ever-evolving",
    "navigate the complexities",
    "look no further",
    "rest assured",
    "seamless",
    "seamlessly",
    "elevate",
    "unlock",
    "unlocking",
    "delve",
    "dive in",
    "dive into",
    "deep dive",
    "game-changer",
    "game changer",
    "trusted partner",
    "it's worth noting",
    "at the end of the day",
    "the bottom line is",
    "here's the thing",
    "the truth is",
    "let's be honest",
    "peace of mind",
    "every step of the way",
    "stress-free",
    "hassle-free",
    "world-class",
    "cutting-edge",
    "state-of-the-art",
    "second to none",
    "a testament to",
    "rich tapestry",
)

_FACTUAL_NOT_WHITELIST: tuple[str, ...] = (
    "not counting",
    "not including",
    "not counted",
    "not included",
    "not yet",
    "not all",
    "not every",
    "not always",
    "not only",
)

_CONTRAST_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(?:is|are|was|were|it's|that's|this is)\b[^.?!;]{1,80},\s+not\s+[a-z]+", re.IGNORECASE),
    re.compile(r"\bit's\s+not\b[^.?!;]{1,60},\s+it's\b", re.IGNORECASE),
    re.compile(r"\bthis\s+isn't\b[^.?!;]{1,60}[;,]\s+it's\b", re.IGNORECASE),
    re.compile(r"\bisn't\s+just\b[^.?!;]{1,60}[;,]\s+it's\b", re.IGNORECASE),
    re.compile(r"\bnot\s+just\b[^.?!;]{1,60},\s+but\s+(?:also\s+)?", re.IGNORECASE),
    re.compile(r"\bnot\s+only\b[^.?!;]{1,60},\s+but\b", re.IGNORECASE),
    re.compile(r"\bmore\s+than\s+(?:just\s+)?(?:a|an)\s+[a-z]+", re.IGNORECASE),
    re.compile(r"^\s*[^.?!]{2,50},\s+not\s+[a-z]+\s*[.!?]?\s*$", re.IGNORECASE),
    re.compile(r"^\s*not\s+(?:a|an|the|just)\s+", re.IGNORECASE),
)
_MID_NOT_RE = re.compile(r",\s+(not\s+(?:[a-z]+\s+){0,3}[a-z]+)\s*,", re.IGNORECASE)


def lint_plain_copy(prose: str) -> list[dict[str, str]]:
    violations: list[dict[str, str]] = []
    if "\u2014" in prose or "&mdash;" in prose.lower():
        violations.append({"code": "forbidden_dash", "message": "Em-dash found in prose"})
    if " \u2013 " in prose:
        violations.append({"code": "forbidden_dash", "message": "Spaced en-dash found in prose"})

    for lineno, line in enumerate(prose.splitlines(), start=1):
        stripped = line.lstrip()
        body = re.sub(r"^-\s+", "", stripped)
        if re.search(r"\s--?\s+[A-Za-z]", body):
            violations.append(
                {"code": "forbidden_dash", "message": f"Spaced prose hyphen on line {lineno}"}
            )

    low_all = prose.lower().replace("\u2019", "'")
    for phrase in BANNED_PHRASES:
        if phrase in low_all:
            violations.append({"code": "banned_phrase", "message": f"Banned phrase: {phrase}"})

    sentences = re.split(r"(?<=[.!?])\s+|\n+", prose)
    for sent in sentences:
        s = sent.strip().replace("\u2019", "'")
        if not s:
            continue
        for pat in _CONTRAST_PATTERNS:
            if pat.search(s):
                violations.append(
                    {"code": "forbidden_contrast", "message": f"Contrast template matched: {s[:80]}"}
                )
                break
        for m in _MID_NOT_RE.finditer(s):
            frag = m.group(1).lower()
            if not any(frag.startswith(w) for w in _FACTUAL_NOT_WHITELIST):
                violations.append(
                    {"code": "forbidden_contrast", "message": f"Mid-sentence contrast matched: {frag}"}
                )

    return violations
