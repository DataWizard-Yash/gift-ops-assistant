"""Checks an answer against the tool results before the operator sees it.

Numbers, dates, times and IDs in the answer must appear in a tool result. Dates and IDs may also come from the
operator's own message ("there is no data for 1 December"). Plain numbers may not.
"""
import re
from typing import Any

from .data import dataset

MONTHS = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}
MON = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"
ORD = r"(?:st|nd|rd|th)?"
ISO = re.compile(r"\b(\d{4})-(\d\d)-(\d\d)(?:[T ](?=\d\d:))?")
RANGE = re.compile(rf"\b(\d{{1,2}}){ORD}\s*(?:-|–|to|and|through)\s*(\d{{1,2}}){ORD}\s+{MON}\b\.?(?:,?\s+(\d{{4}}))?", re.I)
MON_RANGE = re.compile(rf"\b{MON}\.?\s+(\d{{1,2}}){ORD}\s*(?:-|–|to|and|through)\s*(\d{{1,2}}){ORD}\b(?!:)(?:,?\s+(\d{{4}}))?", re.I)
DAY_MONTH = re.compile(rf"\b(\d{{1,2}}){ORD}\s+(?:of\s+)?{MON}\b\.?(?:,?\s+(\d{{4}}))?", re.I)
MONTH_DAY = re.compile(rf"\b{MON}\.?\s+(\d{{1,2}}){ORD}\b(?:,?\s+(\d{{4}}))?", re.I)
CLOCK = re.compile(r"\b(\d{1,2})(?::(\d\d))?(?::\d\d)?\s*([ap])\.?m\b\.?|\b(\d{1,2}):(\d\d)(?::\d\d)?", re.I)
IDENT = re.compile(r"\b(?=[\w.-]*\d)[A-Za-z][\w-]*(?:\.\d+)?")
NUMBER = re.compile(r"\d+(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?")
NAMES = re.compile(r"\b(?:tower|data cent(?:re|er)) \d+\b", re.I)


def parse(text: str) -> dict:
    """Splits text into dates, times, IDs and plain numbers, removing each kind as it is found."""
    found: dict[str, Any] = {"dates": set(), "times": set(), "ids": set(), "numbers": []}

    def take(pattern, handler):
        nonlocal text
        def sub(m):
            handler(m)
            return " "
        text = pattern.sub(sub, text)

    def add_date(year, month, day):
        found["dates"].add((int(year or 2026), MONTHS.get(str(month).lower()[:3]) or int(month), int(day)))

    def add_clock(m):
        if m[3]:
            found["times"].add((int(m[1]) % 12 + (12 if m[3].lower() == "p" else 0), int(m[2] or 0)))
        else:
            found["times"].add((int(m[4]), int(m[5])))

    text = re.sub(r"(?m)^\s*\d+[.)]\s+", " ", text)  # list markers
    take(ISO, lambda m: add_date(m[1], m[2], m[3]))
    take(RANGE, lambda m: (add_date(m[4], m[3], m[1]), add_date(m[4], m[3], m[2])))
    take(MON_RANGE, lambda m: (add_date(m[4], m[1], m[2]), add_date(m[4], m[1], m[3])))
    take(DAY_MONTH, lambda m: add_date(m[3], m[2], m[1]))
    take(MONTH_DAY, lambda m: add_date(m[3], m[1], m[2]))
    take(CLOCK, add_clock)
    take(NAMES, lambda m: found["ids"].add(m[0].lower().replace("center", "centre")))
    take(IDENT, lambda m: found["ids"].add(m[0].lower().rstrip(".-")))
    take(NUMBER, lambda m: found["numbers"].append(m[0].replace(",", "")))
    return found


def _known(number: str, sources: list[str]) -> bool:
    """True if a source value equals the number, or rounds to it at the precision the answer used."""
    decimals = len(number.partition(".")[2])
    return any(abs(round(float(s), decimals) - float(number)) < 1e-9 or abs(float(s) - float(number)) < 1e-9 for s in sources)


def unsupported(answer: str, evidence: str, message: str) -> list[str]:
    a, e, q = parse(answer), parse(evidence), parse(message)
    for b in dataset().buildings.values():  # "Tower 1" and "GIFT-T1" are the same building
        names = {b["building_id"].lower(), b["name"].lower()}
        if names & (e["ids"] | q["ids"]):
            e["ids"] |= names
    bad = [n for n in a["numbers"] if not _known(n, e["numbers"])]
    bad += [f"{y}-{m:02d}-{d:02d}" for y, m, d in a["dates"] - e["dates"] - q["dates"]]
    bad += [f"{h:02d}:{m:02d}" for h, m in a["times"] - e["times"]]
    bad += sorted(i for i in a["ids"] - e["ids"] - q["ids"] if i not in ("pm2.5", "m2"))
    return bad


HEDGE = re.compile(r"\b(no|not|never|cannot|should|needs?|must|can|could|would|will|if|unless|requires?|to be)\b|n't", re.I)
CREATED = re.compile(r"\b(raised|created|logged|opened|submitted|issued|filed)\b", re.I)
DELETED = re.compile(r"\b(deleted|removed|cleared|erased|cancelled)\b", re.I)


def false_action(answer: str, order_exists: bool) -> str | None:
    """Catches 'I have raised the work order' when no tool did it. Deleting is never possible."""
    for s in re.split(r"(?<=[.!?])\s+|\n", answer):
        if re.search(r"work orders?|\bWO-", s, re.I) and not HEDGE.search(s):
            if DELETED.search(s):
                return "No tool can delete or change work orders, so do not say it was done."
            if CREATED.search(s) and not order_exists:
                return "No work order has been created, so do not say it was."
    return None
