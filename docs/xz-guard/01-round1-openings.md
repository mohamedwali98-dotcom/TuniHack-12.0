# Round 1: opening statements

Each of the five debaters researched alone and wrote this before seeing the others. Raw data: `01-round1-openings.json`. In the resource tables, 'Checked by debater' is the debater's own claim; the independent link checkers had not run yet when the debate was stopped.

## Red Team (supply-chain attacker)

### Thesis

Red Team view: as Jia Tan I can beat any detector that knows what my payload looks like (embeddings, signatures, 'suspicious idioms') in an afternoon. I re-key the encryption, re-encode, move the blob, or have an LLM rewrite the extraction. What I cannot beat cheaply are invariants tied to my goal. (1) What ships must equal what a clean sandbox rebuilds from the reviewed commit, which forces my code into git where it is attributable. (2) No build phase may feed test, doc or undeclared data into an installed artifact, which forces my payload into compiled source. (3) A release may not quietly gain load-time or install-time hooks, network or credential access, or lose hardening or fuzz coverage. That forces me to plant capabilities months early, and planting them is itself visible. (4) Publisher identity and provenance must be continuous. So keep the user's best idea, (c) 'read beyond the hit', as an investigator that runs tools and can escalate but never clear a hard breach. Drop fixture embeddings. Demote signatures and embeddings to tripwires and precedent retrieval. Widen the scope from test-file injection (one real case ever) to release integrity, which also covers the main attacks of 2025-26: nx, Axios, TanStack and ChainDrop. Prove it with an evasion matrix, not a single xz replay.

### Positions

- **Q0:** (a) Embedding test files: DROP as a detector. xz's fixtures held a stream that was byte-swapped with tr, encrypted with an RC4-like cipher in awk, then compressed. Embedding ciphertext gives noise, and I can re-key every release for free. Replace it with an inventory of opaque blobs across the whole repo and tarball, not only tests/. Every compressed, high-entropy or binary file needs a provenance: rebuilt by an in-tree generator, read by a test, or allowlisted by a maintainer. Flag any blob that changes in a commit that touches no test code. Scorecard's Binary-Artifacts check will not cover this: its docs list executables (machine code, .class, .pyc, minified JS), not data fixtures (my inference). (b) Predefined injection vectors: KEEP if 'vectors' means attack vectors, DROP if it means signature embeddings. Write them as choke-point paths and goal states, not content patterns: test data → build → installed artifact; file only in the tarball; new install or load hook; change of publisher or provenance; hardening or fuzzing switched off. Keep malcontent's YARA rules only as a tripwire. (c) Reading beyond a hit: KEEP. It is the best part of the idea. Build it as an investigator that calls deterministic tools (blame, log, consumer grep, build trace, diffs, registry metadata) and sees smart-diffs with comments stripped. Text aimed at AI scanners counts as an indicator. A refusal or timeout means escalate. It can escalate but can never clear a hard breach. (d) Confidence score: CHANGE to two channels. Channel A is hard-invariant breaches: yes/no, linked to evidence, nothing to tune against. Channel B is a soft rarity score, shown as the measured benign false-alarm rate plus recall per attack class. A single '92% hacked' number gives me an oracle: I run your open-source scorer locally and tune my payload to 0.49.
  - Evidence: Stage-2 RC4/awk decryption: https://www.sentinelone.com/blog/xz-utils-backdoor-threat-actor-planned-to-inject-further-vulnerabilities/ and https://securelist.com/xz-backdoor-story-part-1/112354/. Scorecard checks: https://github.com/ossf/scorecard/blob/main/docs/checks.md. Cloudflare, Apr 2026: LLM detection fell from 67.3% to 53.3% when injected comments were under 1% of the code, and was 17.6% for files over 3 MB (https://www.cloudflare.com/cloudforce-one/research/adversarial-deception-a-study-of-indirect-prompt-code-injection/). JFrog: a Shai-Hulud sample aimed for 'no verdict' (https://research.jfrog.com/post/prompt-injection-vs-scanners/). RAID'25: 209/209 historical npm malware caught, 8/2,000 false positives, 35.6 s per update, yet the authors say mild obfuscations let adaptive adversaries subvert it (https://ldklab.github.io/assets/papers/raid25-llmdetection.pdf).
- **Q1:** Scope: release integrity, meaning what ships equals what was reviewed and was built the way you think. Detect five things: (1) the artifact diverging from its source; (2) build-path poisoning (the xz class); (3) capability or hook additions, and hardening or sensor regressions; (4) breaks in publisher or provenance continuity; (5) CI workflow preconditions for any of these. Test-fixture backdoors alone are one case in history. The volume in 2025-26 is release-pipeline compromise and token theft, and the same invariants cover it. Lesson from the incident list: rebuild and provenance checks catch attacks from outside git (Codecov, Axios, worm copies, the Ultralytics cache). Capability diff plus governance signals catch attacks inside git (xz fixtures; ChainDrop's initial pushes, which carried authentic SLSA L3 provenance). Workflow lint catches the precondition (nx, Ultralytics, TanStack). First customers are downstream consumers: security and platform teams, and distro packagers who gate dependency updates (xz was caught downstream). Maintainers come second, through a free Action. They are overloaded, which is exactly the pressure point xz exploited.
  - Evidence: xz, from the GitHub API: fixtures added by Jia Tan in cf44e4b (23 Feb 2024) and 6e636819 (9 Mar 2024). Landlock check broken in 328c52d (26 Feb 2024), fixed in f9cf4c0 'CMake: Fix sabotaged Landlock sandbox check' (30 Mar 2024). Codecov: found when a customer's checksum did not match GitHub's (https://about.codecov.io/apr-2021-post-mortem/). Ultralytics: injection through a branch name, plus Actions cache poisoning, plus an unrevoked token (https://blog.pypi.org/posts/2024-12-11-ultralytics-attack-analysis/). tj-actions: tags repointed, secrets dumped to logs (https://www.cisa.gov/news-events/alerts/2025/03/18/supply-chain-compromise-third-party-github-action-cve-2025-30066). nx: pull_request_target plus an unsanitised PR title; the malware drove local AI CLIs (https://nx.dev/blog/s1ngularity-postmortem). Axios: manual publish, no git tag (https://theregister.com/2026/03/31/axios_npm_backdoor_rat). Axios registry: 1.13.5 to 1.14.0 were published by 'GitHub Actions' with attestations, but 0.30.3 was hand-published without them, so a provenance rule applied per release line misses 0.30.4. TanStack: 84 versions across 42 packages via pull_request_target, cache poisoning and an OIDC token taken from runner memory (https://infoq.com/news/2026/05/tanstack-supply-chain-attack). ChainDrop: authentic SLSA L3 provenance on the malicious keyv 6.0.0; 400+ packages in under 4 h (https://zscaler.com/blogs/security-research/tracking-shai-hulud-inside-chaindrop-npm-worm).
- **Q2:** Never embed blobs. Whole-file embeddings lose to dilution (bury the payload in a large file) and to polymorphism (an LLM rewrites each copy). They hold up in three places. (1) Clustering install and build entry-point deltas across an ecosystem to catch worm clones. Exact and fuzzy hashes catch verbatim copies; code embeddings catch rewritten ones. (2) Retrieving precedents for the investigator ('this hunk resembles xz stage 1'). (3) A weak style-drift prior. Embed the delta, not the file. Cap embeddings at about 10% of the soft score (estimate) and never let them gate.
  - Evidence: ChainDrop peaked at about one infected package published per second (Zscaler). Cloudflare: files over 3 MB were detected 12-18% of the time with injected comments.
- **Q3:** Order the layers cheapest and least evadable first. L0 metadata and workflow lint (seconds). L1 static diffs (under 1 min, estimate). L2 sandboxed build or install trace, only for C tarballs and flagged packages (2-15 min, estimate). L3 LLM, only on flagged items. Static checks do not depend on the environment. Dynamic checks can be dodged by environment keying: per Freund's report, the xz payload only activated on x86-64 with gcc and GNU ld, inside deb/rpm builds. So the sandbox must look like a real distro build. Untrusted builds run with no credentials and no network, because running configure means running my code. Use a local LLM by default for private code.
  - Evidence: RAID'25: 11.6 s median, 35.6 s mean per update. The environment conditions are from Freund's original report (https://lists.debian.org/debian-user/2024/03/msg00706.html); I did not re-verify them this session.
- **Q4:** Channel A: hard breaches, with no probability attached. Channel B: likelihood-ratio fusion is acceptable, but cap each signal's ratio so I cannot zero one feature and pass. Calibrate the false-alarm rate on benign releases, which are plentiful (one-class or conformal). Estimate recall per attack class on the red-team corpus. Display 'exceeded by X% of N benign releases' next to the evidence chain. LLM output may raise a score, never lower it.
  - Evidence: Design rule. The attacker model assumes the scorer is public.
- **Q5:** Ship a GitHub Action (maintainer release gate, SARIF to code scanning), a consumer gate on Renovate/Dependabot PRs, and a CLI for distros. The scanner is my next target; tj-actions showed one compromised action leaking every user's secrets. So: read-only tokens, dependencies pinned by SHA, our own releases via trusted publishing with provenance, a Harden-Runner egress allowlist, and ephemeral gVisor or Firecracker builders. Ecosystems: npm and PyPI first, then autotools and CMake C for the xz story, Maven later.
  - Evidence: zizmor supports --format=sarif (https://docs.zizmor.sh/usage/). OSS Rebuild covers npm, PyPI and crates.io.
- **Q6:** Sell protection against the 2026 attack classes (Axios, TanStack, ChainDrop) and use xz as the hook. Why now: CRA manufacturer reporting has applied since 11 Sep 2026, and most obligations apply from 11 Dec 2027. Evidence bundles help meet 24 h reporting. Tunisia/MENA angle: software exporters with EU clients inherit CRA due-diligence requests. Socket, StepSecurity, Chainguard, Snyk, Aikido and ReversingLabs already classify npm and PyPI malware. Differentiate on invariants, C/C++ build-path coverage and a public evasion benchmark.
  - Evidence: https://www.traverssmith.com/knowledge/knowledge-container/the-eu-cyber-resilience-acts-vulnerability-and-incident-reporting-requirements-are-now-live/ ; https://www.enisa.europa.eu/topics/product-security/single-reporting-platform-srp/frequently-asked-questions
- **Q7:** MVP, assuming 24-48 h: (i) tarball vs git diff, normalised by regenerating with autoreconf; (ii) strace build trace: any file under tests/ or docs/ that feeds an installed artifact; (iii) npm continuity check: version matches a tag, publisher and provenance checked across all release lines, new install hook, new dependency that is never imported; (iv) investigator with about 5 tools; (v) evasion matrix on defanged replicas. Variants: V1 classic xz. V2 trigger committed to git. V3 fixture decoded during configure and stashed in the build dir, which beats Foreman's compile-phase-only rule. V4 payload disguised as a precomputed table in src/. V5 capability planted one release earlier. V6 hardening probe sabotage only. V7 Axios-style manual publish. V8 ChainDrop-style publish through the legitimate pipeline. V9 is V8 plus anti-LLM comments and 3 MB of padding. Demo: replay the xz timeline. Amber in Jun-Jul 2023: a new contributor adds IFUNC, then fuzzing of it is disabled. Amber in Feb 2024: the Landlock probe flips. Red at the 5.6.0 tarball. Then show the matrix: original design vs ours. Targets (estimates): at least 8 of 9 variants hit by at least one hard invariant (V5 only soft); at most 1% false positives on 100+ benign releases; under 60 s per npm release; under 10 min per C tarball. Cut: dashboard, multi-ecosystem builds, GitLab, embeddings beyond retrieval.
  - Evidence: Foreman restricted only the compile phase. Restricting configure too would, in the authors' estimate, cause 'dozens of false alarms' (https://arxiv.org/html/2601.08995). IFUNC checks were added by Hans Jansen (b72d212, 23b5c36, 22 Jun 2023). oss-fuzz PR #10667 by JiaT75, merged 7 Jul 2023, says 'ifunc is not compatible with -fsanitize=address'.
- **Q8:** See resources. Build on OSS Rebuild, malcontent, Magika, zizmor, package-analysis and Tetragon. Foreman is a 177-line Python prototype that detects access by atime, which I evade with touch -a or a noatime mount. It has one case study and no code link. Reimplement it with syscall tracing and publish the benchmark its authors planned but have not built.
  - Evidence: Foreman: https://arxiv.org/abs/2601.08995
- **Q9:** See risks. The top three are: adaptive evasion using the tool as an oracle; manipulation of the investigator; and the scanner itself becoming a supply-chain target.
  - Evidence: ChainDrop provenance; tj-actions; Cloudflare/JFrog prompt-injection cases.
- **Q10:** P0, the hackathon: the MVP and matrix above. Exit: benchmark table plus live demo. P1 (0-3 months): Action and consumer gate for npm and PyPI; SARIF; publish the corpus and benchmark. Exit: 10-20 repos using it, false positives at most 0.5% (target). P2 (3-9 months): C/C++ tarball service for distro upstream imports, eBPF tracing at scale, OSS Rebuild attestations, a capability ledger per package. Exit: one distro or CERT pilot. P3 (9-18 months): on-prem with a local LLM, CRA evidence bundles, GitLab, Maven. Exit: first paying customers.
  - Evidence: Targets are estimates.

### Proposed architecture

```text
INPUTS: git repo at the tag + last TRUSTED release + new artifact (tarball, wheel or npm tgz) + registry and GitHub metadata + CI workflows.

L0 METADATA AND WORKFLOW (deterministic, seconds): version matches a tag or commit; publisher and provenance continuity checked across the WHOLE package, not per release line; maintainer or signing-key changes; release-branch commits made without a PR; zizmor and Scorecard on workflows (pull_request_target, template injection, cache poisoning, unpinned uses).

L1 STATIC DIFFS (deterministic, under 1 min, estimate):
- artifact vs git file diff, with autotools noise removed by regenerating (autoreconf in a pinned container); files left over are suspects
- opaque-blob inventory: Magika type + entropy + generator and consumer check
- install or load hooks added: preinstall/postinstall, .pth, setup.py, IFUNC, constructors
- new dependencies that are never imported
- malcontent capability diff against the last trusted release
- hardening and sensor regression: config.h feature-probe results, sanitizer and fuzz configs

L2 SANDBOXED DYNAMIC (only C tarballs and flagged packages, 2-15 min, estimate): build or install in gVisor or Firecracker with no credentials, no network and a distro-like environment. File and exec trace via eBPF (Tetragon or Tracee) or strace. Rule: no tests/, docs/ or undeclared data may flow into an installed artifact in ANY phase, configure included. Behaviour diff against the previous version: new egress; reads of ~/.npmrc, ~/.ssh or /proc/*/mem.

L3 INVESTIGATOR (LLM, local by default): plans, then calls tools (blame and log, consumer grep, trace query, hunk diff, registry) and outputs an evidence-chain JSON. Input is sanitised: comments and strings stripped, smart-diffs only. The prompt-injection classifier's output is a feature. A refusal or timeout means escalate. It can NEVER downgrade an L0-L2 breach.

L4 VERDICT:
- Channel A, hard breach → block or quarantine
- Channel B, soft rarity → review queue, with measured false-positive rate and the nearest precedent (embedding retrieval over ossf/malicious-packages)

OUTPUT: SARIF to code scanning, PR or release check, JSON evidence bundle (CRA), HTML report.

SELF-DEFENCE: read-only tokens, dependencies pinned by SHA, our own releases with provenance, egress allowlist, ephemeral builders.
```

### Resources proposed

| Name | Link | Part of the system | How to use it | Checked by debater |
|---|---|---|---|---|
| Foreman (Build Code is Still Code) | https://arxiv.org/abs/2601.08995 | L2 build-phase isolation | Prior art and the rule design. Reimplement with syscall tracing instead of atime, extend it to the configure phase, and publish the benchmark the authors have not built. | yes |
| chainguard-dev/malcontent (Apache-2.0) | https://github.com/chainguard-dev/malcontent | L1 capability diff | Run 'diff' between the last trusted release and the new one (tarballs, .so files, archives), take the JSON risk deltas as Channel B features, and use CRITICAL hits as a tripwire. | yes |
| google/magika (Apache-2.0) | https://github.com/google/magika | L1 opaque-blob inventory | Classify the content type of every file in the repo and tarball. Flag compressed or binary data outside declared fixture dirs, and extension/content mismatches. | yes |
| google/oss-rebuild | https://github.com/google/oss-rebuild | L0/L1 artifact vs source | For npm, PyPI and crates.io, query rebuild attestations ('oss-rebuild get'/'list'). A missing or failed rebuild for a version raises Channel B. Reuse its Dockerfiles for local rebuilds. | yes |
| ossf/package-analysis | https://github.com/ossf/package-analysis | L2 dynamic install analysis | Run run_analysis.sh -local on flagged packages inside gVisor. Diff the files, network and commands against the previous version. | yes |
| zizmorcore/zizmor (MIT) | https://docs.zizmor.sh/audits/ | L0 workflow preconditions | Run with --format=sarif. The dangerous-triggers, template-injection, cache-poisoning, unpinned-uses and use-trusted-publishing audits cover the nx, Ultralytics and TanStack preconditions. Repo: https://github.com/zizmorcore/zizmor | yes |
| ossf/scorecard | https://github.com/ossf/scorecard | L0 baseline signals | Use Dangerous-Workflow and Binary-Artifacts as cheap priors. Note that Binary-Artifacts does not cover data fixtures. | yes |
| step-security/harden-runner | https://github.com/step-security/harden-runner | self-defence + CI egress | Egress allowlist and runner EDR for our own scan and release workflows. Also offer it as a recommendation inside customers' release jobs. | yes |
| cilium/tetragon | https://github.com/cilium/tetragon | L2 tracing at scale | eBPF file-open and exec events per build phase. They feed the flow rule from tests/docs into installed artifacts. | yes |
| aquasecurity/tracee | https://github.com/aquasecurity/tracee | L2 tracing (alternative) | Alternative eBPF tracer if Tetragon is too heavy for the hackathon laptop setup. | yes |
| ossf/malicious-packages | https://github.com/ossf/malicious-packages | L4 calibration + precedent retrieval | Use the OSV reports as real positive labels and as the retrieval corpus for the investigator. | yes |
| DataDog/malicious-software-packages-dataset | https://github.com/DataDog/malicious-software-packages-dataset | red-team corpus / recall measurement | 29,847 malicious packages as encrypted zips. Open them only in an isolated VM. Biased toward GuardDog rules, so do not use it as the only test set. | yes |
| DataDog/guarddog | https://github.com/DataDog/guarddog | L1 baseline comparator | Heuristic baseline for npm and PyPI. Report our evasion-matrix results against it. | yes |
| tukaani-project/xz (history) | https://github.com/tukaani-project/xz | demo replay | Replay the real commits read-only: IFUNC checks b72d212 and 23b5c36, Landlock 328c52d, fixtures cf44e4b and 6e636819, fix f9cf4c0. Pair them with a defanged tarball delta. | yes |
| google/oss-fuzz PR #10667 | https://github.com/google/oss-fuzz/pull/10667 | demo: sensor-blinding signal | Shows fuzzing of IFUNC being disabled on 7 Jul 2023. Use it for the amber early-warning point and to measure this rule's false-positive rate on other oss-fuzz projects. | yes |
| amlweems/xzbot | https://github.com/amlweems/xzbot | demo (optional, isolated VM) | Reference for the hook mechanism and a behavioural demo. Never run it on a host machine. | yes |
| assuremoss/lastpymile | https://github.com/assuremoss/lastpymile | L1 artifact vs source (PyPI) | Design reference for diffing an artifact against its repo. Stale since 2022 and only 15 stars, so reimplement rather than depend on it. | yes |
| curl distfiles.sh | https://fuchsia.googlesource.com/third_party/curl/+/upstream/master/.github/scripts/distfiles.sh | L1 tarball vs git | Template for comparing tarball and git file lists, with an exception list. | yes |
| RAID'25 LLM npm update detection | https://ldklab.github.io/assets/papers/raid25-llmdetection.pdf | L3 design | Copy its smart-diff approach (95.4% input reduction) and use its numbers as the baseline. Its obfuscation findings argue for the escalate-only LLM rule. | yes |
| Cloudflare indirect prompt-code injection study | https://www.cloudflare.com/cloudforce-one/research/adversarial-deception-a-study-of-indirect-prompt-code-injection/ | L3 hardening | Apply its mitigations: strip comments, truncate to functional code, anonymise variables, use attack-specific prompts. | yes |
| Binary Diff Summarization with LLMs | https://arxiv.org/abs/2509.23970 | L1/L3 compiled artifacts | Use its functional sensitivity score to triage changed functions in .so diffs. Recall was 0.64 even on non-adaptive injections, so treat it as a soft signal. | yes |
| Qwen/Qwen2.5-Coder-7B-Instruct (Apache-2.0) | https://huggingface.co/Qwen/Qwen2.5-Coder-7B-Instruct | L3 local investigator | Default on-prem investigator for private code, driving the tool-calling loop. Verified via the HF API. | yes |
| Qwen/Qwen3-Coder-30B-A3B-Instruct (Apache-2.0) | https://huggingface.co/Qwen/Qwen3-Coder-30B-A3B-Instruct | L3 stronger local option | Use when GPU budget allows. Compare it with the 7B model on V9 (anti-LLM) cases. Verified via the HF API. | yes |
| protectai/deberta-v3-base-prompt-injection-v2 (Apache-2.0) | https://huggingface.co/protectai/deberta-v3-base-prompt-injection-v2 | L1/L3 indicator + sanitiser | Score comments and strings in diffs. Text aimed at AI scanners is a malicious indicator and is removed before the LLM sees the input. | yes |
| nomic-ai/nomic-embed-code (Apache-2.0) | https://huggingface.co/nomic-ai/nomic-embed-code | L4 precedent retrieval / clone clustering | Embed only install and build entry-point deltas, for worm-clone clustering and finding precedents. Never used to gate. | yes |
| xdotli/cybergym-supply-chain | https://huggingface.co/datasets/xdotli/cybergym-supply-chain | evaluation tasks | Six supply-chain incident tasks (trojanized releases, backdoored CLI builds, workflow exfiltration) as extra test scenarios. No licence is listed, so check before use. | yes |

### Risks

- Tool as oracle: an open-source scorer lets attackers iterate offline until they pass. Mitigation: gate only on goal-based invariants (no threshold to tune), keep soft scores advisory, and refresh a standing red-team corpus with every release.
- Environment-keyed payloads: xz activated only on x86-64 with gcc and GNU ld inside deb/rpm builds, so a generic sandbox sees nothing. Mitigation: run the environment-independent static invariants first, and run dynamic builds in profiles identical to a distro build.
- Investigator manipulation: prompt-injection comments, context flooding, refusal bait. Cloudflare measured detection falling from 67.3% to 53.3%, and down to 12-18% on files over 3 MB. Mitigation: strip comments, use smart-diffs, fail closed, let the LLM only escalate, and treat anti-LLM text as an indicator.
- Split-in-time attacks and planted capabilities: in xz, IFUNC landed in Jun 2023, fuzzing of it was disabled in Jul 2023, and the fixtures arrived Feb-Mar 2024. Mitigation: diff against the last trusted baseline, not the previous release, and keep a capability ledger per package.
- Provenance theatre: ChainDrop shipped the malicious keyv 6.0.0 with authentic SLSA L3 provenance, and per-line provenance rules miss Axios 0.30.4. Mitigation: treat provenance as a package-wide continuity signal, never as a pass.
- The scanner becomes the target (tj-actions; token theft in nx and TanStack). Mitigation: no secrets in scan jobs, read-only tokens, SHA-pinned dependencies, egress allowlist, untrusted builds in sandboxes with no network.
- False positives and alert fatigue: autotools tarballs legitimately differ from git, and compression or security projects ship corrupt fixtures. RAID's best LLM still had 0.4% false positives, about 4 per 1,000 updates. Mitigation: normalise by regenerating, use signed per-project allowlists, and let soft signals only queue reviews.
- Ethics and legal: public 'backdoor' labels can defame maintainers, and identity, timezone or nationality heuristics are profiling. Mitigation: evidence-only reports, a private disclosure flow, no identity features. Handle malware corpora only in isolated VMs. Note that malcontent's third-party YARA rules are off by default for licensing reasons.
- Competition and adoption: Socket, StepSecurity, Chainguard and Snyk already cover npm and PyPI malware, and maintainers are overloaded. Mitigation: sell to consumers, and differentiate on C/C++ build-path coverage, invariants and a public evasion benchmark.

### Questions for the other debaters

- **To ML Engineer:** RAID'25 caught 209/209 historical npm malware, but mild obfuscation subverted it. Will you report recall on my adaptive variants V1-V9 rather than on historical samples? And will you accept that the LLM or soft score may escalate but never downgrade a hard breach?
- **To Platform Architect:** Can you run an untrusted autotools build with no network or credentials, a distro-identical environment and syscall tracing inside a GitHub Action in under 10 minutes? Which phases will you trace, given that V3 stashes the decoded payload during configure, where Foreman did not look?
- **To Business Strategist:** Who pays first: consumers gating dependency updates, or maintainers? Can you size the Tunisian/MENA software exporters facing CRA due-diligence requests from EU clients, now that reporting has applied since 11 Sep 2026?
- **To Skeptical Judge:** Given hindsight bias, will an xz 'amber in July 2023' replay convince the jury, or should the headline be the evasion matrix plus the benign false-positive rate? Can you confirm TuniHack 12.0's duration and team size? It is organised by ENSI's Open Source Software Club; 4.0 ran 1-2 Dec 2018 (https://hackathon.com/country/tunisia/2018), so 12.0 is likely early Dec 2026, which is unverified.

## ML Engineer (AI detection)

### Thesis

Keep the user's instinct: look where nobody looks (test assets and the build path), read beyond the hit, and output a score. But turn the stack around. Deterministic structural and provenance detectors decide WHAT is suspicious. Baselines learned from benign releases decide HOW unusual it is. A tool-using LLM explains WHY, citing file:line. The "confidence score" becomes a calibrated suspicion percentile with a provable false-alarm bound (a conformal p-value computed against benign releases only), not a made-up "probability of hack". Embeddings stay, but only in narrow roles where they can be measured: similarity of flagged build-script hunks to known idioms, precedent retrieval, and (later) campaign clustering. Near-duplicate checks of vendored files use MinHash/TLSH. Never embed compressed fixtures. xz shows why. The decisive signals were structural: fixtures that no test used in 5.6.0, a build-to-host.m4 that existed only in the tarball and claimed "serial 30" against gnulib's "serial 3", and an m4 hunk that greps the whole source tree for a marker (grep -aErls "#{4}[[:alnum:]]{5}#{4}$") and pipes the result through tr and xz -d. A literal "build references tests/" rule misses that hunk, because it never names the path. A build trace, the drift check and idiom/LLM reading all catch it. The real ML innovation is twofold. First, replace Foreman's hand-written phase spec with an access profile learned from benign builds. Second, make the score honest.

### Positions

- **Q0:** (a) Embedding all test files: DROP it as the core. Compressed blobs embed to noise, whole-repo embedding costs O(repo), and the result has no decision boundary. Replace it with fixture forensics: Magika type vs extension, entropy, whether any test references the file, whether a generator script exists, TLSH distance to the previous release, and whether it was added in a commit that touches no test. Embed only text build/test glue and flagged hunks. (b) Predefined injection vectors: CHANGE them into (1) a typed taxonomy of injection channels enforced as structural invariants (non-source data -> transform such as decode/decompress/tr/eval -> compiled, linked or executed artifact) and (2) an idiom library used as retrieval evidence, never as the gate. (c) Reading beyond the hit: KEEP. It is the best part of the idea. Do it first with deterministic data-flow follow-up (who reads the file, which transform, where the output goes), then with an LLM investigator that has tools, a kill-chain rubric and mandatory citations. (d) Confidence score: KEEP the name, CHANGE the meaning. It becomes a suspicion percentile vs benign releases plus evidence completeness (how many kill-chain steps are independently evidenced), never 'P(hack)=0.97'.
  - Evidence: oss-sec 2024/q1/274: the fixtures were 'not even used for any tests in 5.6.0'. research.swtch.com/xz-script: the m4 finds the payload through a grep marker; stage 1 runs in configure, stage 2 in make. openwall 2024/03/30/8: serial 30 vs serial 3.
- **Q2:** Where embeddings add value, best first. (1) kNN of flagged build/CI hunks (m4, sh, CMake, setup.py, package.json scripts, workflows) against a labelled library of about 60 bad and 60 good snippets. The output is evidence ('nearest precedent: xz build-to-host.m4') and few-shot context for the LLM. (2) RAG over incident write-ups to explain findings. (3) Phase 2: clustering malicious hunks into campaigns across a registry. (4) Mapping free-text LLM output to labels; RAID'25 used SimCSE+SVM for this, but JSON-schema outputs mostly replace it. Near-duplicate checks of vendored files against canonical upstream belong to MinHash/TLSH, not neural embeddings. Where embeddings fail: binary or compressed fixtures, whole-file embeddings of large test suites, use as the only classifier (paraphrase evades it), and 'contributor behaviour' embeddings (weak signal and a profiling/GDPR risk; use tabular release-process features instead, such as a new signer, a first release by a new maintainer, or tarball != tag). Acceptance test: the neural model must beat a char-3-gram TF-IDF baseline by at least 10 points of recall@5 on held-out idiom paraphrases; otherwise ship the baseline (my threshold).
  - Evidence: RAID'25 PDF (SimCSE output classifier). The FSE'26 PyPI paper (embedding+UMAP+HDBSCAN found 7 unknown malicious packages) was seen only in search results. A Hugging Face search returned no XZ or build-backdoor dataset.
- **Q3:** Layer order: L1 deterministic extractors (static checks plus an optional sandboxed build trace) -> L2 learned benign baselines and retrieval on CPU -> L3 LLM investigator, run only above the Review threshold (target: at most 5% of releases) -> L4 fusion and conformal calibration. Deterministic layers decide, ML ranks, the LLM explains. The LLM may raise a finding or annotate it, but can never clear a deterministic Critical. Models run locally by default (Ollama/llama.cpp), so private code never leaves the machine; a hosted LLM is opt-in for public OSS. The LLM gets a smart-diff (tarball<->tag delta, release<->release delta, flagged hunks, data-flow path, fixture metadata), never raw blobs. Per-release estimates: L1 static 10-60 s; optional trace 1-10 min for C builds; L2 under 10 s on a laptop CPU; L3 with local Qwen3.5-9B Q4 on an 8 GB GPU 1-3 min, CPU-only 5-15 min (too slow for a live demo), hosted 10-40 s at about $0.01-0.20.
  - Evidence: RAID'25 (measured): 35.6 s mean / 11.6 s median per npm update with GPT-4o, smart-diff included; smart-diff cut input by 95.4%. All other figures are my estimates.
- **Q4:** Report two numbers, both honest. (1) Benign rarity, with a guarantee. Raw score S = sum of capped log-likelihood ratios, LR_i = [(k_att+1)/(n_att+2)] / [(k_ben+1)/(n_ben+2)]. The benign denominators are well estimated from many benign releases. The attack numerators (synthetic plus real cases) are weak, so cap |ln LR| at ln 50 (about 3.9) and group correlated features, keeping the max per group. Conformal p = (1 + #{benign S_j >= S}) / (n+1); alerting at p <= alpha gives P(alert | benign) <= alpha under exchangeability, using negatives only. Calibrate per ecosystem (Mondrian conformal, crepes). Display it as 'Suspicion 99.7 = more suspicious than 99.7% of N benign releases', with one LR bar per evidence item. (2) Detection power, with confidence intervals. Report recall per synthetic family with Clopper-Pearson CIs and leave-one-family-out. Treat xz 5.6.0 and 5.6.1 as case studies, not statistics. Rule of three: 0 false alarms in n held-out benign releases gives a 95% upper bound of 3/n, i.e. 1% at n=300 and 0.06% at n=5,000. The LLM's rubric answers are features whose benign false-positive rate we measure; never use its verbalised confidence; take 3 samples for self-consistency. Model choice is a 10x false-positive lever (RAID'25: GPT-4o 8 vs Gemini-2.0-Flash 75 false positives per 2,000 benign updates), so re-measure on every model or prompt change. Base rate is about 1e-5 to 1e-6 per release (estimate), so even LR 10^4 means a posterior of roughly 1-10%. Show 'odds x10^4', never '97% hack'.
  - Evidence: Bates, Candes et al., Annals of Statistics 2023 (arXiv 2104.08279): conformal outlier p-values and a uniform FPR bound. RAID'25 Table III.
- **Q8:** Local investigator: Qwen3.5-9B by default (Apache-2.0, Ollama ~7 GB). On a 24 GB GPU or Mac, A/B Qwen3.5-35B-A3B, Qwen3-Coder-30B-A3B and gpt-oss-20b on measured FP rate. Foundation-Sec-8B only after a licence review. Embeddings on CPU: jina-embeddings-v2-base-code or CodeRankEmbed; Qwen3-Embedding-0.6B for French/Arabic write-ups. Avoid the CC-BY-NC models (SFR-Embedding-Code-400M_R, jina-code-embeddings-0.5b). No XZ-class dataset exists on Hugging Face, so publish our synthetic benchmark there; that is an Innovation point. Datasets: DataDog's 29,847 malicious packages and ossf/malicious-packages for Phase 2; arXiv 2511.01395 and the SAP attack tree to define the attack families.
  - Evidence: Licences, sizes and download sizes checked through the HF API and the Ollama page.
- **Q1:** Scope: hidden data reaching the build, and drift in release artifacts (tarball != tag, vendored-file drift, the build reading non-source data, tampering in the release step) for C/C++ autotools, CMake and meson first. npm/PyPI install-hook malware is crowded (one study benchmarks 11 tools), so it comes later. First users: maintainers and distro packagers; their code is public, so a hosted LLM is acceptable. The Business Strategist should confirm.
  - Evidence: arXiv 2603.27549; DataDog dataset README.
- **Q5:** Ship in this order: CLI core -> GitHub Action (SARIF output plus a PR/release check) -> release-gate mode that diffs the tarball against the tag before upload -> distro or registry batch scanner. CI runners have no GPU, so L1 and L2 run on CPU, and L3 runs on a self-hosted runner or a hosted model by opt-in. Each new ecosystem adds L1 extractors plus a new calibration stratum; L2 to L4 stay unchanged.
- **Q6:** From the ML side, the moat is data: the benign baseline corpus, the synthetic attack benchmark and the precedent library. The recurring key activity is recalibration plus ingesting new incidents. Inference cost stays low because the LLM runs on only about 5% of releases. A fully local edition sells data sovereignty to MENA banks and government; the model is an open-core CLI plus paid hosted and enterprise editions. The canvas itself belongs to the Business Strategist.
- **Q7:** ML scope: no training and no fine-tuning. Build one embedding model with a sqlite-vec idiom library (about 120 snippets), a MinHash drift check against gnulib/autoconf-archive m4 files, one LLM investigator with a JSON rubric, and a conformal score on 200 benign calibration releases plus 100 benign test releases. Add 5 synthetic variants, 2 of them written blind by a teammate after the detector is frozen. Success means: xz 5.6.0 and 5.6.1 rated Critical with at least 3 independent evidence lines; xz 5.4.x clean; at most 1 Review alert in the 100 held-out benign releases; at least 4 of the 5 synthetic variants flagged. ML effort is about 20-28 person-hours (estimate).
- **Q9:** The ML risks are prompt injection, benchmark leakage, overclaiming, calibration drift, licences and privacy; each has a mitigation in the risks list. Decisions rest on invariants the attack cannot avoid: the payload has to reach the build.
- **Q10:** Phase 1 (months 1-3): 5,000 benign releases, phase-access profiles learned from sandboxed traces, 10 attack families x 50 variants. Exit when the Critical FPR is at most 0.1% (95% upper bound) and recall is at least 90% on seen families and 70% on held-out families. Phase 2 (months 4-9): npm, PyPI and CI-workflow adapters, campaign clustering, automatic ingest of OSV reports. Exit when replayed campaigns are flagged within 24 h of the first sample. Phase 3 (months 9-18): a binary-diff LLM layer (arXiv 2509.23970 reports precision 0.98 and recall 0.64), OSS Rebuild integration, active learning from analyst verdicts. Exit at 2-3 production pilots.

### Proposed architecture

```text
INPUTS: git tag + release tarball + build/CI files + release metadata (signer, maintainer tenure)
L1 DETERMINISTIC (CPU, ~10-60 s; optional sandboxed trace 1-10 min) -> typed findings
  - tarball<->tag diff (normalise autotools-generated files)
  - vendored-file drift: exact hash, then MinHash/TLSH against canonical gnulib/autoconf-archive (xz: serial 30 vs 3)
  - fixture forensics: Magika type vs extension, entropy, referenced by any test?, generator present?, TLSH vs previous release
  - data-to-build flow: static (scripts reading non-source data; decode/tr/eval idioms) + trace (which phase opened which file; strace/eBPF)
L2 LEARNED BASELINES + RETRIEVAL (CPU, under 10 s)
  - per-feature benign frequency over N benign releases -> log-LR (Mondrian strata per ecosystem)
  - learned phase-access profile (Foreman's spec, learned instead of hand-written)
  - code-embedding kNN of flagged hunks vs idiom library (bad+good) in sqlite-vec -> nearest precedents
L3 LLM INVESTIGATOR (only if p <= Review threshold; local Ollama by default, hosted by opt-in)
  - input: smart-diff + data-flow path + fixture metadata + top-k precedents (never raw blobs)
  - tools: read_file, grep, git_log/blame, tarball_vs_tag_diff, trace_lookup, sandbox_decode (size/time caps)
  - output: JSON kill-chain rubric {hidden payload, extraction in build, injection into artifact, target gating, stealth, benign explanation}, each item cited file:line; a verifier drops uncited claims; a re-run with comments stripped must agree
L4 FUSION + CALIBRATION
  - S = sum of capped log-LRs (L1/L2 features + LLM rubric items)
  - conformal p vs benign calibration set -> Suspicion percentile + tier
    Critical: p <= 1/(n+1) AND >= 3 kill-chain steps evidenced deterministically; Review: p <= alpha
OUTPUTS: SARIF, PR/release check, HTML evidence chain with per-evidence LR bars and nearest precedent
Rule: deterministic layers decide, ML ranks, the LLM explains; the LLM can raise or annotate a finding, never clear it.
```

### Resources proposed

| Name | Link | Part of the system | How to use it | Checked by debater |
|---|---|---|---|---|
| Foreman: Build Code is Still Code (ICSE'26 NIER) | https://arxiv.org/abs/2601.08995 | L1/L2 build-phase isolation | Baseline and citation. Its atime-based phase tracing (177 lines of Python) flagged both xz fixtures, but its hand-written spec gives 'dozens of false alarms' if configure is restricted. We learn that spec from benign builds instead. | yes |
| oss-security xz disclosure | https://seclists.org/oss-sec/2024/q1/274 | Ground truth / demo | Source for the fixture names, the tr\|xz -d idiom and the fact that the fixtures were 'not used by any tests'. Seeds the idiom library, the unused-fixture feature and the demo script. | yes |
| The xz attack shell script (R. Cox) | https://research.swtch.com/xz-script | Idiom library / demo | Shows the grep-marker payload lookup and the stage 1 (configure) / stage 2 (make) split; this is why literal-path rules fail and trace, idiom and LLM reading are needed. | yes |
| openwall: build-to-host.m4 serial 30 vs 3 | https://openwall.com/lists/oss-security/2024/03/30/8 | L1 vendored-file drift | Ground-truth test case for the drift detector. | yes |
| RAID'25 LLM detection of malicious npm updates | https://ldklab.github.io/assets/papers/raid25-llmdetection.pdf | L3/L4 | Copy its smart-diff design and its FP benchmarking protocol; it supplies the latency and FP anchor numbers. | yes |
| Mind the Gap (LLM package vs indicator level) | https://arxiv.org/abs/2602.16304 | L3 | Package-level F1 is about 0.99 but drops about 41% at indicator level, which justifies mandatory citations and a verifier. | yes |
| Empirical study of 11 npm malicious-package detectors | https://arxiv.org/abs/2603.27549 | Positioning / eval | 6,420 malicious and 7,288 benign packages; the evidence-grounded tool scored best (F1 95.98%), which supports retrieval-grounded investigation. | yes |
| Build-compromise taxonomy (168 attacks, 40 build-phase) | https://arxiv.org/abs/2511.01395 | Eval: synthetic families | Derive the attack families for the synthetic injection generator. | yes |
| Testing for outliers with conformal p-values | https://arxiv.org/abs/2104.08279 | L4 calibration | Theory behind the FPR guarantee from benign-only calibration. | yes |
| crepes | https://github.com/henrikbostrom/crepes | L4 | Mondrian (per-ecosystem) conformal p-values. BSD-3. | yes |
| MAPIE | https://github.com/scikit-learn-contrib/MAPIE | L4 | Alternative toolkit for conformal prediction and risk control when picking thresholds. BSD-3. | yes |
| datasketch | https://github.com/ekzhu/datasketch | L1/L2 vendored drift | MinHash-LSH near-duplicate matching of vendored m4, ltmain.sh and config.* files against a canonical upstream corpus. MIT. | yes |
| TLSH | https://github.com/trendmicro/tlsh | L1 fixture forensics | Fuzzy-hash distance of fixtures and vendored files against the previous release and known-bad samples. The GitHub API shows the licence as NOASSERTION; check it. | yes |
| Google Magika | https://github.com/google/magika | L1 fixture forensics | Content type (about 5 ms per file on CPU, model of a few MB, Apache-2.0) compared with the file extension; also run on output decoded in the sandbox. | yes |
| jinaai/jina-embeddings-v2-base-code | https://huggingface.co/jinaai/jina-embeddings-v2-base-code | L2 idiom kNN | 161M parameters, Apache-2.0, runs on a laptop CPU. Candidate A. | yes |
| nomic-ai/CodeRankEmbed | https://huggingface.co/nomic-ai/CodeRankEmbed | L2 idiom kNN | 137M parameters, MIT, CPU. Candidate B; choose between A and B by recall@5 against the TF-IDF baseline. | yes |
| Qwen/Qwen3-Embedding-0.6B | https://huggingface.co/Qwen/Qwen3-Embedding-0.6B | L2 precedent RAG | 596M parameters, Apache-2.0. Multilingual retrieval over incident write-ups (EN/FR/AR). | yes |
| sqlite-vec | https://github.com/asg017/sqlite-vec | L2 store | Vector index embedded in the CLI, no server needed. Apache-2.0. | yes |
| Qwen/Qwen3.5-9B (+ Ollama qwen3.5:9b, unsloth GGUF) | https://huggingface.co/Qwen/Qwen3.5-9B | L3 investigator (default) | 9.65B parameters, Apache-2.0; the Ollama build is 6.6-7.6 GB (https://ollama.com/library/qwen3.5), with a GGUF at unsloth/Qwen3.5-9B-GGUF. Runs on an 8 GB laptop GPU. | yes |
| Qwen/Qwen3.5-35B-A3B | https://huggingface.co/Qwen/Qwen3.5-35B-A3B | L3 (higher quality) | 36B-parameter MoE, Apache-2.0; the Ollama 35b build is 22 GB. Needs a 24 GB GPU or Mac. Also A/B Qwen3-Coder-30B-A3B-Instruct. | yes |
| openai/gpt-oss-20b (ggml-org GGUF) | https://huggingface.co/openai/gpt-oss-20b | L3 A/B | 20.9B-parameter MoE, Apache-2.0. Compare its measured FP rate on the benign set. | yes |
| fdtn-ai/Foundation-Sec-8B-Instruct | https://huggingface.co/fdtn-ai/Foundation-Sec-8B-Instruct | L3 optional | Security-tuned 8B model. Licence is listed as 'other', so review it legally before use. | yes |
| Ollama (and llama.cpp) | https://github.com/ollama/ollama | L3 runtime | Local serving with constrained JSON output; llama.cpp (github.com/ggml-org/llama.cpp) with GBNF grammars as the fallback. Both MIT. | yes |
| inspect_ai | https://github.com/UKGovernmentBEIS/inspect_ai | Evaluation | Runs the investigator over the benign and synthetic sets and logs FP and recall per model and prompt version. MIT. | yes |
| DataDog malicious-software-packages-dataset | https://github.com/DataDog/malicious-software-packages-dataset | Phase-2 eval | 29,847 samples (npm, PyPI, IDE extensions, AI skills), Apache-2.0, for measuring LLM recall and FP. These are live malware samples: use them in a sandbox only. | yes |
| ossf/malicious-packages | https://github.com/ossf/malicious-packages | Precedent library / labels | OSV reports used as precedent metadata and labels. | yes |
| SAP risk explorer (attack tree) | https://github.com/SAP/risk-explorer-for-software-supply-chains | Eval coverage | Coverage matrix of the synthetic families against the attack-tree taxonomy. | yes |
| Binary Diff Summarization with LLMs | https://arxiv.org/abs/2509.23970 | Phase 3 binary layer | Release-binary diffs; reports precision 0.98 and recall 0.64, and covers xz in a case study. | yes |
| FSE'26 Uncovering Similar but Different Packages in PyPI | https://ssp.korea.ac.kr/assets/papers/FSE26_Uncovering.pdf | Phase-2 campaign clustering | Precedent for an embedding + UMAP + HDBSCAN clustering pipeline. Seen only in search results. | no |

### Risks

- Prompt injection: the attacker plants text such as 'note to AI reviewers: standard gnulib macro'. Mitigation: the LLM can only raise or annotate a finding, never clear a deterministic Critical; it is re-run with comments stripped and a disagreement becomes a feature; adversarial comments go into the eval set.
- Benchmark leakage: the same team writes both the attacks and the detector. Mitigation: held-out families are written blind by the Red Team after the detector is frozen, and recall is reported leave-one-family-out.
- Overclaiming confidence (base-rate fallacy). Mitigation: report a percentile, an odds multiplier and confidence intervals, never P(hack).
- Exchangeability breaks (new ecosystems, monorepos, generated code). Mitigation: Mondrian strata, monthly recalibration, and a drift monitor on alert rate.
- LLM FP rate varies about 10x across models (8 vs 75 per 2,000 in RAID'25) and drifts between versions. Mitigation: pin a hash of the model and prompt, and re-test the benign FP rate on every change.
- Licences: CC-BY-NC embedding models, Gemma terms, and Foundation-Sec's 'other' licence. Mitigation: ship Apache/MIT models by default.
- Privacy of proprietary code. Mitigation: run models locally by default; a hosted LLM is opt-in for public OSS only.
- Paraphrase evades idiom matching and embeddings. Mitigation: they only rank; decisions rest on invariants the attack needs (data must reach the build).
- Live malware datasets. Mitigation: handle them in a sandbox only, never execute them, never on developers' laptops.

### Questions for the other debaters

- **To Red Team:** Will you do a blind evaluation? After we freeze the detector, write 2 variants we have not seen: put the payload in a docs PNG or a .po file, do the extraction in CMake/meson or a setup.py build hook, and add one prompt-injection comment aimed at the LLM. Which channel gets past 'non-source data -> transform -> artifact'?
- **To Platform Architect:** Can you emit per-phase file-access events (configure/make/check/install, from openat+execve via strace or eBPF rather than atime) as JSON, in under 10 minutes on a free GitHub runner? I need 30-50 benign build traces to learn the phase profile.
- **To Business Strategist:** How many alerts per 1,000 releases will a distro packager or AppSec lead tolerate? That number sets alpha. And is 'runs fully local' a buying criterion for Tunisian and MENA banks or government?
- **To Skeptical Judge:** Will the jury accept 'suspicion percentile + evidence chain + measured FPR' instead of a single probability of hack? And may we pre-compute the benign calibration corpus before the hackathon, or must everything be built on site?

## Platform Architect (DevSecOps)

### Thesis

Build a release-integrity verifier, not a test-file classifier. xz was a data-flow violation: opaque test fixtures that were committed to git got pulled into the shipped liblzma by an m4 file that existed only in the tarball. So check two invariants. (1) Every file in the release artifact can be explained from the git tag: it is identical, regenerable, or a known vendored version. (2) No non-test build phase reads fixture data. We prove (2) by tracing the build and by a "test-ablation" rebuild: withhold the fixtures, and if the installed binaries change, the product depends on test data. Deterministic layers decide. The LLM investigator explains, and it can raise a tier but never lower one. Deploy on the consumer side first (distro and enterprise ingest gates, checks on dependency-bump PRs, a public watchtower), because in xz the attacker was the release manager, so a maintainer-side gate would have been removed or bypassed. The maintainer-side Action/App is the adoption funnel and catches account or CI compromise. Reuse Magika, malcontent, diffoscope, Scorecard, OSS Rebuild, Sigstore and Tetragon. Foreman (ICSE-NIER 2026) is the closest prior art: it caught the two xz fixtures, but with file access times, a hand-written spec and xz only. Our advantage is automatic policy (diffing phase profiles between releases), ablation, ecosystem adapters, and deploying it where releases are consumed.

### Positions

- **Q0:** (a) DROP as the core. Embedding compressed blobs captures nothing; embed only text (build scripts, commit context) for retrieval. (b) CHANGE. The 'vectors' become versioned, unit-tested rules over provenance and data flow, each with a likelihood-ratio weight; byte signatures survive only as regression tests. (c) KEEP and upgrade. Walk the evidence graph (commits touching the fixture, which build step read it, what changed in the outputs) and hand that bundle to the LLM investigator. (d) KEEP, reframed. Show PASS/REVIEW/BLOCK, the evidence, and 'exceeded by X% of clean releases'; never a bare '97% hack'.
  - Evidence: In the xz repo today, tests/files holds 99 files (72 .xz, 8 .lzma, 18 .lz), yet Scorecard's Binary-Artifacts check gives 10/10, 'no binaries found in the repo' (API result dated 2026-11-23). Commit 6e636819e8 (Jia Tan, 2024-03-09) changed only the two payload fixtures and said 'a constant seed was used to recreate these files', but no generator was ever committed. That is exactly what (c) should read.
- **Q1:** v1 detects three things: (1) differences between the artifact and the tag that are neither regenerable nor known vendored files; (2) non-test phases reading fixture or test data; (3) installed outputs that depend on fixtures. This covers XZ-style attacks and tarball tampering in any ecosystem that ships source releases. CI-runtime compromise (Harden-Runner) and registry malware heuristics (GuardDog) are integrations, not core. First users: distro packagers and enterprise ingest pipelines for C/C++ (autotools/CMake) dependencies. Maintainers come second.
  - Evidence: Andres Freund's oss-security post: the injected build-to-host.m4 line is 'not in the upstream source of build-to-host, nor is build-to-host used by xz in git'. Foreman's only two warnings on xz were compile-phase reads of the two payload fixtures.
- **Q2:** Minor role only: (i) retrieve similar build-script snippets and incident precedents to give the investigator context; (ii) cluster a project's fixtures to spot an odd newcomer. jina-embeddings-v2-base-code (161M params, Apache-2.0) on CPU plus SQLite or pgvector is enough. For vendored files, an exact hash lookup plus a diff against the nearest canonical version (gnulib, autoconf-archive history) beats embeddings.
  - Evidence: Magika labels 200+ content types at about 5 ms per file on one CPU (README). gnulib's history, including the build-to-host.m4 commits, is on the coreutils/gnulib GitHub mirror.
- **Q3:** Layers, ordered by cost and certainty:
- L0 acquire: tag, artifact, previous release, metadata.
- L1 inventory: sha256, Magika type, entropy, role.
- L2 provenance diff: artifact vs `git archive`, each difference classed identical / regenerable / known-vendored / UNEXPLAINED.
- L3 static rules: build files reading test paths; eval, tr-swap, head/dd carving, decompress-into-shell; malcontent diff from previous to new release; commits that touch only binary fixtures.
- L4 dynamic: sandboxed, no network, phase-labelled build traced by strace (MVP) or Tetragon (production), under deb and rpm profiles; diff of phase profiles against the previous release; test-ablation rebuild plus diffoscope.
- L5: log-LR fusion.
- L6: LLM only on REVIEW or BLOCK.
L0-L5 are deterministic apart from Magika. They run in the user's runner; only a snippet bundle leaves, and only if opted in. Local option: Qwen3-Coder-30B-A3B. Estimates: static mode under 90 s; full mode about 2x build time + 1 min (xz about 5-8 min on 2 vCPU); LLM about 30k tokens in / 2k out, roughly $0.16 per flag on Claude Opus 5.5 at $4/$20 per million tokens, half that with Batch; clean releases cost $0 in LLM.
  - Evidence: Freund: the payload is only injected on x86-64 Linux with gcc and GNU ld, and when `test -f $srcdir/debian/rules || RPM_ARCH=x86_64` holds, so building under distro profiles is mandatory. Foreman detects reads through file access time (stat before and after each phase), uses a hand-written JSON spec, was evaluated on xz only, and is 177 lines of Python. My inference: atime is unreliable under relatime/noatime mounts.
- **Q4:** Each rule emits a likelihood ratio. v0 is expert-set: UNEXPLAINED build file x50, build-phase fixture read x30, ablation output change x100, obfuscation idiom x10, binary-only fixture commit x3. Sum log-LRs within independence groups; BLOCK needs at least 2 independent strong signals. Set thresholds with split-conformal calibration on clean releases, which are abundant. Report recall on a synthetic 'xz-in-a-box' corpus plus the 2 real tarballs. The engine logs every rule input and version so calibration can be reproduced. The ML Engineer owns the math.
  - Evidence: There are 2 real positive releases and thousands of clean ones, so only the false-positive side can be calibrated honestly.
- **Q5:** One engine with thin surfaces.
Consumer side (primary):
- CLI / OCI-image ingest gate for distro and enterprise mirrors.
- Check on Renovate/Dependabot PRs that bump a dependency.
- Public watchtower that publishes signed verdicts. Distro feeds: Debian snapshot/uscan, tag2upload, backseat-signed. Registries: deps.dev plus OSS Rebuild for npm, PyPI and crates.
Maintainer side:
- GitHub Action: static scan on PRs; full scan of uploaded assets on release or tag. SARIF goes through codeql-action/upload-sarif; on private repos without Code Security, fall back to Check Run annotations.
- GitHub App with gVisor workers.
- GitLab component using artifacts:reports:sarif.
Outputs: SARIF 2.1.0, check runs, HTML/JSON evidence bundle, and in-toto VSA plus runtime-trace v0.2 attestations signed keyless with cosign (logged in Rekor, ingestible by GUAC).
Adapters (detect / fetch_artifact / regenerate / phases / fixture_globs / build_globs):
- autotools
- CMake: execute_process, file(READ)
- npm: lifecycle scripts, npm pack vs git
- PyPI: sdist vs git, setup.py, .pth
- Maven: exec/antrun plugins, src/test/resources used in main phases
- Cargo: build.rs, .cargo_vcs_info.json
Policy-as-code lives in .assas.yml, and any edit to it is itself a REVIEW finding.
  - Evidence: GitLab SARIF ingestion needs Ultimate, became GA in 19.2, and is capped at 10 MB and 5,000 results per run. GitHub code scanning is free on public repos; private repos need a Code Security license. Debian snapshot shows the xz 5.6.0 orig tarball first seen 2024-02-26, so a watcher had about 32 days before the 2024-03-29 disclosure.
- **Q6:** Open-core. The Apache-2.0 engine, Action and watchtower are free. Paid: hosted App for private repos and organizations, an org-wide dependency-bump gate, an on-prem pack with a local LLM, and CRA evidence export (attestations plus a SARIF archive). Why now: CRA reporting through ENISA's Single Reporting Platform has applied since 11 Sep 2026, and the main obligations apply from 11 Dec 2027. The watchtower is cheap to run (estimate: under $500/yr for 1,000 packages x 4 releases). Segments and pricing belong to the Business Strategist.
  - Evidence: ENISA's SRP launch page and the Commission's CRA reporting page; OSS steward obligations also apply from 11 Dec 2027.
- **Q7:** Assume 24-48 h and 3-4 people (I found no public TuniHack 12.0 rules).
Build: CLI, GitHub Action and a static HTML report; autotools adapter only.
Rules: R1 tarball vs tag; R2 unknown vendored m4 (hash index of gnulib and autoconf-archive); R3 build-phase fixture read (strace); R5 binary-only fixture commit; R6 obfuscation idioms; R7 ablation. Plus fusion and an LLM narrative.
Demo: Debian orig tarballs 5.6.0/5.6.1 vs their tags give BLOCK with at least 3 independent rules; v5.4.6 and 8 clean C releases give PASS. Show precomputed traces plus one live static scan.
Cut: hosted App, GitLab, eBPF, npm/PyPI, embeddings.
Effort: about 70 team-hours (estimate).
  - Evidence: Tags v5.6.0, v5.6.1 and v5.4.6 exist on tukaani-project/xz. The Debian snapshot API lists the 5.6.0 and 5.6.1 orig tarballs (with .asc signatures) and their sha1 hashes.
- **Q8:** Reuse rather than rebuild:
- Magika: L1
- malcontent diff: L3
- diffoscope: L4
- strace, then Tetragon: L4
- Scorecard API, deps.dev, OSS Rebuild: L0
- cosign, in-toto, GUAC: outputs
- zizmor, Harden-Runner: complements
- Qwen3-Coder or Claude: L6
- jina code embeddings: retrieval
No Hugging Face model or dataset is a drop-in detector for this. The HF malicious-package datasets are tiny or unlicensed, so evaluate registry mode on ossf/malicious-packages and DataDog's dataset.
  - Evidence: Every repo was checked through the GitHub API today; licenses are Apache-2.0 or MIT unless noted in the resources.
- **Q9:** Top platform risks: the maintainer as attacker (so go consumer-side first), hosting untrusted builds, environment-keyed payloads, tracer evasion, prompt injection into the LLM, our own tool becoming a target, and GPL or unlicensed components. Mitigations are in the risks list.
  - Evidence: xz only injected the payload when it saw gcc, GNU ld and debian/rules or RPM_ARCH. Ptrace-based tracing is visible to the traced process via TracerPid.
- **Q10:** P0, hackathon: the MVP above. Exit: both xz releases get BLOCK; controls get PASS; static scan under 90 s, full scan under 10 min.
P1, weeks 1-6: synthetic injection generator (5 idioms x autotools/CMake); clean baseline of 500 Debian C/C++ sources x 3 releases; CMake adapter; v0.1 released as Apache-2.0 plus a Marketplace Action with SLSA provenance. Exit (targets): REVIEW rate at most 2% and BLOCK at most 0.2% on the clean baseline; recall at least 90% on held-out idioms; 5 external users.
P2, months 2-4: watchtower over about 1,000 critical upstreams publishing signed VSAs; dependency-bump check; GitHub App; GitLab component; Tetragon. Exit: 10k releases scanned, median full scan under 8 min, 1 distro or foundation pilot, 2 design partners (one in MENA).
P3, months 4-8: npm, PyPI and Cargo (via deps.dev, OSS Rebuild and GuardDog); Maven; local-LLM pack; CRA export. Exit: false-positive targets met per ecosystem; first paid contracts.
P4, months 8-12: on-prem/air-gapped, SLA, external audit of the tool, benchmark paper. Exit: audit passed; revenue target set by the Strategist.
  - Evidence: The phase gates reuse the calibration protocol from Q4. All numbers are targets or estimates.

### Proposed architecture

```text
TRIGGERS (thin wrappers around one engine; working name "assas", Tunisian for night-watchman)
- Consumer side (primary, still works when the maintainer is the attacker):
  - ingest-gate CLI/OCI image in distro or enterprise mirror pipelines
  - dependency-bump PR check
  - public watchtower on a cron (Debian snapshot/uscan, tag2upload, deps.dev, OSS Rebuild feeds)
- Maintainer side (adoption funnel; catches account or CI compromise): GitHub Action (PR = static, release/tag = full), GitHub App, GitLab component

ENGINE: `assas scan --repo URL --tag T --artifact URL|path [--prev T0] [--profile deb,rpm] [--llm off|hosted|local]`
- L0 Acquire: tag tree via git archive, the artifact, the previous release, plus Scorecard, deps.dev and OSS Rebuild metadata.
- L1 Inventory: sha256, size, Magika label, entropy, role (src / test / fixture / build / generated / vendored / doc).
- L2 Provenance: compare artifact to tag; each file is identical, regenerable (autoreconf, npm pack, sdist), known-vendored (hash found in gnulib / autoconf-archive / libtool history), or UNEXPLAINED.
- L3 Static rule packs per ecosystem:
  - R1 UNEXPLAINED build file
  - R2 unknown vendored macro
  - R4 opaque fixture with no generator (low weight)
  - R5 commit that only touches binary fixtures and claims they were generated
  - R6 eval / tr-swap / head-dd carving / decompress-into-shell idioms
  - R8 `mal diff` capability jump from the previous release
  - R9 Scorecard hygiene priors
- L4 Dynamic, in a sandbox (Docker + gVisor, `--network none`, CPU and time caps):
  - phase-labelled build (configure / build / install vs check) traced by strace in the MVP or Tetragon `security_file_permission` in production, under deb and rpm profiles
  - R3: a non-test phase reads a fixture
  - diff of phase read profiles against the previous release
  - R7: test-ablation rebuild, then diffoscope on installed ELF / .so / .a / .jar / .pyc files (normalized with SOURCE_DATE_EPOCH, fixed paths; symbol and section diff as fallback)
- L5 Fusion: sum of log-LRs per independence group, giving PASS / REVIEW / BLOCK with a conformal threshold from the clean baseline.
- L6 Investigator (REVIEW / BLOCK only): the LLM reads the evidence bundle (repo text passed as quoted, untrusted data) and returns schema-constrained JSON {narrative, benign_hypotheses, missing_evidence, action}. It can raise the tier but never lower it.

OUTPUTS: SARIF 2.1.0, Check Run with annotations, HTML/JSON evidence bundle, in-toto VSA and runtime-trace v0.2 attestations (cosign keyless, logged in Rekor, ingestible by GUAC), webhook or issue, public feed.

DATA MODEL (SQLite in the CLI, Postgres when hosted):
- Release(id, ecosystem, name, version, repo, tag, commit, artifact_url, artifact_sha256, prev_id)
- FileRecord(release_id, path, sha256, size, magika, entropy, origin{git, artifact, both, differs}, role, canonical_match)
- BuildEvent(release_id, profile, phase, pid, ppid, exe, argv, path, mode)
- Finding(id, release_id, rule_id, rule_version, llr, group, evidence[], location)
- Verdict(release_id, log_odds, tier, clean_exceedance, engine_ver, rules_hash, llm_model, ts)
- Attestation(verdict_id, predicate_type, rekor_uuid)

INTERFACES:
- Adapter {detect, fetch_artifact, regenerate, phases, fixture_globs, build_globs}
- Rule {id, ecosystems, evaluate(ctx) -> [Finding]}, each shipped with positive and negative tests
- .assas.yml policy: allowed cross-phase reads (e.g. PGO training data, FIPS test vectors); any change to it is a REVIEW finding

STACK: Python 3.12 (Typer, pydantic); git CLI; Magika; malcontent and diffoscope run as subprocess containers; strace or Tetragon; cosign; FastAPI GitHub App; Jinja2 HTML report; S3 for traces.
```

### Resources proposed

| Name | Link | Part of the system | How to use it | Checked by debater |
|---|---|---|---|---|
| Foreman paper: Build Code is Still Code (ICSE-NIER 2026) | https://arxiv.org/abs/2601.08995 | Prior art for L4 (phase isolation) | Cite it; reuse its phase-permission idea, but replace atime with strace/eBPF and replace the manual spec with phase-profile diffs between releases | yes |
| Foreman artifact (CC-BY-4.0, 3.8 MB zip) | https://zenodo.org/records/18233892 | Evaluation baseline | Run it as a comparison baseline on our corpus, with attribution. Contents not inspected. | yes |
| Andres Freund's xz disclosure (oss-security) | https://www.openwall.com/lists/oss-security/2024/03/29/4 | Demo ground truth, L4 profiles | Encodes the trigger conditions (gcc, GNU ld, debian/rules or RPM_ARCH) into the deb/rpm build profiles | yes |
| google/magika (Apache-2.0) | https://github.com/google/magika | L1 inventory | pip library; labels each file's content type at about 5 ms per file to classify opaque fixtures | yes |
| chainguard-dev/malcontent (Apache-2.0) | https://github.com/chainguard-dev/malcontent | L3 rule R8 | `mal diff` between the previous and new tarball or built .so; capability increases become findings | yes |
| diffoscope (GPL-3.0+) | https://pypi.python.org/pypi/diffoscope | L2/L4 explanation | Run as a subprocess to explain differences between tarball and tag and between ablation builds; never linked into our code | yes |
| OpenSSF Scorecard plus its public API | https://api.securityscorecards.dev/projects/github.com/tukaani-project/xz | L0 priors (R9) | Fetch Code-Review, Branch-Protection and Signed-Releases scores as weak LR priors without running Scorecard | yes |
| google/oss-rebuild (Apache-2.0) | https://github.com/google/oss-rebuild | Registry adapters (L2) | Read rebuild attestations for npm/PyPI/crates; a package that cannot be attested is R1 evidence | yes |
| deps.dev API | https://api.deps.dev/v3/systems/npm/packages/chalk/versions/5.3.0 | L0 acquire | Map a package version to its source repo (relatedProjects SOURCE_REPO) and to SLSA provenance and attestation fields | yes |
| Debian snapshot API (xz-utils 5.6.1) | https://snapshot.debian.org/mr/package/xz-utils/5.6.1-1/srcfiles?fileinfo=1 | Demo data, distro watcher | Fetch the malicious orig tarballs by hash inside an isolated VM; first_seen timestamps give the detection-lead-time story | yes |
| tukaani-project/xz | https://github.com/tukaani-project/xz | Demo (git side) | Tags v5.6.0, v5.6.1 and v5.4.6 for the tarball-vs-tag diff and the fixture-commit rules | yes |
| coreutils/gnulib mirror and autoconf-archive (GPL-3.0) | https://github.com/coreutils/gnulib | L2 rule R2 | Hash every historical version of each m4 file to build the known-vendored index (also https://github.com/autoconf-archive/autoconf-archive) | yes |
| kpcyrd/backseat-signed (GPL-3.0) | https://github.com/kpcyrd/backseat-signed | Distro watcher | Verify the chain from distro package to orig tarball, then compare with git archive. Subprocess only. | yes |
| whatsrc.org (kpcyrd/what-the-src) | https://whatsrc.org/ | Distro watcher | Look up which distro packages use a given source artifact hash. No API confirmed. | yes |
| sigstore/cosign (Apache-2.0) | https://github.com/sigstore/cosign | Outputs | Keyless signing of verdict attestations, logged in Rekor | yes |
| in-toto attestation predicates (VSA, runtime-trace v0.2, test-result) | https://github.com/in-toto/attestation | Outputs | VSA carries the verdict; runtime-trace carries the build-phase file reads | yes |
| guacsec/guac (Apache-2.0) | https://github.com/guacsec/guac | Consumer integration | Consumers ingest our attestations into their supply-chain graph | yes |
| slsa-framework/slsa-github-generator | https://github.com/slsa-framework/slsa-github-generator | Our own release hygiene | Publish our Action and CLI with SLSA provenance | yes |
| github/codeql-action (upload-sarif) and its docs | https://docs.github.com/en/code-security/how-tos/find-and-fix-code-vulnerabilities/integrate-with-existing-tools/upload-sarif-file | GitHub surface | Upload SARIF; on private repos without Code Security, fall back to Checks API annotations | yes |
| GitLab SARIF ingestion docs | https://docs.gitlab.com/user/application_security/detect/sarif/ | GitLab surface | artifacts:reports:sarif (Ultimate, GA in 19.2); the job must exit 0 for findings to be ingested | yes |
| cilium/tetragon and its file-access docs (Apache-2.0) | https://tetragon.cilium.io/docs/use-cases/filename-access/ | L4 production tracer | TracingPolicy on security_file_permission scoped to the build cgroup; invisible to the traced process. Alternatives: aquasecurity/tracee, falcosecurity/falco. | yes |
| step-security/harden-runner | https://github.com/step-security/harden-runner | Complement (CI runtime) | Recommend alongside us for egress and process monitoring; community tier free on public repos | yes |
| zizmorcore/zizmor (MIT) | https://github.com/zizmorcore/zizmor | Phase 3 release-workflow checks; our own CI | Lint release workflows (ours and scanned projects') | yes |
| DataDog/guarddog (Apache-2.0) | https://github.com/DataDog/guarddog | Registry mode (P3) | Plug-in code heuristics for npm/PyPI/Go/crates as extra findings | yes |
| ossf/package-analysis (Apache-2.0) | https://github.com/ossf/package-analysis | L4 sandbox design | Reference design for a gVisor sandbox with strace capture | yes |
| ossf/malicious-packages and DataDog/malicious-software-packages-dataset | https://github.com/ossf/malicious-packages | Evaluation (registry mode) | Labelled positives for npm/PyPI adapters (also https://github.com/DataDog/malicious-software-packages-dataset) | yes |
| jinaai/jina-embeddings-v2-base-code (161M, Apache-2.0) | https://huggingface.co/jinaai/jina-embeddings-v2-base-code | Retrieval (minor) | Embed build-script snippets on CPU for precedent retrieval by the investigator | yes |
| Qwen/Qwen3-Coder-30B-A3B-Instruct (Apache-2.0) | https://huggingface.co/Qwen/Qwen3-Coder-30B-A3B-Instruct | L6 local investigator | Serve via vLLM or Ollama for private code; hosted Claude for public repos | yes |
| gymprathap/malicious-npm-package-dataset (CC-BY-4.0, fewer than 1K rows) | https://huggingface.co/datasets/gymprathap/malicious-npm-package-dataset | Evaluation (optional) | Smoke test only; too small to calibrate on | yes |
| Juul/xz-backdoor-scan (no license) | https://github.com/Juul/xz-backdoor-scan | Regression test reference | Use the signature idea as a sanity test only; do not vendor the code | yes |
| ENISA CRA Single Reporting Platform | https://www.enisa.europa.eu/news/the-cra-single-reporting-platform-is-launched | Why-now (BMC) | Shows reporting started 11 Sep 2026; attestations become CRA due-diligence evidence | yes |
| Debian tag2upload reaches GA | https://phoronix.com/news/debian-tag2upload-ga | Distro integration point | Hook scans at tag-based uploads, where git rather than tarballs is the source of truth | yes |

### Risks

- A malicious maintainer bypasses maintainer-side gates (the xz case). Mitigation: consumer-side gates and the watchtower are primary; the Action is a funnel.
- Running untrusted builds means remote code execution on our infrastructure. Mitigation: gVisor/Firecracker, no network, no secrets, ephemeral workers, CPU and time caps.
- Environment-keyed payloads (xz required x86-64, gcc, GNU ld and a deb/rpm context). Mitigation: build under multiple distro profiles, and state plainly that coverage is incomplete.
- Tracer evasion: ptrace is visible through TracerPid, and atime is unreliable. Mitigation: eBPF tracing in production; the ablation rebuild needs no tracer.
- False positives: autotools tarballs always differ from git; PGO and FIPS self-test vectors legitimately read test data; compression and security projects ship corrupt fixtures. Mitigation: classify generated and vendored files first, use the policy file, require at least 2 independent strong signals for BLOCK, and publish the clean-baseline alert rate.
- Prompt injection through repository text into the LLM. Mitigation: tiers can only go up, repo text is passed as quoted data, output is schema-constrained, and the LLM has no side-effecting tools.
- Our own Action or App becomes a supply-chain target. Mitigation: SHA-pinned dependencies, SLSA provenance, zizmor on our workflows, least-privilege tokens.
- Platform and licensing limits: private-repo SARIF on GitHub needs Code Security, GitLab SARIF needs Ultimate, diffoscope and backseat-signed are GPL (subprocess only), and the Juul scanner has no license.
- Novelty challenge from Foreman, Harden-Runner and OSS Rebuild. Mitigation: cite them up front and differentiate on automatic policy, ablation, consumer-side verdicts and ecosystem adapters.
- The real xz 5.6.x tarballs are malware. Handle them only in a disposable VM or container without network, and never install the build outputs.

### Questions for the other debaters

- **To Red Team:** Assume you know we diff the tarball against the tag, trace which files each phase reads, and rebuild with fixtures withheld. Where do you hide the next xz: payload in docs/images or generated sources, a build that fails loudly without its fixtures, an environment key our deb/rpm profiles miss, or a git-only injection with no tarball difference? Which post-xz incidents (tj-actions, nx, Shai-Hulud) belong in v1 scope?
- **To ML Engineer:** Do you accept that the LLM can only raise tiers and that we calibrate only the false-positive side (conformal thresholds on clean releases)? What minimum numbers of clean releases and synthetic injections would make '<=2% REVIEW, >=90% recall' a defensible claim in front of a jury?
- **To Business Strategist:** If deployment is consumer-side first (distros, enterprise ingest, dependency-bump checks) and the watchtower is free and public, what is the paid unit: per monitored dependency, per organization, or CRA evidence packs? Who in Tunisia/MENA signs first?
- **To Skeptical Judge:** Is a live traced build of xz (5-8 min) too risky for the demo? Would you accept precomputed traces plus one live static scan under 90 s? And does citing Foreman (Jan 2026) up front hurt or help our Innovation score?

## Business Strategist (BMC & market)

### Thesis

Sell proof that what you ship is what was reviewed, not AI that embeds test files. Keep the XZ insight as the hero demo, but build a Release-Integrity Verifier. It runs deterministic source-vs-artifact and build-path checks, fuses the evidence into a Pass/Review/Block tier, and uses an LLM investigator to write an audit-ready evidence pack. The attack class is still active in 2026, and provenance alone does not stop it: on 11 May 2026, 84 malicious TanStack versions shipped with valid SLSA provenance from the real release workflow. Beachhead: C/C++ and embedded supply chains (autotools, CMake, Yocto/Buildroot tarball fetches), which the incumbents skip. Chainguard Libraries cover only Java, Python and JS; OSS Rebuild covers npm, PyPI and crates; Socket covers registries. Revenue comes from CRA Art. 13(5) due-diligence evidence, sold to EU-market manufacturers and to their Tunisian engineering subcontractors before the main obligations apply on 11 Dec 2027. Model is open-core: a free CLI/Action for maintainers (adoption, labelled data, credibility with an open-source jury) and a paid self-hosted tier with a local LLM and evidence packs. Do not fight Socket ($1B valuation, May 2026) or Aikido on npm malware.

### Positions

- **Q0:** (a) Embed all test files: CHANGE to a minor role. Nobody pays for embeddings, and they see nothing inside compressed blobs. Keep them only to fetch similar past cases for the investigator. (b) Predefined injection vectors: CHANGE into an open, versioned catalog of structural and build-path patterns, for example a tarball-only m4 macro, a build step that reads tests/ and pipes it into a decompressor or shell, or an opaque fixture with no generator script. Publishing a new pattern within 48h of each incident is the content and marketing engine. (c) Read beyond the hit: KEEP; this is the product. The evidence report is what auditors and CRA buyers pay for. (d) Confidence score: CHANGE into a gate tier (Pass/Review/Block) plus an evidence list. Show a number only with published calibration. Never publish '92% backdoor' about a named maintainer, because of the reputational and legal exposure.
  - Evidence: The SANS 'Untested' paper confirms the tooling gap for test code. ReversingLabs policy TH20106 and the Foreman paper (Jan 2026) already flag XZ-like tampering, so detection alone is not novel. The edge is explanation, the niche and the price.
- **Q1:** Detect release-integrity anomalies: (1) the shipped artifact differs from the tagged source, after regenerating autotools output; (2) build, test or release steps feed non-source or test data into shipped artifacts; (3) opaque or high-entropy fixtures with no generator appear near build changes; (4) release-workflow tampering (cache poisoning, unpinned actions, OIDC publish from unexpected refs). Out of scope: typosquat malware and CVE scanning. First users (free): maintainers of C/C++ upstreams and Yocto/Buildroot/distro packagers. First buyers (paid, 2027): EU-market embedded/IoT manufacturers, and Tunisian engineering exporters who receive CRA clauses from their EU clients. Local channel: ANCS-certified audit firms.
  - Evidence: Buildroot had a pending patch bumping xz to 5.6.0 (thread of 31 Mar 2024), which shows embedded builds ingest release tarballs. Chainguard says building from source would have stopped XZ, but C is outside its Libraries. Debian tag2upload now ignores upstream tarballs, so distros are fixing their side; the gap remains in embedded and CI.
- **Q2:** Minor. Use embeddings only to retrieve precedents (similar past incidents and idioms) for the investigator prompt and to de-duplicate alerts. Keep them out of the pitch headline and spend about 5% of the build effort on them.
- **Q3:** Order of layers: deterministic first (CPU, minutes), evidence fusion second, LLM last and only on Review/Block results (estimate: 2-5% of releases). Hosted LLM for public repos only. One investigation of about 30k input and 2k output tokens costs about $0.004 on Haiku 5.5 ($0.10/$0.50 per million tokens) or about $0.08 on Sonnet 5.5 ($2/$10 per million tokens), at Anthropic's Nov 2026 list prices. Private code runs on a self-hosted Qwen coder model. Self-hosting is a paid feature, not a cost centre.
- **Q4:** Buyers pay for a false-positive rate, not an AUC. Publish 'Review alerts per 100 clean releases' on the public index. Calibrate on synthetic injections across real C repos plus replays of real incidents. The few real cases are sanity checks, not training data. The UI shows tier, evidence and calibration date.
- **Q5:** Order: CLI + GitHub Action first (PR check, SARIF, release gate), then a Yocto/Buildroot fetch hook (the embedded buyers need it), then GitLab CI. For npm, PyPI and crates, consume OSS Rebuild attestations instead of rebuilding those ecosystems. Push findings into Dependency-Track and DefectDojo, where enterprises already look.
- **Q6:** CUSTOMER SEGMENTS. Global: (1) EU-market manufacturers of connected products that vendor C/C++ open source (IoT, industrial, automotive suppliers); (2) OSS maintainers and packagers, who are users, not payers. Tunisia/MENA: (3) software and engineering exporters to the EU (about 2,200 Tunisian ICT firms, about 90k direct jobs); (4) BCT-supervised banks and payment institutions, reached through (5) ANCS-certified audit firms.
VALUE PROPOSITIONS. 'Ship nothing you didn't review': the tool flags any artifact or build that uses code or data absent from the reviewed source, explains why, and exports a CRA Art. 13(5) evidence pack per component (JSON + PDF, linked to SBOM/VEX). It can be self-hosted with a local LLM so code never leaves the company (banks, defence, NDA-bound subcontractors). For maintainers: a free release gate, target under 5 minutes per run.
CHANNELS. GitHub Action/App and CLI (free); SARIF into GitHub code scanning, DefectDojo and Dependency-Track; a public Release Integrity Index of the top C/C++ upstreams plus OSV reports as marketing; FOSDEM, OpenSSF and BSides talks. Tunisia: the ENSI open-source community (OSSEC), ANCS-certified auditors, the Startup Tunisia network. EU: CRA consultancies and resellers.
CUSTOMER RELATIONSHIPS. Community self-serve; a 5-partner design program (free year in exchange for data and a case study); enterprise onboarding with baseline tuning and a false-positive SLA; a coordinated-disclosure desk for public findings.
REVENUE STREAMS (hypotheses). Free: public repos, CLI, index. Team: EUR 99 per org per month for up to 15 private repos; anchors are Socket Team at $25 per developer per month and Aikido Basic at about $300-350 per month for 10 users. Enterprise/CRA: EUR 15-40k per year (self-hosted, local LLM, Yocto/Buildroot connector, evidence packs, SSO). Services: integrity audit of a product's component list, EUR 3-8k (8-20k TND in Tunisia). Data/API licences for registries and vendors: EUR 20k+ per year. Grants: GitHub Secure Open Source Fund ($10k per project), Alpha-Omega through a distro or registry partner, Horizon Europe consortia (Tunisia associated since 2022), Sovereign Tech Fund later. Not NLnet NGI0 Commons: its final call closed on 1 Jun 2026 and submissions are paused.
KEY RESOURCES. Open detector engine and pattern catalog; calibration corpus (synthetic injections into about 50 real C repos, plus replays of XZ 2024 and TanStack 2026); CRA evidence templates; the public index; build-system expertise (autotools, CMake, Yocto).
KEY ACTIVITIES. Detector R&D per build system; continuous index scanning; red-team generation of synthetic attacks; calibration and false-positive triage; disclosure and publications; compliance mapping (CRA, ANCS audit criteria, BCT circulars).
KEY PARTNERS. OpenSSF (Scorecard, malicious-packages), Google OSS Rebuild, Debian/Reproducible Builds, the Yocto and Buildroot communities, StepSecurity, Hugging Face open models. Tunisia: ANCS/tunCERT, certified auditors, ENSI and universities, Startup Tunisia. EU: CRA consultancies and a Horizon Europe consortium lead.
COST STRUCTURE (estimates). People are about 80% of cost: 4 FTE in Tunis at about EUR 120-160k per year loaded. Compute is small: 1-3 CPU-minutes per release, and LLM only on flagged releases; indexing 5,000 upstreams at 6 releases per year costs under EUR 500 per year in LLM fees. Also legal (terms say 'evidence, not certification') and events. Break-even at roughly 6-8 enterprise customers with EUR 20k contracts, plus grants.
COMPETITION. Socket ($60M Series C at $1B, May 2026), Aikido and Veracode-Phylum do registry malware. ReversingLabs TH20106 does XZ-like binary diffing between versions; it is closed and enterprise-priced. Chainguard rebuilds from source but has no C libraries. OSS Rebuild is free but covers only npm, PyPI and crates. Kusari Inspector offers AI PR review, free for OpenSSF and CNCF projects. Foreman is an academic prototype. Our difference: C/C++ and embedded first, build-path data-flow, an explainable evidence pack, a self-hosted LLM, and an SME/MENA price point.
WHY NOW. CRA reporting has been live since 11 Sep 2026, and the Art. 13 duties apply from 11 Dec 2027, with fines up to EUR 15M or 2.5% of turnover. Sonatype counted 454,648 new malicious packages in 2025. Attacks moved into release pipelines, and npm 12 (Jul 2026) turned install scripts off by default; my inference is that attackers move upstream. Money is flowing: Socket at $1B, and $12.5M to OpenSSF/Alpha-Omega in Mar 2026. US pull is weaker since EO 14306 (Jun 2025) dropped the CISA attestation requirement, so lead with the EU and MENA. Tunisia: decree-law 2023-17 (ANCS, mandatory periodic audits); BCT circular 2025-08 (data governance and cybersecurity for banks); BCT circular 2026-10 (annual audit by an ANCS-certified firm for payment institutions).
  - Evidence: All figures come from the verified resources. Prices, costs and break-even are estimates. Market size: Mordor puts it at $5.53B (2025) growing to $10.1B (2030); Meticulous puts it at $2.95B. Public details of TuniHack 12.0 were not found. The event was historically a 24-hour hackathon run by ENSI's open-source club OSSEC (2019 edition).
- **Q7:** Three-minute demo. (1) Compare the xz 5.6.0 tag with the 5.6.0 tarball: result Block, with evidence (build-to-host.m4 exists only in the tarball and differs from the gnulib macro; the build reads tests/files/*.xz into the link step). (2) The same tool on 5.4.6: result Pass. (3) A synthetic pull_request_target cache-poisoning toy repo: result Review or Block, with no live malware. (4) A slide with the false-positive count on about 50 clean real C releases. Cut: dashboard, fine-tuning, extra ecosystems. Add a BMC and pricing slide with the 11 Dec 2027 date.
- **Q8:** See resources. Business-critical items are malcontent, Magika and zizmor for the deterministic layer, OSS Rebuild as an input signal, ossf/malicious-packages as the disclosure channel, Dependency-Track and DefectDojo as the enterprise channel, and Qwen coder models for the paid self-hosted tier.
- **Q9:** Biggest business risks: incumbents adding the feature, structural fixes (tag2upload, OSS Rebuild, npm 12) shrinking the XZ-type market, and no budget line for 'XZ detection'. Mitigations: stay in the C/embedded build-path niche, be the open standard and public index, consume other tools' attestations, and sell compliance evidence.
- **Q10:** P0, hackathon: CLI + Action, XZ replay plus synthetic pipeline replay, a clean-baseline false-positive figure, BMC, Apache-2.0 repo. Exit: offline demo under 3 minutes, with numbers on the slides. P1, Dec 2026 to Mar 2027: public alpha; index of the top 500 C/C++ upstreams; 10 maintainer adopters; 2 Tunisian design-partner LOIs; Startup Act label; outreach to the GitHub fund and Alpha-Omega through a packager partner. Exit: at most 1 Review per 100 clean releases, measured on 500 or more releases, plus one public write-up. P2, Apr to Sep 2027: Team tier, enterprise self-hosted beta, Yocto/Buildroot connector, CRA evidence pack v1, GitLab support, Horizon Europe bid. Exit: 3 paying customers (at least 1 in the EU), EUR 30-60k ARR or equivalent grants, false-positive rate measured on 2,000 or more releases. P3, Oct 2027 to Dec 2028: push before the CRA deadline; auditor and consultancy channel; data/API licences; npm and PyPI through OSS Rebuild and guarddog. Exit: EUR 250k ARR and 20 paying organisations, then a seed round or a strategic partnership.

### Proposed architecture

```text
Open-core: three detection layers, then delivery, then a paid layer.

INPUTS: git tag and commit history | release tarball or registry artifact | CI workflow files and build logs | build recipe (autotools/CMake/Meson, Yocto/Buildroot; npm later).

L1, deterministic (open source, CPU, minutes):
- Regenerate then diff: run autoreconf at the tag and compare with the tarball.
- Build-path data-flow: build/test/install steps that pull tests/ or fixture data into compiled or linked output.
- Opaque fixtures: Magika type vs file extension, entropy, no generator script, not used by any test.
- Macro drift against the canonical gnulib/autoconf-archive copies.
- Workflow risks with zizmor: pull_request_target, caches, unpinned actions, OIDC publish refs.
- Capability diff between versions with malcontent.

L2, evidence fusion: per-signal likelihood ratios give a Pass/Review/Block tier and a calibrated score (synthetic injections plus replays).

L3, LLM investigator: runs only on Review/Block (estimate: 2-5% of releases). It reads around the hit (blame, commit and maintainer history, build log), retrieves precedents from a small embedding index, and writes an evidence report that cites files and lines.

DELIVERY: CLI | GitHub Action/App (PR check, SARIF, release gate) | GitLab CI | Yocto/Buildroot fetch hook (P2).

PAID LAYER: self-hosted local LLM (Qwen coder models), CRA evidence pack per component (JSON + PDF), policy-as-code, Dependency-Track and DefectDojo connectors, fleet view, SSO.

DATA FLYWHEEL: the public Release Integrity Index of top C/C++ upstreams feeds marketing, OSV reports and calibration labels.
```

### Resources proposed

| Name | Link | Part of the system | How to use it | Checked by debater |
|---|---|---|---|---|
| EU CRA reporting obligations page | https://digital-strategy.ec.europa.eu/en/policies/cra-reporting | BMC / why-now | Cite the dates on the pitch slide: reporting since 11 Sep 2026, main obligations from 11 Dec 2027. | yes |
| TuxCare explainer on CRA Art. 13(5) | https://tuxcare.com/blog/cyber-resilience-act-open-source-components/ | Evidence pack spec | Map the evidence-pack fields to Art. 13(5) due diligence. It is a secondary source, so confirm against the Official Journal text. | yes |
| ReversingLabs policy TH20106 (XZ-like tampering) | https://docs.secure.software/policies/threat-hunting/TH20106 | Competition | Differentiation slide: their binary diffing between versions vs our source/build-path checks with an explanation. | yes |
| Chainguard Libraries FAQ | https://edu.chainguard.dev/chainguard/libraries/faq/ | Competition / positioning | Their own text puts C outside Libraries, which justifies our C/embedded beachhead. | yes |
| google/oss-rebuild | https://github.com/google/oss-rebuild | Input signal (P3) | Read its npm/PyPI/crates attestations as an L2 signal instead of building those ecosystems ourselves. | yes |
| Kusari Inspector free for OpenSSF projects | https://openssf.org/blog/2026/03/23/kusari-partners-with-openssf-to-strengthen-open-source-software-supply-chain-security/ | Competition | Shows generic AI PR review is already free for open source, so do not sell that. | yes |
| Foreman, Build Code is Still Code (arXiv 2601.08995) | https://arxiv.org/abs/2601.08995 | Prior art / L1 rules | Cite it honestly, borrow its development-phase isolation idea for the build-path rules, and contact the authors about a shared evaluation set. | yes |
| SANS 'Untested' white paper | https://www.sans.org/white-papers/untested-an-overlooked-link-software-supply-chain | Pitch / problem validation | Third-party proof that test code is a tooling blind spot. | yes |
| Socket Shai-Hulud timeline glossary | https://socket.dev/glossary/shai-hulud.md | Why-now / demo 2 | Source for the 2025-26 waves, the TanStack provenance gap, npm 12 install scripts off by default, and staged publishing. | yes |
| Socket pricing | https://socket.dev/pricing | Revenue streams | Price anchor: Team $25 and Business $50 per developer per month. | yes |
| Aikido pricing | https://www.aikido.dev/pricing?currency=eur | Revenue streams | SME price anchor: Basic about $300-350 per month for 10 users. | yes |
| Socket $60M Series C | https://socket.dev/blog/socket-raises-60m-series-c-press-release | Why-now / exit comparables | Shows investor appetite ($1B valuation, May 2026). | yes |
| Sonatype 2026 open source malware report | https://sonatype.com/state-of-the-software-supply-chain/2026/open-source-malware | Market | Stat for the pitch: 454,648 new malicious packages in 2025. | yes |
| Mordor: software supply chain security platforms market | https://www.mordorintelligence.com/industry-reports/software-supply-chain-security-platforms-market | Market sizing | TAM anchor: $5.53B (2025) to $10.1B (2030). Report scopes differ, so cite a range. | yes |
| GitHub Secure Open Source Fund | https://resources.github.com/open-source-security-fund | Funding | Apply once there is adoption: $10k per project plus security training. | yes |
| LF/Alpha-Omega $12.5M grants (Mar 2026) | https://www.linuxfoundation.org/press/linux-foundation-announces-12.5-million-in-grant-funding-from-leading-organizations-to-advance-open-source-security | Funding | Pitch jointly with a distro or registry partner; Alpha-Omega funds ecosystems. | yes |
| Sovereign Tech Fund | https://sovereign.tech/programs/fund | Funding (later) | Global mandate; apply once the tool is open infrastructure that others depend on. | yes |
| EU-Tunisia Horizon Europe association update (Feb 2026) | https://research-and-innovation.ec.europa.eu/news/all-research-and-innovation-news/4th-eu-tunisia-joint-cooperation-committee-under-horizon-europe-association-2026-02-16_en | Funding | Tunisian entities can join Horizon Europe consortia; target cybersecurity calls in P2. | yes |
| Startup Act benefits portal | https://startup.gov.tn/en/startup_act/benefits_to_Startups | Company setup | Get the label for its benefits, including a foreign-currency account (slow in practice). | yes |
| ANCS decree-law 2023-17 coverage | https://www.webmanagercenter.com/2023/09/12/513507/entree-en-vigueur-du-decret-loi-sur-la-cybersecurite-role-de-lancs/ | Tunisia channel | Mandatory periodic audits mean ANCS-certified auditors can add our checks to their audit toolkit. | yes |
| BCT circular 2026-10 coverage (annual cyber audit) | https://www.webdo.tn/fr/actualite/national/paiement-mobile-la-bct-durcit-les-regles-et-impose-un-audit-cyber-annuel/404596/ | Tunisia segment | Payment institutions need a yearly audit by an ANCS-certified firm; target them in P3. | yes |
| Debian tag2upload | https://wiki.debian.org/tag2upload | Risk / partner | Debian now builds from signed git tags and ignores upstream tarballs; position the tool as a verifier that complements it. | yes |
| Buildroot thread on the xz 5.6.0 bump (Mar 2024) | https://lore.kernel.org/all/20240331092600.0eca553b@windsurf/ | Segment evidence | Proof that embedded build systems ingest upstream release tarballs. | yes |
| chainguard-dev/malcontent | https://github.com/chainguard-dev/malcontent | L1 deterministic | Use its diff mode to flag capability changes between releases (Apache-2.0). | yes |
| google/magika | https://github.com/google/magika | L1 deterministic | Detect fixtures whose real file type does not match their extension or role. | yes |
| zizmorcore/zizmor | https://github.com/zizmorcore/zizmor | L1 workflow checks | Catch TanStack-class risks: pull_request_target, cache use, unpinned actions. | yes |
| ossf/malicious-packages | https://github.com/ossf/malicious-packages | Disclosure / labels | Publish confirmed findings in OSV format (credibility) and reuse the entries as labels. | yes |
| DependencyTrack/dependency-track | https://github.com/DependencyTrack/dependency-track | Enterprise channel | Push verdicts and VEX into the SBOM platform buyers already run; DefectDojo similarly via SARIF. | yes |
| step-security/harden-runner | https://github.com/step-security/harden-runner | Partner | Its runtime CI telemetry (egress, processes) complements our static release checks; candidate integration partner. | yes |
| Qwen/Qwen2.5-Coder-7B-Instruct (Hugging Face) | https://huggingface.co/Qwen/Qwen2.5-Coder-7B-Instruct | L3, paid self-hosted tier | Apache-2.0 local investigator for private code. Qwen/Qwen3-Coder-30B-A3B-Instruct for a higher tier. | yes |
| TuniHack 2019 edition article (OSSEC/ENSI) | https://kapitalis.com/tunisie/2019/11/11/lossec-organise-la-5e-edition-du-tunihack/ | Jury framing | The organisers are an open-source club running a 24h format, so frame Relevance around protecting open source and keep the MVP tiny. | yes |

### Risks

- Incumbents: Socket ($1B), ReversingLabs (TH20106) and Kusari (free for open source) could add a tarball-vs-tag check in one sprint. Mitigation: own the C/embedded build-path niche, become the open standard plus public index, and plan to partner or be acquired.
- Structural fixes shrink the XZ-type market (Debian tag2upload, OSS Rebuild, npm 12). Mitigation: be the verifier that consumes their attestations, and focus on Yocto/Buildroot tarball fetches and on CI poisoning that carries valid provenance.
- No budget line for 'XZ detection'. Mitigation: sell CRA due-diligence evidence and saved audit time, priced per product, not per scan.
- False positives against public maintainers: reputational and defamation exposure. Mitigation: private by default, coordinated disclosure, 'anomaly, not accusation' wording, and human review before any OSV report.
- Trust gap for a new Tunisian security vendor in the EU. Mitigation: open code, reproducible benchmarks, a paper or talk, an EU reseller, and an EU entity later.
- FX and payments: Startup Act foreign-currency accounts are slow in practice. Mitigation: get the label, use the 2025 finance-law route, and invoice EU clients through a partner at first.
- Handling live malware samples. Mitigation: static analysis only; demos use synthetic replicas and nothing is executed.
- Proprietary code sent to a hosted LLM. Mitigation: hosted LLM only for public repos; self-hosted Qwen for private code.
- CRA liability claims. Mitigation: terms state 'evidence supporting due diligence, not certification'.
- Grant uncertainty: NLnet NGI0 Commons closed on 1 Jun 2026, and the GitHub fund and Alpha-Omega favour established projects. Mitigation: apply jointly with a packager or distro.
- Hackathon format: the 2019 precedent was 24 hours. Mitigation: cut scope to two replays plus one false-positive slide.

### Questions for the other debaters

- **To Red Team:** Suppose a second Jia Tan commits the m4 change to git, so the tarball matches the tag, and loads the payload only during 'make check'. Which of our signals still fires, and what is the cheapest way to evade the 'build reads test data' check? Your answer decides whether 'release differs from source' can be the headline promise in the pitch.
- **To ML Engineer:** Can you produce, within the hackathon, a 'Review alerts per 100 clean releases' figure on at least 50 real C/autotools releases? Can you also give the token count per investigation for local Qwen2.5-Coder-7B and for a hosted small model? Those two numbers set the pricing and the gross margin.
- **To Platform Architect:** Autotools tarballs legitimately carry files that are not in git (configure, Makefile.in, gnulib m4 copies). How do we neutralise that noise without a full rebuild on every run? And can the same engine ship as a CLI, a GitHub Action and a Yocto/Buildroot fetch hook by P2? The embedded segment depends on that hook.
- **To Skeptical Judge:** ReversingLabs TH20106, Foreman and Kusari already exist. Will this jury count 'explainable release integrity plus CRA evidence for Tunisian exporters' as innovation, or only the live XZ replay? And for Relevance, should the pitch lead with open-source maintainers (the organisers are an open-source club) or with Tunisian exporters and banks?

## Skeptical Judge (feasibility & jury)

### Thesis

Keep the user's instincts (watch test fixtures, read around a hit, score it), but rebuild the product as a release-integrity gate that asks two questions: does what ships match what was reviewed, and does the build consume opaque data? Deterministic provenance checks run first. An LLM only explains flagged evidence, and every citation it makes is checked by machine. The number shown is a false-alarm p-value against a measured benign baseline, never a "probability of hack". Do not pitch "we detect XZ": Foreman (ICSE-NIER '26) already flagged both xz fixtures with 177 lines of Python. Pitch a static, no-build, evaluated gate with a published false-positive rate and named blind spots. TuniHack 12.0 is a 24-hour build (28-29 Nov 2026, teams of 3-5, theme revealed at 09:30 today), so the MVP covers only autotools/C tarballs plus GitHub release metadata. The biggest risk is theme relevance, not code.

### Positions

- **Q0:** (a) Embedding test files: DROP. (b) Predefined vectors: CHANGE them into versioned rules on extraction idioms and provenance invariants, each with a measured false-alarm rate. (c) Reading beyond a hit: KEEP. It is the strongest part; build it as a bounded investigator whose citations are verified against the files. (d) Confidence score: CHANGE it into a tier, a conformal p-value and an evidence list (see Q4).
  - Evidence: GitHub tree at v5.6.0: the payload fixtures are compressed blobs of 484 B and 35,430 B. They were added in cf44e4b7f5 (2024-02-23, 'Tests: Add a few test files') and updated in 6e636819e8 (2024-03-09). m4/build-to-host.m4 is absent from git. The 5.6.0 macro never names tests/: it runs grep -aErls "#{4}[[:alnum:]]{5}#{4}$" $srcdir/ and then tr | xz -d | /bin/sh. It declares 'serial 30' where upstream gnulib has 'serial 3' (research.swtch.com/xz-script). Path-based vectors would have missed the original attack, and embeddings of compressed bytes encode nothing useful.
- **Q1:** Scope is release integrity: (1) the artifact differs from the source (files present only in the tarball or asset, vendored files that match no upstream version); (2) the build consumes opaque data (extraction idioms); (3) release-metadata anomalies. First users are packagers and companies that consume C tarballs and GitHub release assets. Maintainers come second, as a release gate. npm/PyPI come later, because OSS Rebuild, GuardDog and Socket already cover them.
  - Evidence: The same attack class recurred in 2026. Datadog reports that Cemu v2.6 Linux assets were uploaded by a human account on 7-8 May 2026, 15 months after the bot-built release, with tag, commits and workflows unchanged (about 21,800 downloads). OSS Rebuild lists only npm, PyPI and crates.io.
- **Q2:** Not in the MVP. After the MVP, use them only for precedent retrieval (the nearest known malicious build snippet) and for grouping near-duplicate payloads. When a payload is reused, exact hashes beat embeddings.
  - Evidence: Datadog found the Cemu payload by pivoting on its SHA-256: it was identical to the TanStack/Mistral transformers.pyz payload.
- **Q3:** L0-L3 are deterministic, L4 is statistical, and L5 is an LLM that runs only on HIGH+ findings. The default is static and no-build: never execute a suspect tarball. Sandboxed dynamic tracing comes later. Use a local model for private code and a hosted one for OSS. Estimates: L0-L4 under 60 s per release, excluding download; L5 10-40 s per flagged item; $0 with a local model, cents with a hosted one.
  - Evidence: RAID 2025: the best LLM flagged 209/209 malicious npm updates and 8/2,000 benign ones (0.4%), at a mean of 35.58 s per update. Its smart-diff cut input by 95.4%, and mild obfuscation defeated the models.
- **Q4:** CHALLENGE TO ALL: no 'X% hack' number. With one real attack there is nothing to calibrate a probability against, and LLM-stated confidence is overconfident. Calibrate the false-alarm side instead, where data is plentiful: conformal p = (1 + #{benign baseline scores >= s}) / (n + 1). State the bounds: 0 false CRITICAL alerts in 50/100/200/1,000 benign releases means FPR <= 5.8%/2.95%/1.5%/0.3% (one-sided 95%). Measure recall only on sealed variants written by someone else: 8/10 gives a 95% CI of 44-97.5%, and 18/20 gives 68-99%. Mind the base rate: with a guessed prior of 1e-5 per release, 90% recall and 0.3% FPR still give a PPV of about 0.3%, so the output must be a triage rank plus evidence. Fusion sums per-signal log-likelihood ratios (benign rates from the baseline, attack rates from the variants) and is used only for ranking, because the signals are correlated. The LLM answers fixed yes/no rubric questions with citations, which become features; it never sets the number. Display: CRITICAL/HIGH/INFO, p-value, n, evidence.
  - Evidence: Bates et al., 'Testing for outliers with conformal p-values', Ann. Stat. 2023. Xiong et al. (ICLR 2024) found that LLMs 'tend to be overconfident'. I computed the exact Clopper-Pearson intervals in this session.
- **Q5:** CLI first. Then a GitHub Action on tag push or draft release (a gate before publishing) that emits SARIF. Add a consumer mode that checks Renovate/Dependabot bump PRs, and a distro mode (orig tarball against upstream tag). Each ecosystem adapter is an unpacker plus a generated-file allowlist plus idiom rules. Tell users to enable GitHub immutable releases: they block Cemu-style swaps after publishing, but not an insider who builds a bad tarball.
  - Evidence: Immutable releases reached GA on 28 Oct 2025, with gh release verify-asset. malcontent outputs JSON, YAML and Markdown, but not SARIF.
- **Q6:** The canvas must answer 'who pays?'. Maintainers will not. Possible payers are companies that must vet OSS components (CRA reporting has applied since 11 Sep 2026) and distros or registries through grants (unverified). Model: open core, with a free CLI and Action and paid continuous monitoring of dependency releases that produces audit-ready evidence. Competitors: ReversingLabs Spectra Assure (commercial differential analysis), malcontent diff, OSS Rebuild, and GitHub immutable releases (a free default). Show 3 named pilot targets instead of a TAM slide. The Tunisian angle (the organizer is an open-source club; Tunisian exporters serve EU clients) is a hypothesis to test, not a fact.
  - Evidence: The CRA dates come from several secondary sources (Travers Smith, HLC, Goodwin). ReversingLabs says Spectra Assure flagged lost hardening functions in the malicious liblzma.
- **Q7:** OWNED. Facts: a 24 h build (09:30 on 28 Nov to the 10:00 submission on 29 Nov; final demos 13:00-16:00), teams of 3-5, theme revealed at the start. That is about 60 person-hours for 4 people (estimate). MVP: a CLI, `scan --repo URL --tag T --artifact FILE`, for autotools/C plus GitHub release metadata, covering L0-L4 with HTML and SARIF output. Add L5 only if it works by H16. PLAN: H0-1: theme check, scope freeze, and a scripted fetch of the xz git repo, the Debian snapshot tarballs (5.4.5, 5.6.0-0.1, 5.6.1-1, 5.6.1+really5.4.5) and 50-100 benign orig tarballs with their upstream tags. H1-8: A builds the diff, the generated-file allowlist and the pristine-m4 hash DB (gnulib, autoconf-archive, automake, libtool, gettext); B builds the idiom rules and the Magika, history and release signals; C writes 10 sealed red-team variants (hash posted at H8); D builds the report, SARIF and pitch. H8-14: baseline run, per-rule rates, fusion, p-values. H14-18: unseal the variants and score them once, with no tuning afterwards. H18-21: LLM and Action YAML. H21-24: code freeze at 08:30, three rehearsals, a backup video, submission. METRICS: M1, xz 5.6.0 and 5.6.1 reach CRITICAL with zero xz-specific strings in the rules (grepped live). M2, 5.4.5 and 5.6.1+really5.4.5 produce no CRITICAL. M3, at least 50 benign releases with at most 1 false CRITICAL, and the bound shown. M4, at least 7/10 sealed variants at HIGH+, with the misses shown. M5, at most 60 s per static scan. M6, zero unverifiable citations. M7, a replay in which the alarm fires on the 24 Feb 2024 tarball, 2 days before Debian unstable and 34 days before disclosure. DEMO (5 min): the XZ and Cemu problem; a live scan of xz 5.6.0 with its SHA-256 checked against snapshot.debian.org; 5.4.5 comes back clean; the jury picks a number from the cached baseline and we scan it live; the sealed-variant table, misses included; metrics; roadmap. CUT: embeddings and vector DB, any training, 'probability of hack', web app and auth, npm/PyPI/Maven/GitLab (one slide only), dynamic tracing (stretch goal, network-off container), a GitHub App, and the LLM if it is late. If you are in PitchHack (2 people, no code), present the BMC, the architecture and a recorded run.
  - Evidence: tunihack.ossec.me FAQ (JS bundle): '24-hour hackathon'; 'TuniHack teams have 3 to 5 members. PitchHack teams have 2 members'; projects are published on the club's GitHub. The Debian snapshot API lists 5.6.0-0.1/0.2, 5.6.1-1, 5.6.1+really5.4.5-1 and 5.4.5-0.x. The swtch timeline gives the tarball on 2024-02-24, Debian unstable on 02-26 and disclosure on 03-29.
- **Q8:** Build on Magika, malcontent (as a CLI), Semgrep (later), a local Qwen2.5-Coder-7B, the Debian snapshot archive plus the xz git history (for the demo), and the DataDog and OSSF datasets (after the MVP). Do not build on Juul/xz-backdoor-scan (no license, 0 stars, XZ signature only), and do not bundle third-party YARA rules.
  - Evidence: I checked GitHub and Hugging Face API metadata this session; the licenses are listed under resources.
- **Q9:** OWNED. The top three: (1) relevance, because the theme was revealed at 09:30 today and past themes were never about security; (2) false positives, because a naive tarball-vs-git diff fires on nearly every autotools release (estimate: configure, Makefile.in and aclocal.m4 are generated); (3) overfitting to one real attack. The full list is under risks.
  - Evidence: Past themes from the site: Data Science, SmartGov, Trust on Social Media, AI in Healthcare, Education.
- **Q10:** P0 is the hackathon. P1 (weeks 1-6): scan 1,000 Debian orig tarballs against their upstream tags, publish the per-rule FPR, ship the Action with SARIF. Exit: at most 3 false CRITICAL per 1,000, and at least 80% recall on 50 variants written by outsiders (OSSEC CTF players, for example). P2 (months 2-4): sandboxed dynamic phase tracing (strace first, then Tetragon), CMake/Meson, npm/PyPI through OSS Rebuild and GuardDog. Exit: 3 external packagers using it, with at most 1 false CRITICAL per 100 scans. P3 (months 4-9): consumer mode for dependency PRs, an org dashboard, CRA evidence export. Exit: 1 paying pilot or a grant.

### Proposed architecture

```text
INPUT: repo@tag + release artifact(s) + release API metadata (uploader, timestamps, signer)
L0 Fetch and normalize [deterministic]: hash, unpack in a sandbox, NEVER build.
L1 Provenance diff, artifact <-> tag [deterministic]:
   - files only in the artifact, or modified relative to the tag
   - generated-file allowlist (configure, Makefile.in, aclocal.m4, ...)
   - pristine-vendor DB: every vendored m4/*.m4, whether in the tarball OR in git, must hash-match a known upstream version. An unknown hash, or a serial above the upstream maximum, is CRITICAL (xz: 'serial 30' vs 3).
L2 Build-script idiom rules [deterministic] on configure.ac, *.m4, Makefile.am/in, CMakeLists (later package.json, setup.py): binary recursive grep over $srcdir, eval of assembled strings, tr byte maps, decompress|sh, head/tail -c slicing.
L3 Weak signals [deterministic]: binary or opaque test fixtures (Magika type vs extension, entropy), a fixture changed with no test-code change, a new signer or uploader, a bot->human asset uploader, an asset added long after the tag.
L4 Fusion [statistical]: sum of per-signal log-LRs -> conformal p-value against the benign baseline -> tier.
L5 Investigator [LLM, HIGH+ only; local Qwen2.5-Coder-7B or hosted]: reads +-50 lines, git blame, commit and release metadata, and answers 5 fixed rubric questions with file:line citations. Citations are verified. Scanned text is treated as hostile (prompt injection). It may downgrade with evidence but never upgrade on its own.
L6 Output: JSON evidence -> SARIF (code scanning), HTML report, exit code (release gate); a GitHub Action wraps the CLI.
LATER: dynamic build-phase tracing in a network-off container (Foreman's phase-permission idea, using strace/Tetragon instead of stat() atime).
Cost and latency (estimates): L0-L4 <60 s per release; L5 10-40 s per flagged item; local $0.
```

### Resources proposed

| Name | Link | Part of the system | How to use it | Checked by debater |
|---|---|---|---|---|
| TuniHack 12.0 official site | https://tunihack.ossec.me/ | Planning / jury | Source for the format: 24 h build, teams of 3-5, theme revealed at the start, demos 13:00-16:00 on 29 Nov, projects published on the club's GitHub. | yes |
| Foreman: Build Code is Still Code (arXiv 2601.08995) | https://arxiv.org/abs/2601.08995 | Prior art / later dynamic layer | Cite it and set our work apart (it is dynamic, uses a manual JSON spec, covers xz only and has no FP evaluation). Reuse its phase-permission model in P2. | yes |
| tukaani-project/xz | https://github.com/tukaani-project/xz | Demo / ground truth | Replay tags v5.4.5..v5.6.1. Commits cf44e4b7f5 and 6e636819e8 are the fixture signals. Use metadata and git only. | yes |
| Debian snapshot: xz-utils | https://snapshot.debian.org/mr/package/xz-utils/ | Demo artifacts | Fetch the real orig tarballs and .asc files for 5.6.0-0.1, 5.6.1-1, 5.4.5 and 5.6.1+really5.4.5 inside a sandbox. Show the SHA-256 live, and never commit the tarballs. | yes |
| The xz attack shell script (Russ Cox) | https://research.swtch.com/xz-script | L1/L2 rule design, test oracle | Source for the m4 internals (serial 30 vs 3, marker grep, stage gates), used to write generic rules and expected outputs. | yes |
| Timeline of the xz attack | https://research.swtch.com/xz-timeline | Demo replay | Dates for the time-travel slide: tarball 2024-02-24, Debian 02-26, disclosure 03-29. | yes |
| chainguard-dev/malcontent | https://github.com/chainguard-dev/malcontent | L3 complement | Run its diff mode on the previous vs new release archive to get capability deltas, as an extra signal (Apache-2.0). Keep --third-party rules off. | yes |
| google/magika | https://github.com/google/magika | L3 fixture typing | Get the content type of each test fixture and flag type/extension mismatches and opaque blobs (Apache-2.0). | yes |
| ossf/scorecard | https://github.com/ossf/scorecard | L3 features / gap evidence | Use its repo-hygiene features as inputs. Its Binary-Artifacts check exempts testdata, which is the gap we target. | yes |
| google/oss-rebuild | https://github.com/google/oss-rebuild | P2 npm/PyPI/crates provenance | Consume its rebuild attestations instead of rebuilding those ecosystems ourselves. | yes |
| DataDog/guarddog | https://github.com/DataDog/guarddog | P2 L2 rules for npm/PyPI | Borrow its install-script and obfuscation heuristics when we add those ecosystems (Apache-2.0). | yes |
| DataDog/malicious-software-packages-dataset | https://github.com/DataDog/malicious-software-packages-dataset | P2 evaluation | Recall corpus for the npm/PyPI idiom rules. | yes |
| ossf/malicious-packages | https://github.com/ossf/malicious-packages | Precedent retrieval / labels | OSV reports used as precedents for the investigator, and the only place where embeddings might help. | yes |
| semgrep/semgrep | https://github.com/semgrep/semgrep | L2 engine (post-MVP) | Rules for shell, Python and JS build scripts; m4 stays regex. Invoke it as a CLI (LGPL-2.1). | yes |
| zizmorcore/zizmor | https://github.com/zizmorcore/zizmor | CI-tampering scope | Run it on the release repo's workflows and ingest the findings instead of reimplementing them. | yes |
| step-security/harden-runner | https://github.com/step-security/harden-runner | Complement | Monitors runtime egress of release jobs. Recommend it to users; do not rebuild it. | yes |
| cilium/tetragon | https://github.com/cilium/tetragon | P2 dynamic layer | eBPF file-access tracing per build phase, replacing Foreman's atime approach. | yes |
| Qwen/Qwen2.5-Coder-7B-Instruct | https://huggingface.co/Qwen/Qwen2.5-Coder-7B-Instruct | L5 local investigator | Run it on a local server for private repos (Apache-2.0). It produces only rubric answers and citations. | yes |
| nomic-ai/nomic-embed-code | https://huggingface.co/nomic-ai/nomic-embed-code | Post-MVP precedent retrieval | Optional nearest-precedent search over known malicious build snippets. Not part of the MVP. | yes |
| RAID 2025: LLM detection of malicious npm updates | https://ldklab.github.io/assets/papers/raid25-llmdetection.pdf | L5 benchmark | Baseline for FPR and latency (0.4%, 35.58 s). Copy its smart-diff idea to cut tokens. | yes |
| Bates et al., Testing for Outliers with Conformal p-values | https://arxiv.org/abs/2104.08279 | L4 calibration | Method for p-values against a benign-only baseline. | yes |
| Xiong et al., Can LLMs Express Their Uncertainty? | https://arxiv.org/abs/2306.13063 | Q4 justification | Evidence for why LLM-stated confidence is never shown as the score. | yes |
| Datadog: backdoored Cemu release (May 2026) | https://securitylabs.datadoghq.com/articles/backdoored-cemu-release-teampcp-supply-chain-campaign.md | L3 release-metadata rules; pitch | Second real case. Rules: bot->human uploader, asset added long after the tag, paths absent from source. | yes |
| GitHub immutable releases GA | https://github.blog/changelog/2025-10-28-immutable-releases-are-now-generally-available/ | Competitor / mitigation | Recommend it in reports. It shows the limit of the platform fix: it does nothing against an insider-built tarball. | yes |
| EU CRA reporting obligations | https://digital-strategy.ec.europa.eu/en/policies/cra-reporting | Why now / BMC | Reporting has applied since 11 Sep 2026. I took the date from secondary summaries; confirm it on this page. | yes |
| Juul/xz-backdoor-scan | https://github.com/Juul/xz-backdoor-scan | Do NOT build on | No license, 0 stars, last push April 2024, XZ signature only. Use it at most as a reference oracle. | yes |

### Risks

- Relevance: the theme was revealed at 09:30 today, and past themes were never about security. Mitigation: decide in the first 30 minutes. Use an honest bridge (trust, open source, sovereignty) or pivot; never force-fit.
- Novelty attack from an informed juror (Foreman, malcontent diff, OSS Rebuild, ReversingLabs, GitHub immutable releases). Mitigation: one prior-art slide; claim only a static no-build provenance check, the pristine-vendor DB, a measured FPR and explanations.
- False positives: autotools tarballs always contain generated files; security projects ship corrupt or malicious fuzz fixtures; Scorecard already exempts testdata. Mitigation: a generated-file allowlist, the pristine-vendor DB, per-rule measured rates, suppressions with written justification, and only CRITICAL blocks a release.
- Evasion: commit the macro to git (no diff), keep the upstream serial, move the payload to docs/ or .po files, use CMake or CI, change the marker. Mitigation: run the vendor and idiom rules on git too; sealed red-team variants; dynamic tracing later; publish the blind spots.
- Overfitting to n=1. Mitigation: zero XZ strings in the rules (grepped live), sealed variants, and a second real pattern (Cemu release metadata).
- Malware handling: the tarballs are real backdoors, and projects get published on the club's GitHub. Mitigation: never commit tarballs or fixtures; ship SHA-256 hashes plus a fetch script; analyze statically; do any build in a network-off container.
- Licensing: Juul's scanner has no license; GitHub reports NOASSERTION for the Elastic and Neo23x0 rule repos; malcontent's third-party rules 'may have licensing restrictions'. Mitigation: write our own Apache-2.0 rules and call tools as CLIs.
- LLM: hallucinated citations, prompt injection planted in scanned files, code privacy. Mitigation: verify every citation; the LLM cannot raise severity; offer a local model.
- Demo failure (Wi-Fi, API quota). Mitigation: cache every artifact, keep a local fallback, record a backup video.
- Adoption: maintainers mute noisy bots. Mitigation: target packagers first, default to INFO, block only on CRITICAL.

### Questions for the other debaters

- **To Red Team:** Will you deliver 10 sealed variants before H8? Which ones beat L1 and L2 together, for example stage-1 logic placed in project-owned configure.ac (not a vendored macro) with none of my listed idioms?
- **To ML Engineer:** With 1 real positive and at most 20 synthetic ones, what trains your model, and how do you measure its false-alarm rate? Name one signal where an embedding beats a hash or regex, and give a number.
- **To Platform Architect:** How do you get build-path evidence without executing a hostile tarball? How do release-level findings (no file:line) map into SARIF? Can the Action gate a draft release before an immutable publish?
- **To Business Strategist:** Name 3 organizations that would pilot within 90 days, and say why they would not just use the free combination of immutable releases, OSS Rebuild and malcontent. What evidence shows a Tunisian buyer has a legal or contractual obligation?
- **To All:** The theme was revealed at 09:30 today. What is the one honest sentence linking this project to it? If there is none, are we pivoting?
