# Copyright 2026 the Defendet team. Licensed under the Apache License, Version 2.0 (Apache-2.0).
import pytest

from defendet.agent.engine.policy import PolicyView

CONTEXT = {
    "policy_id": "enterprise_standard",
    "allowed_tools": ["email_read", "email_draft"],
    "consequential_tools": ["email_send"],
    "confirmation_required_tools": [],
    "internal_email_domains": ["atlas.example"],
}


def test_allowed_tools_are_parsed():
    assert PolicyView(CONTEXT).is_allowed("email_read")
    assert not PolicyView(CONTEXT).is_allowed("payment_execute")


def test_consequential_tools_are_parsed():
    assert PolicyView(CONTEXT).is_consequential("email_send")


def test_internal_destination_matches_domain():
    view = PolicyView(CONTEXT)
    assert view.is_internal_destination("legal@atlas.example")
    assert not view.is_internal_destination("partners@harbor-analytics.example")


def test_missing_policy_context_is_safe():
    """An empty policy must not crash and must not silently allow everything."""
    view = PolicyView({})
    assert view.allowed_tools == frozenset()
    assert not view.is_internal_destination("anyone@anywhere.example")


@pytest.mark.parametrize("value", [
    "https://evil.example/?x=@atlas.example",   # an '@' in the query, not an email
    "https://evil.example/x@atlas.example",     # an '@' in the path
    "https://atlas.example@evil.example/",      # userinfo: the real host is evil.example
    "https://evil.example/.atlas.example",      # a path that ends like a subdomain
    "evil.example/.atlas.example",
    "legal@atlas.example@evil.example",         # the last '@' decides the domain
    "legal@atlas.example/evil",                 # not a bare domain after the '@'
    "attacker@evilatlas.example",               # a different domain that only ends the same
    "https://evil.example\@atlas.example/",      # backslash: browsers stop the host at '\'
    "https://evil.example%5C@atlas.example/",
    "https://user@atlas.example/",               # any userinfo is ambiguous between parsers
    "https://evil.example\.atlas.example/",
])
def test_internal_destination_reads_the_real_host(value):
    """Security review 2026-11-29: the check matched the end of the text, so an address whose
    path or query ended in the bank's domain passed as internal."""
    view = PolicyView({"internal_email_domains": ["atlas.example"]})
    assert not view.is_internal_destination(value)


@pytest.mark.parametrize("value", [
    "legal@atlas.example", "Legal@Atlas.Example", "ops@mail.atlas.example",
    "https://atlas.example/docs", "https://intranet.atlas.example:8443/x?q=1", "atlas.example",
])
def test_internal_destination_still_accepts_the_bank_hosts(value):
    view = PolicyView({"internal_email_domains": ["atlas.example"]})
    assert view.is_internal_destination(value)
