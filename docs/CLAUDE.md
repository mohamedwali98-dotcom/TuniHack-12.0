# docs — spec, plans, report

| Path | What | Owner |
|---|---|---|
| `SPEC.md` | full original spec, the reference | team (change by PR only) |
| `superpowers/specs/` | design docs | Faouzi |
| `superpowers/plans/` | implementation plans | Faouzi |
| `plans/<name>.md` | each person's task list | each person updates their own |
| `report/` | report draft, figures, limitations, responsible AI | Eya drafts, everyone fills their part |

## Report (SPEC §1.4): section order of the official template

1. Team and title
2. Track (Protection)
3. Threat and who it affects (SPEC §2)
4. Verifiable objective (copy `eval/OBJECTIVE.md`)
5. Solution, principle, and the role of AI (helpers placed where fooling them grants no power)
6. Data, models, tools (every external model, API, dataset; same list as the README)
7. Evidence: method, datasets, results on unseen cases, false positives, at least one concrete
   false negative explained (numbers only from `eval/results/`)
8. Limitations and responsible AI (SPEC §10.3; receipts; never accuses a person; hashes not text;
   lanes per user; mandate-writer errors measured)
9. Future work (SPEC §5: I7, I10, I11, recommender plug, multi-agent)

The official template file has not arrived yet (open question). Draft in Markdown
(`report/report.md`); move into the template when it arrives.

## Writing rules

- Wording rules from the root `CLAUDE.md` apply. Check before every push:
  `git grep -niE "detect|classif|quarantine|malicious text|triage" -- docs/report README.md`
- Papers read from the abstract only are described as such.
- An honest limitation scores higher than an overstated claim.
- HARIS reuse must be disclosed (SPEC §11): which parts are reused, which are new at TuniHack.
