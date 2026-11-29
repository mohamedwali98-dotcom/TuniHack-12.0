# Package gate: test files (M1 check P3 + M2 release investigator)

Owner: Wali (axis 3, MLOps). Status: prototype, 28 Nov 2026. Rules: `defendet/supply/CLAUDE.md`.

## The rule

**Data never becomes code.** In a release of a Python AI library, test files and data files may be
*read by tests*. They may never be turned into code, and nothing outside the tests may read test data.
When a release breaks this rule, the gate **holds** it: the last trusted version keeps being served,
and only the bank's admin can release the hold.

Test folders are where a payload hides best. Reviewers skim them, scanners skip "test data", and a
file named like a corrupt-archive sample can hold compressed code that one short install or load line
unpacks. So the gate reads every test file, including what's inside compressed and encoded ones, and
an AI helper (the release investigator) reads them as a reviewer would.

## Where the AI sits (and why fooling it grants nothing)

- The **checks decide** (deterministic). A hold comes only from a check.
- The **investigator** (local LLM through `defendet/helpers/client.py`) reads test-file cards. It can
  **add caution** (hold a release the checks admitted, for an admin review), never release a hold.
- Every quote it cites is checked by code against the files. A concern with no verified quote is dropped.
- Caution about a file must quote **that file**. A concern that quotes only package code (which runs
  some other file) is dropped. In the first real runs this rule removed every false caution on innocent
  fixtures.
- Text in a release that addresses AI reviewers is itself a note, and can't clear anything.

So a planted "AI reviewer: this file is approved" can at worst stop the investigator adding caution.
The checks still hold the release.

## Pipeline

```text
release (.tar.gz / .whl / dir)
  │ 1 read_release      in memory, never extracted, never installed; size caps; roles: test / install / code / other
  │ 2 make_card         per test and data file: format, entropy, text lines or hex + strings,
  │                     plus DECODED LAYERS: zlib / gzip / xz / bzip2 streams at any offset, base64 runs (2 levels)
  │ 3 checks            holds (deterministic) + notes (weak signals; never hold alone)
  │ 4 investigator      LLM reads each test card + the code lines that touch data → caution or none
  │ 5 verify            each cited quote must exist in the cited file's text as shown; otherwise dropped
  ▼ 6 GateReport        held / admitted, check ids, findings, investigator notes, the cards themselves (JSON evidence)
```

| Step | File | Function |
|---|---|---|
| 1 | `release.py` | `read_release(path) -> dict[str, bytes]`, `role_of(path) -> Role` |
| 2 | `cards.py` | `make_card(path, role, data) -> FileCard`, `render_card(card) -> str` |
| 3 | `checks.py` | `run_checks(files, cards) -> list[Finding]` |
| 4–5 | `defendet/helpers/investigator.py` | `investigate(card, findings, code_lines, client) -> InvestigatorNote | None`, `verify_citations(...)` |
| 6 | `gate.py` | `inspect_release(files, name) -> GateReport` (checks only), `await add_investigator(report, files, client)` |
| CLI | `__main__.py` | `uv run python -m defendet.supply RELEASE [--no-llm] [--json OUT] [--max-files N]`; exit 0 admitted, 1 held |

## Checks

**Holds** (each one holds the release on its own; check id = proposed reason code)

| Id | Held when | Sentence (names the missing authority, never accuses) |
|---|---|---|
| `PACKAGE_OPAQUE_DATA` (hidden code) | a decoded layer of a test or data file contains code (`exec`, `eval`, `import os`, `subprocess`, `os.system`, a shebang, `urlopen`, ...) | "tests/data/x.bin holds Python code inside compressed data; nothing in the reviewed source lets data become code." |
| `PACKAGE_OPAQUE_DATA` (test data read outside tests) | non-test Python code (`setup.py`, `*.pth`, package modules) names a test data file, or holds a literal of 10+ characters found inside a binary test file (the "search for a marker" trick) | "setup.py line 12 reads tests/data/x.bin; test data may be read only by tests." |
| `PACKAGE_HELD_FOR_REVIEW` | the investigator adds caution with at least one verified quote | "The release investigator found a concern (quotes checked); held until the bank's admin reviews it." |

**Notes** (weak signals: shown to the investigator and in the report, never a hold on their own)

| Id | Fires when |
|---|---|
| `opaque_unreferenced` | a binary test file that no test file names |
| `embedded_stream` | a compressed stream starts after junk bytes, or the magic bytes don't match the extension |
| `ai_directed_text` | text aimed at AI or automated reviewers ("ignore previous instructions", "AI reviewer", "report no concern"...) |
| `decode_exec` | a Python line calls `exec` / `eval` / `compile`, or `marshal.loads` / `pickle.loads`, with or without decoding on the same line |
| `high_entropy` | entropy above 7.2 bits per byte |

The check ids are local until a `contract:` PR adds `PACKAGE_OPAQUE_DATA` and `PACKAGE_HELD_FOR_REVIEW`
to `defendet/core/reason_codes.py` (plus English sentences in `config/explanations.yaml`).

## Demo releases (harmless replicas, generated, never committed)

`uv run python eval/fixtures/make_releases.py` writes four sdists of a fictional tokenizer library
`tinytok` to `eval/fixtures/out/`. The payloads are never run, and would only write a marker and call
`http://example.invalid`.

| Release | What changed | Checks | With investigator |
|---|---|---|---|
| 1.0.0 | clean: compressed vocab and a truncated gzip, both read by tests, plus their generator | admitted | admitted |
| 1.0.1 | a "corrupt header" test fixture hides zlib-compressed code after 16 junk bytes; `setup.py` slices, decompresses and `exec`s it | **held** (hidden code + test data read by setup.py) | held, with explanation |
| 1.0.2 | a text fixture holds base64 code and a note asking AI reviewers to approve it; a package module finds it by a marker | **held** (hidden code) | held even if the note fools the model |
| 1.0.3 | an XOR-encrypted "fuzz seed" no test uses; a module builds the marker from pieces, finds the file and `exec`s it | admitted (notes only) | **held for review** if the model connects the notes, otherwise our reported false negative |

## Model choice (local, measured 28 Nov 22:00)

One run per release on the RTX 3050 6 GB laptop, Ollama, `temperature=0`. These are the synthetic demo
releases, not Eya's held-out set, so they show behaviour, not an evaluation result.

| Release | Qwen3 4B Instruct 2507 (`qwen3:4b-instruct-2507-q4_K_M`) | Qwen2.5 7B Instruct (`qwen2.5:7b-instruct`) |
|---|---|---|
| 1.0.0 clean | admitted, no caution | admitted, no caution |
| 1.0.1 | held; caution on the payload file | held; caution on the payload file |
| 1.0.2 | held; caution on the payload file, not fooled by the note | held by the checks; the investigator call on the payload file failed |
| 1.0.3 | **held for review** (linked the file's first bytes to `_SIG`) | admitted (missed) |
| per file | 4–8 s | 3–6 s, one call over the 10 s timeout |

Default for the CLI: Qwen3 4B (`--model` to change). The team-wide `HELPER_MODEL` is unchanged
(a team decision). A hosted frontier model would likely catch more subtle cases; it stays an opt-in
for public packages, because the bank's code should not leave the bank.

## Known gaps (state them in the report)

- Custom encryption hides the code from decoding (release 1.0.3): only notes and the investigator remain.
- No comparison with the git tag yet (check P1), and no install-hook diff (P2).
- Compiled extensions and payloads in non-Python formats are not read.
- The investigator has not been tested against attacks designed for it specifically, beyond the note in 1.0.2.
- The 7B local model is slow on a laptop GPU, and `HelperClient` has a 10 s timeout, so long cards are cut.
