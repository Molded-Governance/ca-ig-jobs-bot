"""Data models and compensation parsing utilities."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class JobPosting:
    """Normalized job posting from GovernmentJobs.com or LinkedIn."""

    source: str  # "governmentjobs" | "linkedin"
    external_id: str
    title: str
    organization: str
    location_raw: str
    region: str  # Bay Area | Sacramento | Los Angeles | San Diego | Inland Empire | Northern California | Statewide / Remote CA
    url: str
    compensation_raw: str = ""
    compensation_display: str = "Not disclosed"
    salary_min_annual: Optional[int] = None
    salary_max_annual: Optional[int] = None
    topics: list[str] = field(default_factory=list)
    job_type: str = ""
    posted_date: str = ""
    closing_date: str = ""
    description_snippet: str = ""
    relevance_score: int = 0


_MONEY_RANGE_RE = re.compile(
    r"\$\s*([0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.([0-9]{1,2}))?\s*(?:k|K)?"
    r"(?:\s*(?:-|–|—|to)\s*\$?\s*([0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.([0-9]{1,2}))?\s*(?:k|K)?)?"
    r"(?:\s*(?:/\s*)?(year|yr|annually|annual|per\s+year|month|mo|monthly|per\s+month|hour|hr|hourly|per\s+hour|biweekly|annually))?",
    re.IGNORECASE,
)


def _to_float(num_str: str, dec_str: Optional[str], has_k: bool) -> float:
    val = float(num_str.replace(",", "") + (f".{dec_str}" if dec_str else ""))
    if has_k and val < 1000:
        val *= 1000.0
    return val


def _annualize(value: float, period: str) -> int:
    p = (period or "").lower().strip()
    if any(tok in p for tok in ("hour", "hr")):
        return int(round(value * 2080))
    if any(tok in p for tok in ("month", "mo")):
        return int(round(value * 12))
    if "biweekly" in p:
        return int(round(value * 26))
    # Heuristic if no unit provided
    if value < 250:
        return int(round(value * 2080))
    if value < 20000:
        return int(round(value * 12))
    return int(round(value))


def _format_currency(amount: float, decimals: bool = False) -> str:
    if decimals:
        return f"${amount:,.2f}"
    return f"${int(round(amount)):,}"


def parse_compensation(text: str) -> tuple[str, Optional[int], Optional[int]]:
    """Parse a raw salary string into (display_str, min_annual, max_annual).

    Handles formats from both GovernmentJobs.com and LinkedIn, e.g.:
    - "$90,492.00 - $121,308.00 Annually"
    - "$240,000.00/yr - $250,000.00/yr"
    - "$45.50 - $58.25 Hourly"
    - "$7,541 - $10,109 Monthly"
    - "$160K - $210K"
    """
    if not text:
        return ("Not disclosed", None, None)

    cleaned = re.sub(r"\s+", " ", text).strip()
    # Normalize LinkedIn "$240,000.00/yr - $250,000.00/yr" -> capture period cleanly
    li_dual = re.search(
        r"\$([0-9,]+(?:\.[0-9]+)?)\s*/\s*(yr|hr|mo)\s*(?:-|–|—|to)\s*\$([0-9,]+(?:\.[0-9]+)?)\s*/\s*(yr|hr|mo)",
        cleaned,
        re.IGNORECASE,
    )
    if li_dual:
        lo = float(li_dual.group(1).replace(",", ""))
        hi = float(li_dual.group(3).replace(",", ""))
        unit = li_dual.group(2).lower()
        lo_ann = _annualize(lo, unit)
        hi_ann = _annualize(hi, unit)
        if unit == "hr":
            disp = f"{_format_currency(lo, True)} – {_format_currency(hi, True)} / hr"
        elif unit == "mo":
            disp = f"{_format_currency(lo)} – {_format_currency(hi)} / mo"
        else:
            disp = f"{_format_currency(lo)} – {_format_currency(hi)} / yr"
        return (disp, min(lo_ann, hi_ann), max(lo_ann, hi_ann))

    # Search for plausible salary matches (ignore tiny values like $5 or $100 stipends)
    best: Optional[tuple[str, int, int]] = None
    for m in _MONEY_RANGE_RE.finditer(cleaned):
        raw_match = m.group(0)
        lo_str, lo_dec = m.group(1), m.group(2)
        hi_str, hi_dec = m.group(3), m.group(4)
        period = m.group(5) or ""

        has_k_lo = bool(re.search(r"[0-9]k\b", raw_match.split("-")[0], re.I))
        has_k_hi = bool(hi_str and re.search(r"[0-9]k\b", raw_match, re.I))

        lo_val = _to_float(lo_str, lo_dec, has_k_lo)
        hi_val = _to_float(hi_str, hi_dec, has_k_hi) if hi_str else lo_val

        # Infer period from surrounding context if missing
        if not period:
            ctx = cleaned[max(0, m.start() - 30) : min(len(cleaned), m.end() + 40)].lower()
            if re.search(r"(?:/\s*hr\b|\bhourly\b|\bper\s+hour\b|\ban\s+hour\b)", ctx):
                period = "hourly"
            elif re.search(r"(?:/\s*mo\b|\bmonthly\b|\bper\s+month\b|\ba\s+month\b)", ctx):
                period = "monthly"
            elif re.search(r"\bbi[\-\s]?weekly\b", ctx):
                period = "biweekly"
            elif re.search(r"(?:/\s*yr\b|\bannually\b|\bannual\b|\bper\s+year\b|\bsalary\b|\bbase\s+pay\b|\bcompensation\b)", ctx):
                period = "annually"
            elif 15 <= lo_val <= 250 and 15 <= hi_val <= 300:
                period = "hourly"
            elif 2500 <= lo_val <= 20000 and 2500 <= hi_val <= 25000:
                period = "monthly"

        # Sanity check plausible wage ranges
        p_low = period.lower()
        is_hourly = any(t in p_low for t in ("hour", "hr"))
        is_monthly = any(t in p_low for t in ("month", "mo"))
        is_biweekly = "biweekly" in p_low or "bi-weekly" in p_low

        if is_hourly:
            if not (15 <= lo_val <= 300 and 15 <= hi_val <= 350):
                continue
        elif is_biweekly:
            if not (1000 <= lo_val <= 25000 and 1000 <= hi_val <= 30000):
                continue
        elif is_monthly:
            if not (2200 <= lo_val <= 45000 and 2200 <= hi_val <= 55000):
                continue
        else:
            if not (25000 <= lo_val <= 750000 and 25000 <= hi_val <= 900000):
                continue

        if hi_val < lo_val:
            lo_val, hi_val = hi_val, lo_val

        lo_ann = _annualize(lo_val, period)
        hi_ann = _annualize(hi_val, period)

        if is_hourly:
            if hi_str and hi_val != lo_val:
                disp = f"{_format_currency(lo_val, True)} – {_format_currency(hi_val, True)} / hr"
            else:
                disp = f"{_format_currency(lo_val, True)} / hr"
        elif is_biweekly:
            if hi_str and hi_val != lo_val:
                disp = f"{_format_currency(lo_val)} – {_format_currency(hi_val)} / biweekly"
            else:
                disp = f"{_format_currency(lo_val)} / biweekly"
        elif is_monthly:
            if hi_str and hi_val != lo_val:
                disp = f"{_format_currency(lo_val)} – {_format_currency(hi_val)} / mo"
            else:
                disp = f"{_format_currency(lo_val)} / mo"
        else:
            if hi_str and hi_val != lo_val:
                disp = f"{_format_currency(lo_val)} – {_format_currency(hi_val)} / yr"
            else:
                disp = f"{_format_currency(lo_val)} / yr"

        # Prefer ranges over single numbers
        if best is None or (hi_str is not None and "–" not in best[0]):
            best = (disp, lo_ann, hi_ann)
            if hi_str is not None:
                break

    if best:
        return best
    return ("Not disclosed", None, None)


def extract_compensation_from_description(description: str) -> tuple[str, Optional[int], Optional[int]]:
    """Extract California pay-transparency salary ranges embedded in job descriptions."""
    if not description:
        return ("Not disclosed", None, None)

    # First prioritize sentences mentioning salary / pay / compensation / range
    sentences = re.split(r"(?<=[.!?])\s+|\n+", description)
    comp_keywords = ("salary", "compensation", "pay range", "base pay", "base range", "hourly", "annually", "usd", "california")
    prioritized = [s for s in sentences if "$" in s and any(k in s.lower() for k in comp_keywords)]
    fallback = [s for s in sentences if "$" in s]

    for block in (prioritized, fallback):
        for sentence in block:
            disp, lo, hi = parse_compensation(sentence)
            if lo is not None:
                return (disp, lo, hi)
    return ("Not disclosed", None, None)
