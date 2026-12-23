"""What never goes in your second brain: health, money, and anything secret. Arguments and drama are kept.

The brains are told this too, but this check is code, so nothing slips in because one of them forgot. When it isn't sure, it
leaves the fact out. School subjects are fine: "studied how vaccines work" is biology, "got a vaccine" is health.
"""
from __future__ import annotations

import re

from ..hands.safety import _SECRET, looks_secret

_ILLNESS = r"(?:sick|ill|flu|fever|covid|migraine|concussion|injur(?:y|ed)|sprain(?:ed)?|broken (?:arm|leg|wrist|ankle|bone)|asthma|allerg(?:y|ic|ies)|anxiety|depress(?:ed|ion)|adhd|autis(?:m|tic)|ocd|eating disorder|panic attacks?|insomnia|diabet(?:es|ic)|epilep(?:sy|tic)|cancer|surgery|period cramps|pregnan(?:t|cy)|std|self.?harm|suicid(?:e|al))"
_PERSON = r"(?:i|i'm|i've|my|me|you|you're|you've|your|we|he|she|they|his|her|their|user|user's|mom|dad|mother|father|brother|sister|grand\w+|aunt|uncle|cousin|friend|[A-Z][a-z]+(?:'s)?)"
_HEALTH = [re.compile(p) for p in (
    rf"(?i:\b{_PERSON})\b[^.;]{{0,45}}\b(?i:(?:has|have|had|got|gets|is|am|are|was|were|feels?|felt|been|being|caught|broke|sprained|recovering from|suffers? from|struggl\w+ with|diagnosed with)\b[^.;]{{0,22}}\b{_ILLNESS})\b",
    rf"^(?i:(?:has|have|had|got|is|was|feels?|felt|caught|broke|sprained)\b[^.;]{{0,22}}\b{_ILLNESS})\b",
    r"(?i)\b(?:my|his|her|their|your|the user's|mom's|dad's) (?:doctor|therapist|psychiatrist|psychologist|counselor's diagnosis|medication|meds|inhaler|prescription|diagnosis|symptoms?|blood (?:test|pressure|sugar)|weight|bmi|surgery|x-?ray|mri)\b",
    r"(?i)\b(?:diagnosed|prescribed|hospitali[sz]ed|in therapy|therapy (?:session|appointment)|takes? (?:medication|medicine|meds|pills)|doctor'?s? appointment|er visit|went to the (?:er|hospital|doctor)|dentist|orthodontist|braces (?:on|off))\b",
    rf"(?i)\b(?:my|his|her|their|your|mom's|dad's) (?:\w+ )?{_ILLNESS}\b", r"(?i)\b(?:my|his|her|their|your) (?:\w+ )?(?:pills?|medicine|shots?|vaccines?|vaccination)\b", r"(?i)\b(?:the|my|a) doctors? (?:say|says|said|told|thinks?|gave|wants?)\b",
    r"(?i)\b(?:has|have|had|goes to|go to|going to|went to|starts?|started|attends?|after|before) (?:[\w-]+ ){0,2}(?<!gene )(?<!cell )therapy\b(?! (?:dog|research|lab|intern|project))",
    r"(?i)\b(?:sees?|seeing|saw|visit(?:s|ed|ing)?) (?:an? |the |his |her |their |your |my )?(?:\w+ )?(?:therapist|doctor|psychiatrist|psychologist|dermatologist|pediatrician)\b")]
# Bare names have no sentence around them to go by: the title of an appointment, or the name of a file
_NAMES = (
    ("health", re.compile(r"\b(?:(?<!gene )(?<!cell )therapy(?! (?:dog|research|paper|essay|intern|shadow|project|lab|volunteer))|therapist|psychiatr\w+|psychologist|pediatrician|dermatologist|orthodont\w+|dentist|dental|optometrist|ophthalmologist|urgent care|"
                          r"check-?up|flu shot|booster shot|covid (?:test|shot|vaccine)|blood (?:work|draw)|(?:annual|yearly|sports?) physical|physical (?:form|exam)s?|eye (?:exam|doctor|appointment)|^doctor$|doctor'?s? (?:appointment|appt|visit|note|office)|(?:see|the|to) doctor$|"
                          r"dr\.? (?:\w+ )?(?:appointment|appt|visit)|mri|x-?ray (?:appointment|appt)|medications?|prescriptions?|inhaler|immuni[sz]ation (?:record|form|card)s?|vaccin\w+ (?:record|card|appointment|appt|form)s?|"
                          r"medical (?:form|record|history|release|bill|clearance|leave)s?|health (?:form|record|insurance|history|card)s?|insurance card|iep|504 plan)\b(?! (?:intern|shadow|volunteer|research)\w*)", re.I)),
    ("money", re.compile(r"\b(?:(?:bank|credit card|account|brokerage) statements?|tax(?:es)? (?:return|form|document|refund)s?|taxes|w-?2|1099|1040|pay ?(?:stub|slip|check)s?|invoices?|receipts?|mortgage|(?:student |car |home )?loans?|credit card|fafsa|"
                         r"financial aid (?:form|award|letter|application)s?|budget|salary|payroll)\b", re.I)))
_JOINS = re.compile(r"[_\-.]+")
_MONEY = [re.compile(p, re.I) for p in (
    r"[$€£₹]\s?\d", r"\b\d[\d,.]*\s?(?:dollars|bucks|usd|euros|rupees)\b", r"\b(?:salary|paycheck|allowance|net worth|mortgage|credit score|tax(?:es)? (?:return|refund)|in debt|student loans?|bank (?:account|balance|statement)|venmo|paypal|cash ?app|zelle)\b",
    r"\b(?:owes?|owed|lent|loaned|borrowed|paid|pays|spent|spends|charged|earns?|earned|makes)\b[^.;]{0,24}\b(?:money|cash|a (?:hundred|thousand|fortune)|rent|bills?)\b", r"\b(?:can'?t|cannot|couldn'?t) afford\b", r"\bfamily'?s? (?:finances|income|money)\b",
    r"\bhow much (?:money|cash) (?:do|does|did|can) (?:i|we|he|she|they)\b|\b(?:my|our|his|her|their) (?:savings|money|debt|finances)\b",
    r"\b(?:online banking|bank (?:card|login|details)|(?:chase|citi|wells fargo|capital one|bank of america|discover) (?:card|account|online|login))\b")]
_DRAMA = [re.compile(p, re.I) for p in (
    r"\b(?:argu(?:ed|ing|ment)|fight(?:ing)?|fought|beef|falling.out|drama) (?:with|between)\b", r"\b(?:broke up|breakup|break(?:ing)? up with|dumped|cheated on|cheating on (?:him|her|them)|got back together|hooked up|ghosted|crush on|ex-?(?:boyfriend|girlfriend)|jealous of)\b",
    r"\b(?:hates?|can'?t stand|is mad at|are mad at|was mad at|is angry (?:at|with)|not (?:talking|speaking) to|talk(?:s|ed|ing)? (?:trash|behind)|gossip\w*|rumou?rs?|snitch\w*|bull(?:y|ied|ying)|blocked (?:him|her|them|me))\b", r"\b(?:parents|mom and dad|they)\b[^.;]{0,18}\b(?:divorc\w+|separat(?:ed|ing)|fighting|yell\w*)\b", r"\b(?:got|was|been) (?:suspended|expelled|grounded|arrested|detention)\b")]


def never(text: str) -> str:
    """Why this must not be saved, or "" if it's fine."""
    if looks_secret(text) or _SECRET.search(text):
        return "secret"
    if any(p.search(text) for p in _MONEY):
        return "money"
    if any(p.search(text) for p in _HEALTH):
        return "health"
    return ""


def not_for_others(text: str) -> str:
    """Why this must stay out of anything written for someone else, such as an email to a professor. Drama can be saved, but doesn't belong there."""
    return never(text) or ("drama" if any(p.search(text) for p in _DRAMA) else "")


def never_named(name: str) -> str:
    """The same for a bare name, such as a calendar event or a file."""
    plain = _JOINS.sub(" ", name)
    return never(name) or never(plain) or next((why for why, p in _NAMES if p.search(name) or p.search(plain)), "")


RULE = ("Never write down anything about anyone's health or money, and never passwords, codes, card or bank details. "
        "School subjects and research are fine, including biology, medicine, economics and history.")
