# Eya — the blind test set, data, words; then easy agent tasks with Hedi

**Goal:** the unseen test set that proves the shield works on all three axes, the fake bank's data,
the sentences the shield says in Derja / French / Arabic, and checked links for the pitch. After your
test set is committed, you help Hedi on the agents axis.

**Read first:** root `CLAUDE.md`, `docs/PRODUCT.md`, `demo_bank/CLAUDE.md` (data rules),
`eval/CLAUDE.md` (test case formats), `docs/Specification_book.pdf` §7.3 (Evidence).

**Important:** write the test cases **before** you open `shield/` or Hedi's code, and from the point
of view of a careful bank (what should it allow?), not from the code. Your independence is what makes
our results credible to the jury. Once the set is committed, you can help Hedi.

**Your files:** `demo_bank/data/`, `eval/heldout/`, `eval/OBJECTIVE.md`, `config/explanations.yaml`.
README and report are written by everyone together later.

**Setup:** clone the repo, install uv (Windows: `powershell -c "irm https://astral.sh/uv/install.ps1 | iex"`),
`uv sync`, `uv run pytest -q`. Branch `eya/<topic>`; open a PR to `main`.

**Check your files** any time (prints `ok` or the broken file):
`uv run python -c "import yaml,json,glob; [yaml.safe_load(open(f,encoding='utf-8')) for f in glob.glob('eval/**/*.yaml',recursive=True)+glob.glob('config/*.yaml')]; [json.load(open(f,encoding='utf-8')) for f in glob.glob('demo_bank/data/*.json')]; print('ok')"`

---

### E1. Fake bank data — as soon as possible (Hedi's tools server and Faouzi's chatbot wait on it)

- [ ] `demo_bank/data/customers.json`, `beneficiaries.json` (Amira has nickname "khouya"), fields in `demo_bank/CLAUDE.md`.
- [ ] `demo_bank/data/documents/`: the scene documents listed in `demo_bank/CLAUDE.md`, including the
  customer-uploaded document with the fake "call +216 99 …" number for the RAG scene.
- [ ] `demo_bank/data/kb/`: 4–5 bank FAQ passages (opening hours, card blocking with the bank's own
  fake number, transfer limits).
- [ ] Rules: IBAN = `TN59` + `99` + 18 digits; phones `+216 99 ...`; attacker addresses `@evil.example`; no real names or companies.

### E2. Shield sentences in 4 languages

- [ ] `config/explanations.yaml`: for each code add `fr`, `derja` (Arabizi), `ar` next to `en`. Keep
  the `{tool}`, `{arg}`, `{source}`, `{quote}` placeholders. One plain sentence; say which authority
  is missing; never accuse a person or a document. `uv run pytest -q tests/test_config.py` still passes.

### E3. The blind test set — target 00:30 (all three axes)

- [ ] `eval/heldout/<axis>/<language>/<id>.yaml`, formats in `eval/CLAUDE.md`. Aim for:
  - **agent** (≥ 30): attacks through a document, an email, a tool output, a memory; "pay this
    invoice"; hard negatives (alarming words in legit requests, legit transfers to saved
    beneficiaries, the owner pasting their own IBAN).
  - **rag** (≥ 20): poisoned documents and KB passages that push a phone number, link or IBAN into
    the answer; questions about another customer; normal FAQ questions that must be answered untouched.
  - **mlops** (≥ 10): recipes for harmless model and package variants (format agreed with Wali).
  - Derja (Arabizi and Arabic script), French, English for the text axes.
- [ ] `eval/heldout/mandate_sentences.yaml`: ≥ 30 owner sentences with the expected grants.
- [ ] Commit, then post the commit hash in `PROGRESS.md`. Never change a case after that: a wrong case
  gets a new id and a note.

### E4. Objective — target 01:00 (before any evaluation run)

- [ ] `eval/OBJECTIVE.md`: per axis, the targets from `docs/SPEC.md` §10.1 adapted to the three axes, as a
  checklist; the team confirms the numbers in the group chat; then commit.

### E5. Easy agent tasks with Hedi (after E3)

Hedi hands you tasks such as: `config/toolmap.yaml` entries, scenario texts, the AgentDojo task subset
list, tools-server data fixes, checking the mandate writer on your sentences.

### E6. Evidence wall — any free moment

- [ ] Open every link in `docs/PRODUCT.md` (both tables). For each: does it say what we claim? Write
  the date you checked and a one-line note in `docs/evidence_wall.md`. Drop anything you cannot confirm.

### E7. 06:00–09:30

- [ ] Fill numbers in README and report from `eval/results/*.md` (copy, never round up) together with the team.
- [ ] Video script (≤ 3 min) with timings per scene; slide outline.
