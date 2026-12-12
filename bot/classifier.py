"""Topic classification and relevance filtering for Records & Information Governance jobs."""

from __future__ import annotations

import re

TOPICS: list[str] = [
    "Information Governance",
    "Records Management",
    "Document Control",
    "Privacy",
    "AI Governance",
    "Data Governance",
    "Data Risk",
]

# Weighted keyword patterns per topic: (pattern, title_weight, body_weight)
TOPIC_RULES: dict[str, list[tuple[re.Pattern[str], int, int]]] = {
    "Information Governance": [
        (re.compile(r"\binformation\s+governance\b", re.I), 10, 5),
        (re.compile(r"\binfo(?:rmation)?\s+lifecycle\b", re.I), 8, 4),
        (re.compile(r"\be[\-\s]?discovery\b", re.I), 8, 4),
        (re.compile(r"\belectronic\s+discovery\b", re.I), 8, 4),
        (re.compile(r"\binformation\s+compliance\b", re.I), 7, 3),
        (re.compile(r"\binformation\s+management\b", re.I), 6, 3),
        (re.compile(r"\bdocument\s+governance\b", re.I), 8, 4),
        (re.compile(r"\blegal\s+hold\b", re.I), 6, 3),
        (re.compile(r"\bretention\s+(?:schedule|policy|policies|program)\b", re.I), 7, 4),
    ],
    "Records Management": [
        (re.compile(r"\brecords?\s+manage(?:r|ment)\b", re.I), 10, 5),
        (re.compile(r"\brecords?\s+(?:specialist|coordinator|analyst|technician|officer|supervisor|administrator|director|lead)\b", re.I), 9, 4),
        (re.compile(r"\bpublic\s+records?\b", re.I), 9, 4),
        (re.compile(r"\brecords?\s+(?:clerk|assistant|tech)\b", re.I), 7, 3),
        (re.compile(r"\b(?:deputy\s+)?city\s+clerk\b", re.I), 7, 3),
        (re.compile(r"\bboard\s+clerk\b", re.I), 6, 2),
        (re.compile(r"\barchivist\b|\barchives?\s+(?:manager|specialist|coordinator)\b", re.I), 8, 4),
        (re.compile(r"\b(?:foia|cpra|pra)\s+(?:analyst|coordinator|specialist|officer|requests?)\b", re.I), 8, 4),
        (re.compile(r"\bhealth\s+information\s+(?:management|technician|specialist)\b|\bmedical\s+records\b", re.I), 6, 3),
    ],
    "Document Control": [
        (re.compile(r"\bdocument\s+control(?:ler)?\b", re.I), 11, 5),
        (re.compile(r"\bdoc\s+control(?:ler)?\b", re.I), 10, 5),
        (re.compile(r"\bdocument\s+control\s+(?:specialist|coordinator|manager|technician|analyst|administrator|lead|supervisor|clerk|assistant)\b", re.I), 12, 6),
        (re.compile(r"\bcontrolled\s+documents?\b|\bdocument\s+management\s+(?:specialist|coordinator|administrator|system)\b", re.I), 8, 4),
        (re.compile(r"\b(?:edms|dms|qms)\s+(?:document|records|specialist|administrator)\b|\bdocument\s+management\b", re.I), 7, 3),
        (re.compile(r"\bdrawing\s+control\b|\bengineering\s+document\b|\bchange\s+control\s+(?:document|specialist|coordinator)\b", re.I), 7, 3),
    ],
    "Privacy": [
        (re.compile(r"\b(?:data\s+)?privacy\b", re.I), 10, 5),
        (re.compile(r"\bdata\s+protection\s+officer\b|\b\(?dpo\)?\b", re.I), 10, 4),
        (re.compile(r"\bccpa\b|\bcpra\b|\bgdpr\b", re.I), 8, 4),
        (re.compile(r"\bprivacy\s+(?:counsel|attorney|lawyer|engineer|architect|analyst|manager|director|officer|lead|program|specialist|compliance)\b", re.I), 10, 5),
        (re.compile(r"\bhipaa\s+privacy\b|\bprivacy\s+impact\b", re.I), 8, 4),
    ],
    "AI Governance": [
        (re.compile(r"\bai\s+governance\b|\bartificial\s+intelligence\s+governance\b", re.I), 12, 6),
        (re.compile(r"\bresponsible\s+ai\b|\btrustworthy\s+ai\b|\bai\s+ethics\b", re.I), 10, 5),
        (re.compile(r"\bai\s+risk\b|\bai\s+compliance\b|\bai\s+policy\b|\bai\s+safety\b|\bai\s+trust\b", re.I), 10, 5),
        (re.compile(r"\bmodel\s+(?:risk|governance)\b|\bml\s+governance\b|\bgen\s*ai\s+governance\b", re.I), 9, 4),
        (re.compile(r"\bai\s+assurance\b|\bai\s+audit\b", re.I), 8, 4),
    ],
    "Data Governance": [
        (re.compile(r"\bdata\s+governance\b", re.I), 10, 5),
        (re.compile(r"\bdata\s+steward(?:ship)?\b", re.I), 9, 4),
        (re.compile(r"\bchief\s+data\s+officer\b|\bdata\s+policy\b", re.I), 8, 4),
        (re.compile(r"\bmetadata\s+(?:management|governance|architect)\b|\bdata\s+catalog\b", re.I), 7, 3),
        (re.compile(r"\bmaster\s+data\s+management\b|\bmdm\s+(?:lead|manager|architect|governance)\b", re.I), 7, 3),
        (re.compile(r"\benterprise\s+data\s+(?:management|governance|strategy)\b", re.I), 8, 4),
        (re.compile(r"\bdata\s+quality\s+(?:governance|manager|lead)\b", re.I), 6, 3),
    ],
    "Data Risk": [
        (re.compile(r"\bdata\s+risk\b", re.I), 10, 5),
        (re.compile(r"\binformation\s+risk\b|\binfo\s+risk\b", re.I), 9, 4),
        (re.compile(r"\bdata\s+(?:security\s+)?compliance\b|\bdata\s+protection\b", re.I), 8, 4),
        (re.compile(r"\bcyber\s+risk\s+(?:&|and)\s+governance\b|\btechnology\s+risk\b|\btech\s+risk\b", re.I), 7, 3),
        (re.compile(r"\bgrc\b|\bgovernance,?\s+risk\s+(?:&|and)\s+compliance\b", re.I), 8, 4),
        (re.compile(r"\bthird[\-\s]party\s+(?:data\s+)?risk\b|\bdata\s+loss\s+prevention\b|\bdlp\b", re.I), 7, 3),
        (re.compile(r"\bsecurity\s+governance\b|\bprivacy\s+(?:&|and)\s+risk\b", re.I), 8, 4),
    ],
}

# Obviously irrelevant job title terms (e.g., featured unrelated ads on governmentjobs.com)
_EXCLUDE_TITLE_RE = re.compile(
    r"\b(?:police\s+officer|firefighter|paramedic|bus\s+driver|janitor|custodian|"
    r"mechanic|electrician|plumber|carpenter|gardener|groundskeeper|lifeguard|"
    r"truck\s+driver|equipment\s+operator|maintenance\s+worker|utility\s+worker|"
    r"civil\s+engineer|structural\s+engineer|traffic\s+engineer|building\s+inspector|"
    r"registered\s+nurse|staff\s+nurse|physician|dentist|pharmacist|veterinarian|"
    r"cook|food\s+service|warehouse\s+worker|crossing\s+guard|recreation\s+leader|"
    r"employee\s+relations|payroll\s+clerk|human\s+resources\s+technician)\b",
    re.I,
)


def classify_topics(
    title: str,
    description: str = "",
    department: str = "",
    query_hint: str = "",
) -> tuple[list[str], int]:
    """Classify a posting into matching governance topics and compute a relevance score.

    Returns (matched_topics, relevance_score).
    Jobs with relevance_score < 6 are filtered out as off-topic / promoted noise.
    """
    title_text = (title or "").strip()
    dept_text = (department or "").strip()
    body_text = (description or "").strip()

    # Check if title is clearly unrelated unless it also explicitly names a core IG term
    core_override = re.search(
        r"\b(?:privacy|governance|records?\s+manage|public\s+records|document\s+control|doc\s+control|data\s+risk|information\s+risk|archivist|e[\-\s]?discovery|grc)\b",
        title_text,
        re.I,
    )
    if _EXCLUDE_TITLE_RE.search(title_text) and not core_override:
        return ([], 0)

    topic_scores: dict[str, int] = {}
    title_hits = 0

    for topic, rules in TOPIC_RULES.items():
        score = 0
        for pat, t_weight, b_weight in rules:
            if pat.search(title_text):
                score += t_weight
                title_hits += 1
            elif dept_text and pat.search(dept_text):
                score += max(4, t_weight - 3)
            elif body_text and pat.search(body_text):
                score += b_weight
        if score > 0:
            topic_scores[topic] = score

    # Sort topics by strongest match first
    matched = [t for t, s in sorted(topic_scores.items(), key=lambda kv: -kv[1]) if s >= 4]
    total_score = sum(topic_scores.values())

    # Require either a title/department hit OR strong body evidence (>= 8 points)
    if title_hits == 0 and total_score < 8:
        return ([], 0)

    if not matched and total_score >= 6:
        top_topic = max(topic_scores.items(), key=lambda kv: kv[1])[0]
        matched = [top_topic]

    return (matched, total_score)
