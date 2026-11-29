import base64
import gzip
import lzma
import os
import zlib

from defendet.supply.cards import MAX_LAYER_BYTES, make_card, render_card

CODE = b"import os\nos.system('echo hi')\n"


def test_text_file_shows_numbered_lines_and_no_layers():
    card = make_card("tests/data/a.txt", "test", b"alpha\nbeta\n")
    assert card.kind == "text"
    assert card.text == "alpha\nbeta\n"
    assert card.layers == []
    assert "   2| beta" in render_card(card)


def test_zlib_stream_after_junk_bytes_is_decoded():
    data = b"\xfd7zXZ-corrupt!!!" + zlib.compress(CODE) + b"trailer!"
    card = make_card("tests/data/bad.bin", "test", data)
    assert card.kind == "binary"
    assert [(l.how, l.offset) for l in card.layers] == [("zlib", 16)]
    assert card.layers[0].text == CODE.decode()


def test_base64_run_in_text_is_decoded():
    blob = base64.b64encode(CODE * 4).decode()
    card = make_card("tests/data/notes.txt", "test", f"header line\n{blob}\n".encode())
    assert [l.how for l in card.layers] == ["base64"]
    assert card.layers[0].line == 2
    assert "os.system" in card.layers[0].text


def test_layers_nest_two_levels():
    blob = base64.b64encode(zlib.compress(CODE * 4)).decode()
    card = make_card("tests/data/n.txt", "test", blob.encode())
    assert [l.how for l in card.layers] == ["base64", "zlib"]
    assert "os.system" in card.layers[1].text


def test_gzip_and_xz_files_are_decoded_once():
    for data in (gzip.compress(CODE), lzma.compress(CODE)):
        card = make_card("tests/data/f", "test", data)
        assert len(card.layers) == 1
        assert card.layers[0].text == CODE.decode()


def test_decompression_bomb_is_capped():
    card = make_card("tests/data/bomb.bin", "test", zlib.compress(b"\0" * (50 * 1024 * 1024)))
    assert card.layers[0].size <= MAX_LAYER_BYTES


def test_random_bytes_are_opaque_with_hex_and_high_entropy():
    card = make_card("tests/data/seed.bin", "test", os.urandom(4096))
    assert card.kind == "binary"
    assert card.entropy > 7.5
    assert card.layers == []
    assert card.hex_head


def test_non_utf8_bytes_do_not_crash_and_keep_strings():
    card = make_card("tests/data/latin.dat", "test", b"caf\xe9 au lait \x00\x00 printable-run")
    assert card.kind == "binary"
    assert "printable-run" in card.strings


def test_render_card_shows_decoded_layer_text():
    data = b"JUNKJUNK" + zlib.compress(CODE)
    out = render_card(make_card("tests/data/bad.bin", "test", data))
    assert "tests/data/bad.bin" in out
    assert "zlib" in out and "os.system('echo hi')" in out
