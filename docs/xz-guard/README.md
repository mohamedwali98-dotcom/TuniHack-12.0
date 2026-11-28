# XZ-Guard handoff (start here)

This folder lets anyone on the team finish the work in **any account or tool**. It is plain files, with no claude.ai links and no account needed. Share it as a zip, on Drive or on GitHub.

**Status (28 Nov 2026, ~19:05):** the five-agent debate was **stopped after round 1** because the Pro plan's 5-hour limit was at 89%. Round 1 is complete: five opening statements, each researched independently. Rounds 2–3, link checking, fact-checking and the final write-up did **not** run.

## Files

| File | What it is |
|---|---|
| `00-context.md` | The brief: the original idea, how the XZ attack worked, the first critique, prior art, questions Q0–Q10, the five roles, the rules |
| `01-round1-openings.md` | The five opening statements, readable: thesis, positions, architecture, ~100 proposed links, risks |
| `01-round1-openings.json` | The same data, used to resume the workflow without redoing round 1 |
| `xz-guard-debate.workflow.js` | The whole debate as a Claude Code workflow. It skips round 1 when given the JSON |

## Urgent: check this first

The Skeptical Judge found public information (**not independently verified**) that **TuniHack 12.0 is a 24-hour build on 28–29 Nov 2026, for teams of 3–5, with the theme revealed at 09:30 on 28 Nov**. If that is true, the hackathon is running now:

- Don't spend hours on more debate. Build the MVP sketched at the end of this file.
- The judge's biggest risk is **fit with the theme**, not the code. Check that this idea matches the announced theme before building.

## Where round 1 landed

All five debaters reached these conclusions independently.

**The product:** a **release-integrity gate**, not a test-file classifier. It asks two questions:
1. Does what ships match what was reviewed?
2. Does the build consume opaque data (files nobody can read or explain)?

**What happens to each part of the original idea:**

| Part of the idea | Verdict (5/5) | What it becomes |
|---|---|---|
| (a) Embed all test files | **Drop** as a detector | Embeddings of compressed or encrypted blobs are noise, and the attacker can re-key every release. Embed only text (build-script hunks, commit context) to find similar past cases |
| (b) Predefined injection vectors | **Change** | Versioned, unit-tested rules about provenance (where a file came from) and data flow ("non-source data → decode/decompress/tr/eval → compiled or executed artifact"), each with a measured false-alarm rate. Byte signatures survive only as regression tests |
| (c) Read beyond the hit | **Keep: "the best part of the idea"** | An investigator walks the evidence: which commits touched the file, which build step read it, what changed in the outputs. An LLM explains, and a machine checks every citation it makes. The LLM may **raise** a risk level but never **lower** one |
| (d) Confidence score | **Change** | A tier, **PASS / REVIEW / BLOCK**, plus an evidence list, plus a calibrated number such as "more suspicious than X% of clean releases" (a conformal p-value, measured against benign releases). Never a bare "97% hack" about a named maintainer |

**The checks (called invariants) an attacker can't cheaply dodge:**
1. **Tarball vs git:** every file in the release tarball is identical to the git tag, regenerable from it, or a known vendored version. In xz, `build-to-host.m4` existed only in the tarball. It reportedly claimed "serial 30" where gnulib's real file says "serial 3" (to verify).
2. **No build phase reads test data:** proven by tracing file access during the build, or by a "test-ablation rebuild": delete the test fixtures and rebuild. If the installed binaries change, the product depends on test data.
3. **Opaque-blob inventory:** every binary, compressed or high-entropy file needs an explanation: an in-tree generator, a test that reads it, or a maintainer allowlist. Flag blobs that change in commits touching no test code. Tools: Magika (file type vs extension), entropy, TLSH distance to the previous release.
4. **No silent new capabilities:** no new load-time or install-time hooks, network access or credential access, and no lost hardening, compared with the previous release (for example with malcontent diff).
5. **Publisher continuity:** the release identity and provenance stay continuous.

**Closest prior art:** Foreman (ICSE-NIER 2026). It flagged both xz fixtures using file access times and a hand-written spec, on xz only. Our edge: rules learned from clean builds or diffed between releases, the ablation rebuild, adapters for other ecosystems, and running on the consumer side.

**Business (draft):**
- **Model:** open-core. A free CLI and GitHub Action for maintainers, plus a paid self-hosted tier with a local LLM and audit-ready evidence packs.
- **Beachhead:** C/C++ and embedded supply chains (autotools, CMake, Yocto/Buildroot), which incumbents skip.
- **Revenue driver:** EU Cyber Resilience Act due-diligence evidence (Art. 13(5)). The buyers are EU-market manufacturers and their Tunisian engineering subcontractors, before the main obligations apply on **11 Dec 2027** (to verify).
- **Don't** fight Socket or Aikido on npm malware.

**Still disputed (round 2 would settle these):**
1. **MVP:** static checks only, with no build (Judge), vs build tracing plus the ablation rebuild (Platform, ML).
2. **Scope:** XZ-style only, vs wider release integrity covering the 2025–26 npm attacks (Red Team), vs a C/C++/embedded beachhead (Business).
3. **First deployment:** consumer-side gates, meaning distros and enterprise ingest, because in xz the attacker *was* the release manager (Platform). The other option is a maintainer-side Action as the adoption funnel.
4. **The number:** a conformal p-value always (ML, Judge), vs show a number only after published calibration (Business).
5. **Rules:** learned from clean builds (ML), vs hand-written versioned rules.

**Debater claims to fact-check before using them in a pitch:**
- TanStack, 11 May 2026: 84 malicious versions with valid SLSA provenance
- Socket's $1B valuation (May 2026)
- the nx, Axios and "ChainDrop" attacks of 2025–26
- Foreman being "177 lines of Python"
- CRA dates: reporting from 11 Sep 2026, main obligations from 11 Dec 2027
- Scorecard's Binary-Artifacts check not covering data fixtures
- the xz m4 "serial 30" vs "serial 3"

## How to continue: pick one

### Option A: Claude Code with the Workflow tool (most thorough, most tokens)

1. Copy this folder into a project on the other machine or account.
2. Open Claude Code there and send:
   > Use a workflow. Read README.md and 00-context.md. Run the Workflow tool with scriptPath `xz-guard-debate.workflow.js`, passing the parsed contents of `01-round1-openings.json` as `args` (an object with an `openings` array) so it skips round 1. Save the returned `final` text as `02-recommendation.md`.
3. **Cost warning:** about 30 more agents remain: 5 rebuttals, a moderator, 5 votes, about 13 link-check batches for ~100 links, fact-check batches, a writer, a critic and a reviser. Round 1 plus our chat used most of a Pro 5-hour window. Use a bigger plan, start right after a reset, or cut cost first:
   - change `RES_CAP = 120` to `40`
   - delete the `Critique` step
4. The script tells agents not to read `D:/Projects 2026/TuniHack 12.0`. Edit that path in `NO_FILES` if your folder differs.

### Option B: claude.ai chat or any LLM with web search (cheapest)

Upload `00-context.md` and `01-round1-openings.md`, turn on web search, and paste:

```text
You are running the rest of a design debate. The attached 00-context.md is the brief. 01-round1-openings.md holds five opening statements written independently by: Red Team, ML Engineer, Platform Architect, Business Strategist, Skeptical Judge. Do these steps in order and show each one:

1. Round 2, rebuttal. For each role, in its own voice: attack the 3-5 weakest claims of the OTHER roles with evidence, concede where another role is more right, and give a revised recommendation (max 250 words per role).
2. Moderator. List (a) what all five now agree on and (b) 6-10 decisions still disputed, each with 2-4 options. Include: MVP scope (static only vs build tracing), scope (XZ-style only vs wider release integrity), first customer segment, deployment form, local vs hosted LLM, and the score method.
3. Round 3, vote. Each role votes on each decision with a one-line reason. Show a table: decision | votes | winner.
4. Fact-check. Open and check every link you will keep, and every dated or numeric claim (incidents, valuations, regulation dates, paper claims). Drop or mark anything you cannot confirm.
5. Final recommendation in plain English, with these sections: (0) If I were you: the product in one sentence, and what happens to each of the 4 parts of the original idea; (1) decisions table; (2) threat model and non-goals; (3) architecture: ASCII diagram plus a component table; (4) specifications: functional requirements, signal catalogue (signal | why hard to dodge | how computed | false-positive sources | weight), score method with thresholds and a JSON output example, interfaces (CLI, GitHub Action YAML, API), tech stack; (5) building blocks: project | link | which part | how to use | licence; (6) 24-hour hackathon MVP: scope, cut list, team split for 3-5 people, time plan, demo script, success metrics, fallback; (7) roadmap with exit criteria; (8) Business Model Canvas, all 9 blocks, plus competitors, why now, pricing, first 3 customers, grants; (9) risks; (10) evaluation plan; (11) open questions.

Rules: never invent links, numbers or quotes. Label estimates as estimates.
```

### Option C: as a team, with no AI cost (fits a live hackathon)

Each teammate takes one role and reads that role's section in `01-round1-openings.md`. Spend 10 minutes arguing the five disputed points above, vote, and start building.

## If the hackathon is running now: a 24-hour MVP drafted from round 1

This is my summary of round 1, not a debated result.

- **Input:** an autotools/C release tarball, its git tag, and the GitHub release metadata.
- **Check 1, tarball vs tag:** list files that exist only in the tarball. Compare vendored m4 files with upstream gnulib/autoconf-archive (serial number and content hash).
- **Check 2, opaque blobs:** Magika type vs file extension, entropy, whether any test references the file, whether a generator script exists, and whether it changed in a commit touching no test.
- **Check 3, build-script hunks:** rules for extraction tricks (`tr` / `xz -d` / `head -c` / `eval` pipelines, and grepping the tree for a marker instead of naming a path). A local LLM explains each hit, with citations that are checked.
- **Output:** PASS/REVIEW/BLOCK, an evidence list, and "more suspicious than X% of N clean releases" (a baseline from 20–50 clean autotools releases; the number is an estimate to tune).
- **Demo:**
  1. xz 5.4.6 → PASS
  2. xz 5.6.0 → BLOCK, with cited evidence
  3. several clean autotools projects → PASS, showing the measured false-alarm rate
- **Safety:** handle the backdoored xz tarballs only inside a throwaway VM or container. Never build or install them on a real machine.
