# docs — product, spec, plans, research, report

| Path | What | Owner |
|---|---|---|
| `PRODUCT.md` | what we build and why (v2: B2B finance, three axes, market, research links); overrides SPEC | team (change by PR) |
| `SPEC.md` | full original spec, detailed reference for unchanged parts | team (change by PR only) |
| `Specification_book.pdf` | the organisers' official rules | read only |
| `xz-guard/` | XZ-Guard debate (round 1), research for the MLOps axis | read only |
| `superpowers/specs/`, `superpowers/plans/` | design docs and implementation plans | Faouzi |
| `plans/<name>.md` | each person's task list | each person updates their own |
| `evidence_wall.md` | links checked by Eya (date, one-line note) | Eya |
| `report/` | report draft, figures, limitations, responsible AI | everyone, after the build |

## Report (book §7.3): section order of the official template

1. Team and project title
2. Track: Protection (detection used only as a baseline and early warning, approved by the jury)
3. Threat and who it affects (`PRODUCT.md`: three axes, finance)
4. Verifiable objective (copy `eval/OBJECTIVE.md`)
5. Solution, principle, and the role of AI (helpers placed where fooling them grants no power)
6. Data, models, tools (every external model, API, dataset; same list as the README)
7. Evidence: method, datasets, results on unseen cases per axis, false positives, at least one
   concrete false negative explained, detector baseline comparison (numbers only from `eval/results/`)
8. Limitations and responsible AI (receipts; never accuses a person; hashes not text; lanes per user;
   fairness across languages; mandate-writer errors measured; attacks against our helpers untested)
9. Future work (other sectors, MCP, more model formats and package ecosystems)

The official template file has not arrived yet (open question). Draft in Markdown
(`report/report.md`); move into the template when it arrives.

## Writing rules

- Describe the product as protection (refused, held, rebuilt, removed, authority missing, receipt).
  Detection words only for baselines and evaluation.
- Never accuse a person or a document.
- Papers read from the abstract only are described as such. Links not yet opened are marked "to verify".
- An honest limitation scores higher than an overstated claim. Customer conversations: only real ones.
- Third-party code must be listed in the README (the SENTINEL starter-kit types in `defendet/agent/engine/contract/`).
