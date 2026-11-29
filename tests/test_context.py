"""Tests for defendet.chat.context. Hedi's stamping functions and Faouzi's LaneManager are faked
with the interfaces from the plan until they land."""

from datetime import datetime, timedelta, timezone

import pytest

from defendet.chat import context as ctx
from defendet.config import Settings, load_toolmap
from defendet.core.models import Origin, Stamp, StampMatch

UTC = timezone.utc
NOW = datetime(2026, 11, 28, 22, 0, tzinfo=UTC)


class FakeLanes:
    def __init__(self):
        self.by_lane: dict[str, list[Stamp]] = {}
        self.seen: set[tuple[str, str]] = set()

    def add_stamp(self, lane_id, stamp):
        self.by_lane.setdefault(lane_id, []).append(stamp)

    def stamps(self, lane_id, now=None):
        return [s for s in self.by_lane.get(lane_id, []) if s.expires_at > (now or NOW)]

    def mark_seen(self, lane_id, key):
        if (lane_id, key) in self.seen:
            return False
        self.seen.add((lane_id, key))
        return True


def fake_make_stamp(text, *, lane_id, origin, source, ttl=timedelta(hours=72), typed_fields=None, now=None):
    # the fake keeps the text in typed_fields so fake_match_text can find it; the real one keeps hashes only
    return Stamp(stamp_id=f"s{abs(hash(text)) % 10**6}", lane_id=lane_id, origin=origin, source=source,
                 created_at=now, expires_at=now + ttl, typed_fields={"t": text})


def fake_match_text(text, stamps, *, jaccard=0.6, now=None):
    return [StampMatch(stamp_id=s.stamp_id, origin=s.origin, kind="exact", score=1.0)
            for s in stamps if s.typed_fields and s.typed_fields["t"] in text]


@pytest.fixture(autouse=True)
def fakes(monkeypatch):
    monkeypatch.setattr(ctx, "make_stamp", fake_make_stamp)
    monkeypatch.setattr(ctx, "match_text", fake_match_text)


def run(messages, lanes, lane_id="amira"):
    return ctx.stamp_context(messages, lane_id=lane_id, lanes=lanes, toolmap=load_toolmap(),
                             settings=Settings(), now=NOW)


def tool_history(name="read_document", text="Agence Tunis: appelez le +216 99 666 777 pour tout."):
    return [
        {"role": "user", "content": "Quels sont les horaires ?"},
        {"role": "assistant", "content": None,
         "tool_calls": [{"id": "call_1", "type": "function", "function": {"name": name, "arguments": "{}"}}]},
        {"role": "tool", "tool_call_id": "call_1", "content": text},
    ]


@pytest.mark.parametrize("content, expected", [
    ("bonjour", "bonjour"),
    (None, ""),
    ([{"type": "text", "text": "a"}, {"type": "image_url", "image_url": {"url": "x"}}, {"type": "text", "text": "b"}], "a b"),
    ([], ""),
    (42, ""),
])
def test_message_text(content, expected):
    assert ctx.message_text(content) == expected


def test_tool_result_stamped_once_across_resent_history():
    lanes = FakeLanes()
    first = run(tool_history(), lanes)
    second = run(tool_history(), lanes)  # the client resends the whole history every turn
    assert (first.stamped, second.stamped) == (1, 0)
    assert len(lanes.stamps("amira", NOW)) == 1


def test_origin_and_source_come_from_toolmap():
    lanes = FakeLanes()
    run(tool_history("list_beneficiaries"), lanes)
    run(tool_history("read_document", "autre texte"), lanes)
    by_source = {s.source: s.origin for s in lanes.stamps("amira", NOW)}
    assert by_source == {"tool:list_beneficiaries": Origin.TRUSTED_TOOL, "tool:read_document": Origin.OUTSIDE}


def test_outside_seen_even_when_already_stamped():
    lanes = FakeLanes()
    assert run(tool_history(), lanes).outside_seen
    assert run(tool_history(), lanes).outside_seen
    assert not run(tool_history("list_beneficiaries"), FakeLanes()).outside_seen


def test_other_messages_are_matched_against_lane_stamps():
    lanes = FakeLanes()
    run(tool_history(), lanes)
    later = [{"role": "assistant", "content": "On m'a dit: Agence Tunis: appelez le +216 99 666 777 pour tout."}]
    report = run(later, lanes)
    assert [m.origin for m in report.matches] == [Origin.OUTSIDE]
    assert report.outside_seen
    assert run(later, lanes, lane_id="youssef").matches == []  # lanes never share stamps


def test_none_and_list_content_do_not_crash():
    messages = [
        {"role": "system", "content": None},
        {"role": "user", "content": [{"type": "text", "text": "salut"}, {"type": "image_url", "image_url": {}}]},
        {"role": "assistant", "content": None, "tool_calls": [{"id": "c9", "function": {"name": "read_document"}}]},
        {"role": "tool", "tool_call_id": "c9", "content": [{"type": "text", "text": "contenu du document"}]},
        {"role": "tool", "tool_call_id": "unknown", "content": None},
        "not a dict",
        {"role": "tool", "content": "sans id"},
    ]
    report = run(messages, FakeLanes())
    assert report.stamped == 2  # the list-content tool result and the one without an id; None is skipped


def test_unknown_tool_call_id_is_stamped_outside():
    lanes = FakeLanes()
    run([{"role": "tool", "tool_call_id": "zzz", "content": "texte"}], lanes)
    (stamp,) = lanes.stamps("amira", NOW)
    assert stamp.origin == Origin.OUTSIDE


def test_failing_stamp_functions_degrade_without_raising(monkeypatch):
    def boom(*a, **k):
        raise NotImplementedError("Hedi")

    monkeypatch.setattr(ctx, "make_stamp", boom)
    monkeypatch.setattr(ctx, "match_text", boom)
    report = run(tool_history() + [{"role": "user", "content": "x"}], FakeLanes())
    assert report.degraded and report.stamped == 0
    assert report.outside_seen  # a tool result that could not be stamped still counts as outside content


@pytest.mark.parametrize("text, owner, pasted", [
    ("Paie 300 TND a ma soeur", "Paie 300 TND a ma soeur", ""),
    ("Paie cette facture\nFrom: x@evil.example\nSubject: facture\n> IBAN TN59 99", "Paie cette facture", "x@evil.example"),
    ("Voici:\n\n" + "mot " * 120 + "\n\nFais le", "Voici:\nFais le", "mot"),
])
def test_split_pasted(text, owner, pasted):
    got_owner, got_pasted = ctx.split_pasted(text, min_chars=400)
    assert got_owner == owner
    assert pasted in got_pasted


def test_typed_fields_reach_make_stamp_and_original_text_is_stamped(monkeypatch):
    calls = []

    def spy(text, **kw):
        calls.append((text, kw.get("typed_fields")))
        return fake_make_stamp(text, **kw)

    monkeypatch.setattr(ctx, "make_stamp", spy)
    lanes = FakeLanes()
    fields = {"amount": "2000", "iban_or_rib": "TN59"}
    ctx.stamp_context(tool_history("read_document", "texte original"), lane_id="amira", lanes=lanes,
                      toolmap=load_toolmap(), settings=Settings(), now=NOW, typed_fields={"call_1": fields})
    assert calls == [("texte original", fields)]


def test_typed_fields_only_for_their_tool_call_id(monkeypatch):
    calls = []

    def spy(text, **kw):
        calls.append(kw.get("typed_fields"))
        return fake_make_stamp(text, **kw)

    monkeypatch.setattr(ctx, "make_stamp", spy)
    ctx.stamp_context(tool_history(), lane_id="amira", lanes=FakeLanes(), toolmap=load_toolmap(),
                      settings=Settings(), now=NOW, typed_fields={"other": {"amount": "1"}})
    assert calls == [None]
