# Debate context: detecting XZ-style backdoors

Date: 28 November 2026
Status: the five-agent debate is running (workflow run `wf_6b05142b-487`). The result will go in a separate file when it finishes.

## 1. What the debate must produce

The question: "If you were in my place, what would you suggest?" The answer must give:

- An architecture that is:
  - **strong**: an attacker who knows the tool can't easily get around it
  - **feasible**: buildable for the hackathon
  - **adaptable**: works for other languages and attack types
  - **deployable**: easy to install in real pipelines
- Specifications.
- A roadmap.
- Open-source projects, GitHub repos, or Hugging Face models and datasets to build on. For each one: the link, how to use it, and which part of the system it serves.
- A Business Model Canvas (BMC).

Context: this is for TuniHack 12.0. From our earlier conversation, the jury scores include Relevance and Innovation. The other criteria, the team size and the duration are not known yet.

## 2. The original idea

> Remember the XZ attack of 2024 by Jia Tan. Create a protection model that can see whether test files were injected: embed all the test files and keep predefined vectors that may be used to inject the tests. If it finds them, it reads beyond them to check whether this is really an attempt to create a backdoor, then gives a confidence score to say whether it is really a hack.

It has four parts. The debate must judge each one (keep, change or drop):

| Part | What it does |
|---|---|
| (a) | Embed all test files |
| (b) | Match them against predefined injection vectors |
| (c) | On a match, read beyond it to judge whether it is a real backdoor attempt |
| (d) | Output a confidence score |

## 3. Background: how the XZ attack worked

Some of these details are being fact-checked during the debate.

- **Target:** XZ Utils and its liblzma library, which compresses data on most Linux systems. The malicious versions were 5.6.0 and 5.6.1 (CVE-2024-3094). Andres Freund found it on 29 March 2024, before it reached most stable distributions.
- **Social engineering:** "Jia Tan" spent about two years contributing and earning trust. Meanwhile, sock-puppet accounts (fake identities) pressured the original maintainer to hand over control.
- **Where the payload hid:** in two binary test files, `tests/files/bad-3-corrupt_lzma2.xz` and `tests/files/good-large_compressed.lzma`. They looked like ordinary "corrupt archive" test data.
- **How it was activated:** a modified `m4/build-to-host.m4` existed only in the release tarball (the downloadable source archive), not in the git repository. During the build, it pulled the payload out of the test files and linked it into liblzma.
- **What it did:** the backdoored liblzma hijacked the `RSA_public_decrypt` function in the SSH server (sshd) through a mechanism called IFUNC. Whoever held the attacker's private key could then run commands on the server.

## 4. First critique of the idea

1. **The payload wasn't readable code.** It was compressed binary data inside the test files. An embedding (a vector that captures meaning) of a compressed blob captures nothing useful.
2. **Predefined vectors are easy to evade.** They behave like fuzzy signatures. An attacker can re-encode, re-compress or change the extraction trick to get past them.
3. **Many false alarms.** Security tools and compression libraries legitimately ship test files that look malicious or corrupt.
4. **The score can't be calibrated honestly.** There are too few real XZ-style cases.
5. **Suggested pivot:**
   - **Fixed structure checks first:** Does the build or release step read from the test folder? Is there a binary, random-looking (high-entropy) test file with no script that generates it? Does the release tarball differ from the git tag? Did a test file change in a commit where no test uses it?
   - **Then an LLM "investigator"** reads around each flag: who changed it, and what the build does with it. It then gives a score backed by evidence.
   - **Embeddings become a small helper:** similarity to known attack tricks, and finding similar past cases.
   - **Demo:** replay xz's real history plus the 5.6.0 tarball, and show the alarm firing before 29 March 2024.

## 5. Prior art found so far

| Work | What it shows | Link |
|---|---|---|
| Foreman, "Build Code is Still Code" | Keeps the build phase isolated from test files. Reportedly flagged the two xz test files without xz-specific rules | https://arxiv.org/pdf/2601.08995 |
| SANS white paper, "Untested" | Commercial tools don't examine test folders closely, and little tooling covers this gap | https://www.sans.org/white-papers/untested-an-overlooked-link-software-supply-chain |
| RAID 2025: LLM detection of malicious npm updates | LLMs can judge package update diffs | https://ldklab.github.io/assets/papers/raid25-llmdetection.pdf |
| Binary Diff Summarization with LLMs | Includes an xz case study | https://arxiv.org/pdf/2509.23970 |
| OSS poisoning risk matrix | Scores projects for poisoning risk | https://web3.arxiv.org/pdf/2511.13341 |
| XZ-specific scanners and rules | Catch only xz itself | https://www.helpnetsecurity.com/2024/04/08/detect-xz-backdoor/ and https://github.com/Juul/xz-backdoor-scan |

Recalled from memory and being verified during the debate:
- OpenSSF Scorecard's "Binary-Artifacts" check
- Reproducible Builds and diffoscope
- Google OSS Rebuild
- Chainguard malcontent
- Google Magika
- DataDog GuardDog
- OpenSSF package-analysis and malicious-packages
- zizmor
- StepSecurity Harden-Runner
- eBPF tracers (Tetragon, Falco, Tracee)

## 6. Questions the debate must settle

| # | Question |
|---|---|
| Q0 | Verdict on each part of the idea, (a) to (d): keep, change or drop, and why |
| Q1 | Scope: XZ-style test-file and build-path backdoors only, or broader release and CI tampering? For whom first? |
| Q2 | Where do embeddings and vector search add real value, if anywhere? |
| Q3 | Detection architecture: layers and their order; what is fixed rules vs ML vs LLM; local vs hosted models (privacy of company code); time and cost per scan |
| Q4 | Confidence score: how to compute it and calibrate it honestly with very few real attacks, and how to present it |
| Q5 | Deployment: GitHub App, GitHub Action, GitLab CI, CLI, release gate, or scanning on the registry or Linux-distribution side; outputs (SARIF reports, PR checks, dashboard); support for other ecosystems (C/autotools, CMake, npm, PyPI, Maven) |
| Q6 | Business Model Canvas, all 9 blocks, with a Tunisian/MENA angle and a global one; competitors; why now (for example the EU Cyber Resilience Act dates) |
| Q7 | Hackathon MVP: exact scope, demo script, success metrics, what to cut |
| Q8 | Open-source and Hugging Face building blocks: which ones, and for which part |
| Q9 | Top risks (false positives, evasion, adoption, competition, legal and licensing) and how to reduce them |
| Q10 | Roadmap after the hackathon: phases, deliverables, and what must be true before moving to the next phase |

## 7. The five debaters

| Role | Thinks like | Owns |
|---|---|---|
| Red Team | Jia Tan. Tries to evade every proposed detector | Q0, Q1, Q2 (evasion side), Q9 |
| ML Engineer | Gives the embedding idea its fairest hearing. Covers models and score calibration | Q0, Q2, Q3 (AI layers), Q4, Q8 |
| Platform Architect | DevSecOps. Covers CI and GitHub integration, and reusing OpenSSF tools | Q3 (system side), Q5, Q8, Q10 |
| Business Strategist | Covers the BMC, competitors, regulation (EU CRA), the Tunisian market and funding | Q6, plus the business side of Q1 and Q10 |
| Skeptical Judge | The toughest TuniHack juror. Covers feasibility, the demo and the cut list | Q7, Q9, and challenges everyone on Q4 |

## 8. How the debate runs

1. **Opening:** each debater researches on the web alone and states a position.
2. **Rebuttal:** each one reads all the openings, attacks the weakest claims, concedes where others are right, and revises their position.
3. **Moderator:** lists what they agree on, the decisions still in dispute, and the facts to check.
4. **Final vote:** each debater votes on every disputed decision, with a confidence level and reasons.
5. **Verification:** link checkers test every proposed repo, model, dataset and paper (does it exist, its licence, its activity, its fit). Fact-checkers check the disputed claims.
6. **Writing:** a writer turns the debate record into the recommendation. Only verified links are allowed.
7. **Critique:** an adversarial critic reviews the draft, reading it as a juror, as a security engineer and as the person who asked. The writer then fixes the issues.

## 9. Rules for every agent

- Don't read anything in this project folder.
- Don't download or run any package, tarball, binary, model or dataset. Only web pages and public API metadata are allowed.
- Never put personal details in a web search.
- Every recommended resource must be a real URL seen during the research, with what it is, where it fits and how to use it.
- Numbers over adjectives. Label estimates as estimates.
- Change your mind when the evidence is better.

## 10. What the final recommendation will contain

- A verdict and what happens to each part of the original idea
- The debate's decisions, with vote splits
- The threat model and scope
- The architecture (diagram and components)
- Specifications: requirements, the list of detection signals, the score method, interfaces and tech stack
- A table of building blocks with links, how to use each and where it fits
- The hackathon MVP plan and demo script
- The roadmap
- The Business Model Canvas, competitors and why now
- Risks and how to reduce them
- The evaluation plan
- Open questions only you can answer
