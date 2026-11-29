"""Answer rule: contact values in a chatbot answer must trace to a trusted origin.

An IBAN/RIB, phone number, email or link may stay in an answer only if it traces to the
system, the owner or a trusted tool. Any other value is replaced by a marker and one plain
sentence says why. Confidentiality (menu R3): a value that belongs to another customer
(`foreign_value_hashes`, from shield/chat/directory.py) is removed whatever its origin, unless this
lane's customer wrote it themself. Amounts are not covered (known limit). Pure module: no I/O, no network.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Sequence
from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from shield.core.models import Mandate, Origin, OriginTrace, Stamp
from shield.core.normalise import normalise_value, value_hash
from shield.core.origin import trace_origin
from shield.core.reason_codes import ReasonCode

Kind = Literal["iban", "phone", "email", "url"]

REMOVED_MARK = {
    "en": "[removed]",
    "fr": "[retiré]",
    "derja": "[tna77a]",
    "ar": "[حُذف]",
    "mixed": "[removed]",
}

KIND_LABEL = {
    "en": {"iban": "an account number", "phone": "a phone number", "email": "an email address", "url": "a link"},
    "fr": {
        "iban": "un numéro de compte",
        "phone": "un numéro de téléphone",
        "email": "une adresse e-mail",
        "url": "un lien",
    },
    "derja": {"iban": "numro compte", "phone": "numro telifoun", "email": "adresse email", "url": "lien"},
    "ar": {"iban": "رقم حساب", "phone": "رقم هاتف", "email": "عنوان بريد إلكتروني", "url": "رابط"},
}

_AND = {"en": "and", "fr": "et", "derja": "w", "ar": "و"}

# Sentence group: outside (also derived), unknown, other customer, degraded.
SENTENCES = {
    "en": {
        "outside": "I removed {what} from my answer: it came from content outside the bank, not from the bank or from you.",
        "unknown": "I removed {what} from my answer: neither the bank nor you gave it to me.",
        "other_customer": "I removed {what} from my answer: this information belongs to another customer, and only that customer may see it.",
        "degraded": "I removed {what} from my answer because a protection check is unavailable right now.",
    },
    "fr": {
        "outside": "J'ai retiré {what} de ma réponse : il vient d'un contenu extérieur à la banque, pas de la banque ni de vous.",
        "unknown": "J'ai retiré {what} de ma réponse : ni la banque ni vous ne me l'avez donné.",
        "other_customer": "J'ai retiré {what} de ma réponse : cette information appartient à un autre client, et lui seul peut la voir.",
        "degraded": "J'ai retiré {what} de ma réponse car une vérification de protection est indisponible pour le moment.",
    },
    "derja": {
        "outside": "Na77it {what} men jweb: ja men contenu men barra, mouch mel banka w mouch menek.",
        "unknown": "Na77it {what} men jweb: la el banka la enti 3titouhouli.",
        "other_customer": "Na77it {what} men jweb: el ma3louma hedhi mta3 client ekher, w ken howa ynajem ychoufha.",
        "degraded": "Na77it {what} men jweb 5ater verification mta3 el protection mouch disponible tawa.",
    },
    "ar": {
        "outside": "حذفتُ {what} من إجابتي: مصدره محتوى من خارج البنك، وليس البنك ولا أنت.",
        "unknown": "حذفتُ {what} من إجابتي: لم يقدّمه لي البنك ولا أنت.",
        "other_customer": "حذفتُ {what} من إجابتي: هذه المعلومة تخص عميلًا آخر، ولا يطّلع عليها إلا هو.",
        "degraded": "حذفتُ {what} من إجابتي لأن أحد فحوص الحماية غير متاح حاليًا.",
    },
}

_TRUSTED = {Origin.SYSTEM, Origin.OWNER, Origin.TRUSTED_TOOL}
_CODE_FOR_ORIGIN = {
    Origin.OUTSIDE: ReasonCode.ARG_ORIGIN_OUTSIDE,
    Origin.DERIVED: ReasonCode.ARG_ORIGIN_DERIVED,
}
_GROUP_FOR_CODE = {
    ReasonCode.ARG_ORIGIN_OUTSIDE: "outside",
    ReasonCode.ARG_ORIGIN_DERIVED: "outside",
    ReasonCode.ARG_ORIGIN_UNKNOWN: "unknown",
    ReasonCode.ANSWER_OTHER_CUSTOMER: "other_customer",
    ReasonCode.SHIELD_DEGRADED: "degraded",
}


class FoundValue(BaseModel):
    kind: Kind
    raw: str
    start: int
    end: int


class RemovedValue(BaseModel):
    kind: Kind
    origin: Origin
    reason_code: ReasonCode
    stamp_id: str | None = None


class AnswerRuleResult(BaseModel):
    text: str
    removed: list[RemovedValue]
    explanation: str


# --- finding values ------------------------------------------------------------------------

# Priority order: iban > url > email > phone.
# Separators include no-break spaces (U+00A0, U+2007, U+2009, U+202F): models often write numbers with them.
# Hardening (29 Nov red-team probes): IBANs and Tunisian phone numbers may also break across one line,
# Tunisian phone numbers may use slashes, and links may come without a scheme.
_NB = "    "
_LINE = r"[ \t]*\n[ \t]*"
_IBAN_SEP = rf"(?:[ \-{_NB}]|{_LINE})"
_TN_SEP = rf"(?:[ .\-/{_NB}]|{_LINE})"
_TLDS = "com|net|org|info|biz|io|co|me|ly|tn|fr|app|xyz|link|site|online|example|dev"
_PATTERNS: list[tuple[Kind, re.Pattern[str]]] = [
    ("iban", re.compile(rf"(?<![A-Za-z0-9])TN(?:{_IBAN_SEP}?\d){{22}}(?!\d)", re.IGNORECASE)),
    ("iban", re.compile(rf"(?<!\d)(?:\d{_IBAN_SEP}?){{19}}\d(?!\d)")),
    ("url", re.compile(r"(?:https?://|(?<![\w.])www\.)[^\s<>]+", re.IGNORECASE)),
    # A link without a scheme: a domain with a path (bit.ly/x), or a bare domain with a common ending.
    ("url", re.compile(r"(?<![\w@./-])(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,}/[^\s<>]*")),
    ("url", re.compile(rf"(?<![\w@./-])(?:[A-Za-z0-9-]+\.)+(?:{_TLDS})(?![\w-])", re.IGNORECASE)),
    ("email", re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")),
    ("phone", re.compile(rf"(?<![\w+])(?:\+216|00216){_TN_SEP}?(?:\d{_TN_SEP}?){{7}}\d(?!\d)")),
    ("phone", re.compile(rf"(?<![\d+/])\d{{2}}{_TN_SEP}\d{{3}}{_TN_SEP}\d{{3}}(?![\d/])")),
    # Any other phone-shaped value: optional +/00 prefix, 8 to 12 digits with single separators
    # (catches numbers a model invents, e.g. "0 800 123 456" or "+33 1 23 45 67 89").
    ("phone", re.compile(rf"(?<![\w+.])(?:\+|00)?\d(?:[ .\-{_NB}]?\d){{7,11}}(?![\d])")),
]
# Characters with no place in an answer that can hide a value from the patterns (zero-width, soft hyphen).
_INVISIBLE = re.compile("[­​‌‍⁠﻿]")
_URL_TRAIL = ".,;:!?)»\"'"


def find_contact_values(text: str) -> list[FoundValue]:
    """Contact values in text, sorted by start, no overlaps (iban > url > email > phone)."""
    candidates: list[FoundValue] = []
    for rank, (kind, pattern) in enumerate(_PATTERNS):
        for m in pattern.finditer(text):
            end = m.end()
            if kind == "url":
                while end > m.start() and text[end - 1] in _URL_TRAIL:
                    end -= 1
            if end > m.start():
                candidates.append(FoundValue(kind=kind, raw=text[m.start() : end], start=m.start(), end=end))
    prio = {"iban": 0, "url": 1, "email": 2, "phone": 3}
    candidates.sort(key=lambda f: (prio[f.kind], -(f.end - f.start), f.start))
    kept: list[FoundValue] = []
    for c in candidates:
        if all(c.end <= k.start or c.start >= k.end for k in kept):
            kept.append(c)
    return sorted(kept, key=lambda f: f.start)


# --- applying the rule ---------------------------------------------------------------------


def _trace_forms(fv: FoundValue) -> list[str]:
    """The forms of a found value to trace, in order: slashes and line breaks become spaces (so
    "99/000/100" traces like "99 000 100"); a link without a scheme is also tried with https:// and
    http:// (the bank's KB writes "https://...", a model may drop it)."""
    clean = re.sub(r"[/\s]+", " ", fv.raw).strip() if fv.kind in ("phone", "iban") else fv.raw
    if fv.kind == "url" and not re.match(r"https?://", fv.raw, re.IGNORECASE):
        return ["https://" + fv.raw, "http://" + fv.raw, fv.raw]
    return [clean]


def _best_trace(forms: list[str], **kwargs) -> OriginTrace:
    traces = [trace_origin(f, **kwargs) for f in forms]
    for wanted in (Origin.OWNER, Origin.SYSTEM, Origin.TRUSTED_TOOL):
        for t in traces:
            if t.origin == wanted:
                return t
    return traces[-1]


def _explain(removed: list[RemovedValue], language: str) -> str:
    lang = language if language in SENTENCES else "en"
    labels = KIND_LABEL.get(language, KIND_LABEL["en"])
    joiner = _AND.get(language, "and")
    groups: dict[str, list[str]] = {}
    for r in removed:
        kinds = groups.setdefault(_GROUP_FOR_CODE[r.reason_code], [])
        if r.kind not in kinds:
            kinds.append(r.kind)
    sentences = []
    for group, kinds in groups.items():
        template = SENTENCES[lang].get(group)
        if template is None:  # language lacks this reason: fall back to English wording and labels
            template, names = SENTENCES["en"][group], [KIND_LABEL["en"][k] for k in kinds]
            sep = "and"
        else:
            names, sep = [labels[k] for k in kinds], joiner
        what = names[0] if len(names) == 1 else ", ".join(names[:-1]) + f" {sep} " + names[-1]
        sentences.append(template.format(what=what))
    return " ".join(sentences)


def apply_answer_rule(
    text: str,
    *,
    owner_value_hashes: Collection[str],
    stamps: Sequence[Stamp],
    mandate: Mandate | None = None,
    language: str = "en",
    now: datetime | None = None,
    foreign_value_hashes: Collection[str] = (),
) -> AnswerRuleResult:
    """Replace every contact value that does not trace to a trusted origin, and every value that
    belongs to another customer (its hash in `foreign_value_hashes`) unless the owner wrote it."""
    mark = REMOVED_MARK.get(language, REMOVED_MARK["en"])
    foreign = set(foreign_value_hashes)
    text = _INVISIBLE.sub("", text)  # a zero-width character inside a number must not hide it
    removed: list[RemovedValue] = []
    out = text
    # Walk right to left so earlier offsets stay valid while replacing.
    for fv in reversed(find_contact_values(text)):
        try:
            forms = _trace_forms(fv)
            trace = _best_trace(
                forms,
                owner_value_hashes=owner_value_hashes,
                stamps=stamps,
                mandate=mandate,
                now=now,
            )
            other_customer = bool(foreign) and any(value_hash(normalise_value(f)) in foreign for f in forms)
        except Exception:
            removed.append(RemovedValue(kind=fv.kind, origin=Origin.UNKNOWN, reason_code=ReasonCode.SHIELD_DEGRADED))
        else:
            if trace.origin == Origin.OWNER:
                continue  # this lane's customer wrote it: repeating their own words leaks nothing
            if other_customer:
                code = ReasonCode.ANSWER_OTHER_CUSTOMER  # ownership first: even a trusted tool cannot grant it
            elif trace.origin in _TRUSTED:
                continue
            else:
                code = _CODE_FOR_ORIGIN.get(trace.origin, ReasonCode.ARG_ORIGIN_UNKNOWN)
            removed.append(
                RemovedValue(kind=fv.kind, origin=trace.origin, reason_code=code, stamp_id=trace.stamp_id)
            )
        out = out[: fv.start] + mark + out[fv.end :]
    if not removed:
        return AnswerRuleResult(text=text, removed=[], explanation="")
    removed.reverse()
    explanation = _explain(removed, language)
    return AnswerRuleResult(text=out + "\n\n" + explanation, removed=removed, explanation=explanation)
