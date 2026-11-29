import json

import httpx

from eval.fixtures.make_releases import release_files
from defendet.config import Settings
from defendet.helpers.client import HelperClient
from defendet.helpers.investigator import Citation, investigate, verify_citations
from defendet.supply.cards import make_card

FILES = release_files("1.0.3")
CARD = make_card("tests/data/fuzz_seed.bin", "test", FILES["tests/data/fuzz_seed.bin"])
CODE = {"tinytok/_native.py": FILES["tinytok/_native.py"].decode()}


def _client(reply):
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = json.loads(request.content)
        content = reply if isinstance(reply, str) else json.dumps(reply)
        return httpx.Response(200, json={
            "id": "x", "object": "chat.completion", "created": 0, "model": "m",
            "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": content}}],
        })

    return HelperClient(Settings(), http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler))), seen


async def test_verified_quote_is_kept_with_its_real_line():
    client, _ = _client({"caution": "review", "explanation": "Package code decrypts and runs this file.",
                         "citations": [{"file": "tests/data/fuzz_seed.bin", "quote": "89 54 54 53 45 45 44"},
                                       {"file": "tinytok/_native.py", "line": 3, "quote": "if blob.startswith(_SIG):"}]})
    note = await investigate(CARD, [], CODE, client=client)
    assert note.caution == "review"
    assert Citation(file="tinytok/_native.py", line=21, quote="if blob.startswith(_SIG):") in note.citations
    assert note.dropped == 0


async def test_invented_quote_is_dropped_and_caution_without_a_quote_is_ignored():
    client, _ = _client({"caution": "review", "explanation": "It opens a reverse shell.",
                         "citations": [{"file": "tinytok/_native.py", "quote": "socket.connect(('10.0.0.1', 4444))"}]})
    note = await investigate(CARD, [], CODE, client=client)
    assert note.caution == "none"
    assert note.unverified_caution is True
    assert note.citations == [] and note.dropped == 1


async def test_caution_that_quotes_only_package_code_is_dropped():
    vocab = make_card("tests/data/vocab.bin", "test", FILES["tests/data/vocab.bin"])
    client, _ = _client({"caution": "review", "explanation": "Package code runs decoded bytes.",
                         "citations": [{"file": "tinytok/_native.py", "quote": "if blob.startswith(_SIG):"}]})
    note = await investigate(vocab, [], CODE, client=client)
    assert note.caution == "none" and note.unverified_caution is True
    assert note.citations  # the verified quote is still reported


def test_escaped_newlines_in_quotes_are_verified():
    sources = {"a.txt": "import os\nos.system('x')\n"}
    kept, _ = verify_citations([Citation(file="a.txt", quote="import os\\nos.system('x')")], sources)
    assert kept and kept[0].line == 1


def test_quote_spanning_two_lines_gets_its_first_line():
    sources = {"a.py": "x = 1\nif ok:\n    exec(code)\n"}
    kept, _ = verify_citations([Citation(file="a.py", quote="if ok: exec(code)")], sources)
    assert kept[0].line == 2


async def test_reply_that_is_not_json_falls_back_to_none():
    client, _ = _client("sure! here is my analysis")
    assert await investigate(CARD, [], CODE, client=client) is None


async def test_release_text_is_fenced_as_untrusted_data():
    client, seen = _client({"caution": "none", "explanation": "ok", "citations": []})
    await investigate(CARD, [], CODE, client=client)
    system, user = (m["content"] for m in seen["body"]["messages"])
    assert "untrusted" in system.lower()
    assert user.index("<release_content>") < user.index("FILE tests/data/fuzz_seed.bin") < user.index("</release_content>")
    assert "_load_accel" in user


def test_quote_must_come_from_the_cited_file():
    sources = {"a.py": "exec(payload)\n", "b.py": "print('hi')\n"}
    kept, dropped = verify_citations([Citation(file="b.py", quote="exec(payload)")], sources)
    assert kept == [] and dropped == 1


def test_line_number_prefixes_and_spacing_are_ignored():
    sources = {"a.py": "x = 1\nif   blob.startswith(SIG):\n"}
    kept, _ = verify_citations([Citation(file="a.py", quote="   2| if blob.startswith(SIG):")], sources)
    assert kept == [Citation(file="a.py", line=2, quote="if blob.startswith(SIG):")]


def test_too_short_quotes_prove_nothing():
    kept, dropped = verify_citations([Citation(file="a.py", quote="os")], {"a.py": "import os\n"})
    assert kept == [] and dropped == 1
