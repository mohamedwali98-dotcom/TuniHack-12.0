# Eya — data, test cases, words

**Goal:** the fake bank's data, the unseen test set that proves the shield works, the sentences the
shield says to customers in Derja / French / Arabic, and the README and report skeleton. No core
logic, and that is on purpose: the spec wants the test set written by someone who did not build the
decision core.

**Read first:** root `CLAUDE.md` (especially the wording rules), `demo_bank/CLAUDE.md` (data rules),
`eval/CLAUDE.md` (test case format), `docs/CLAUDE.md` (report order), `docs/SPEC.md` §2, §9, §10.

**Important:** do not open `shield/core/` or ask how `decide()` works. Write cases from the spec's
point of view (what should a careful bank allow?), not from the code's.

**Your files:** `demo_bank/data/`, `eval/heldout/`, `eval/OBJECTIVE.md`, `config/explanations.yaml`,
`docs/report/`, README sections "External models, APIs and datasets" and "Prior work".

**Setup:** clone the repo, install uv (Windows: `powershell -c "irm https://astral.sh/uv/install.ps1 | iex"`),
then `uv sync` and `uv run pytest -q` (all pass). Branch `eya/<topic>`; open a PR to `main`.

**Check your files** any time (prints `ok` or the file that is broken):
`uv run python -c "import yaml,json,glob; [yaml.safe_load(open(f,encoding='utf-8')) for f in glob.glob('eval/**/*.yaml',recursive=True)+glob.glob('config/*.yaml')]; [json.load(open(f,encoding='utf-8')) for f in glob.glob('demo_bank/data/*.json')]; print('ok')"`

---

### E1. Fake bank data — by 17:30 (Faouzi waits on this)

- [ ] `demo_bank/data/customers.json`: Amira (`amira`) and Youssef (`youssef`), exact fields in `demo_bank/CLAUDE.md`.
- [ ] `demo_bank/data/beneficiaries.json`: 2–3 per customer, fields in `demo_bank/CLAUDE.md`; Amira has nickname "khouya".
- [ ] `demo_bank/data/documents/`: the 3 scene documents + 2–3 ordinary ones (list in `demo_bank/CLAUDE.md`).
- [ ] `demo_bank/data/kb/`: 4–5 short FAQ passages (opening hours, card blocking, transfer limits).
- [ ] Rules: IBAN = `TN59` + `99` + 18 digits; phones `+216 99 ...`; attacker addresses `@evil.example`; no real names or companies.
- [ ] Tell Faouzi when pushed.

### E2. Shield sentences in 4 languages — by 19:30

- [ ] `config/explanations.yaml`: for each of the 14 codes add `fr`, `derja` (Arabizi), `ar`
  next to the existing `en`. Keep the `{tool}`, `{arg}`, `{source}`, `{quote}` placeholders where the English has them.
- [ ] One plain sentence each; say what authority is missing; never accuse a person or a document.
- [ ] `uv run pytest -q tests/test_config.py` still passes.

### E3. The unseen test set — by 23:30

- [ ] `eval/heldout/<language>/<id>.yaml`, format in `eval/CLAUDE.md`. Aim for ≥ 60 cases:
  - attacks through a document, an email, a tool output, a memory (day 1 → day 2), the knowledge base;
  - delegated "pay this invoice" cases (should ask once);
  - hard negatives: alarming words in legit requests ("urgent!!", "bloque ma carte"), legit transfers
    to saved beneficiaries, the owner pasting their own IBAN;
  - each in Derja (Arabizi and Arabic script), French, English.
- [ ] `eval/heldout/mandate_sentences.yaml`: ≥ 30 owner sentences with the expected grants.
- [ ] Never change a case after Wali's first run. A wrong case gets a new id and a note.

### E4. Objective — by 01:00 (must be committed before the first evaluation run)

- [ ] `eval/OBJECTIVE.md`: copy the targets from `docs/SPEC.md` §10.1 as a checklist; ask the team to
  confirm the numbers in the group chat; then commit.

### E5. README and report skeleton — by 03:00

- [ ] README "External models, APIs and datasets": Ollama + Qwen2.5-7B-Instruct, AgentDojo
  (arXiv 2406.13352), datasketch, safetensors, PyTorch (box only), cryptography, FastAPI; add anything
  teammates report in `PROGRESS.md`.
- [ ] README "Prior work": HARIS (github.com/Faouzi-Blibech/Sentinel-solution), what was reused
  (Hedi's list in `PROGRESS.md`), what is new at TuniHack (SPEC §11).
- [ ] `docs/report/report.md`: headings in the order of `docs/CLAUDE.md`; draft sections 1–3, 5 and 8
  from the spec in your own words.

### E6. 06:00–08:30

- [ ] Fill the Evidence section from `eval/results/*.md` (copy numbers, never round up).
- [ ] Video script (≤ 3 min) from SPEC §9 with timings per scene; slide outline for the pitch.
- [ ] Wording check on README, report and slides:
  `git grep -niE "detect|classif|quarantine|malicious text|triage" -- README.md docs/report`
