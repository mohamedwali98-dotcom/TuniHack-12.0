# PRODUCT — what we build and why (v2, Sat 28 Nov 2026, 20:30)

This file overrides `docs/SPEC.md` where they differ. SPEC stays the detailed reference for the
parts that did not change (data models, `decide()` order, lanes, the sealed model box).
Organisers' rules: `docs/Specification_book.pdf`.

## The problem

In the AI era every business, from banks to small fintechs, is wiring AI into its workflows to
automate and accelerate them. Each AI system it adds is a new door an attacker can reach: a chatbot
that reads documents, an agent that can move money, a model or library downloaded from a hub.
These systems need a protection layer that fits the company's needs and plugs in without
rebuilding the app.

## Target

- **B2B, finance first:** banks, fintechs, payment institutions. Tunisia first, then MENA.
  Other sectors are future work: say "we plan to extend to", never claim them.
- **Buyer:** the security lead (CISO) or head of digital. **Users:** their AI and ML teams.
- **Demo customer:** "Banque Démo" (fictional): its customer chatbot, its payment agent, its ML team.
- Company conversations: claim only the ones that really happened. Otherwise say "target design partners".

## Tagline (working, team to confirm)

- **"AI that works for your bank, never for the attacker."**
- One-line description: "One protection layer for every AI system a bank runs: chatbots, agents and models."
- Other candidates: "Deploy AI in finance without opening new doors to attackers."
- The old line "Your AI can read anything. It obeys only you." is retired from the pitch (it sounds
  consumer-facing). The principle under it stays.

## The principle (the engineering rule, unchanged)

Information may enter from anywhere; authority comes only from the owner (the bank and its customer).
Outside content can inform an AI system but never command it. We make attacks powerless instead of
guessing which text is an attack. Pitch line: *"Others hunt for the holes. We make sure nothing that
comes through a hole has authority."*

## Three axes, one product

Each axis is a plug. A company plugs in only the axes it runs (that is also the pricing unit).
Each owner decides how deep to go; plans list a core and a menu (`docs/plans/<name>.md`).

| | Axis 1: RAG and chatbots | Axis 2: Agents | Axis 3: MLOps |
|---|---|---|---|
| Owner | Faouzi (+ LLM ops, dashboard) | Hedi (+ agent ops), Eya helps | Wali (+ shared ops) |
| Plug, switch | LLM plug :8100, `OPENAI_BASE_URL` | tool plug :8200, `TOOLS_BASE_URL` | model plug :8300, `HF_ENDPOINT`, `PIP_INDEX_URL` |
| Rule | Outside content can inform an answer, never steer it | Only the owner authorises actions; destination, amount, recipient never come from outside content | Data never becomes code; what ships must match what was reviewed |
| Threats (OWASP LLM Top 10 2025) | indirect injection via retrieved content (LLM01), KB poisoning (LLM04), cross-customer leaks (LLM02, LLM08), memory poisoning, denial of wallet (LLM10) | injection turned into actions (LLM01, LLM06), exfiltration through tool arguments, "pay this invoice" abuse | booby-trapped model files, poisoned releases of AI libraries (LLM03 supply chain), XZ-style payloads in data files |
| AI part (substantive) | document rebuilder, explainer | mandate writer, tool mapper | release investigator |
| Detector to beat | prompt-injection classifier on Derja/French rewordings | same classifier, AgentDojo banking + held-out | picklescan / ModelScan |

**Shared core:** one lane per user (an attacked user's AI loses its hands, not its voice; other users
untouched), a receipt for every decision, the dashboard (:8400), reason codes, explanations in Derja,
French, English and Arabic, one blind held-out set (Eya), one evaluation runner (Wali).

**MLOps research:** `docs/xz-guard/` holds the XZ-Guard debate (round 1 only; links checked by the
debaters, not independently). Use its invariants. Its scope (C build pipelines, CRA business) is not ours.

## Integration claim (say exactly this)

Today: any app that talks to an OpenAI-compatible API, any HTTP tool server, any `huggingface_hub`
or `pip` client. One address change per axis; show that diff in the video. MCP tool servers and
other model hubs are roadmap. Never claim "any system".

## Detection (jury-approved, 28 Nov)

- The product is protection. Detection may appear only as (1) a **baseline** we beat on the same
  unseen cases, or (2) an **early-warning signal** that can only add caution (hold, ask, hands off).
- Never: a decision that depends on a classifier saying "safe". Never accuse a person or a document;
  say which authority is missing.
- Real cases where detection failed (use in the pitch): EchoLeak got past Microsoft's own
  cross-prompt-injection classifiers; nullifAI models got past picklescan; PoisonedRAG reports that
  perplexity-based detection and paraphrasing are insufficient.

## Evidence plan (Technical quality 20 pts + Responsible AI 15 pts)

- Headline table per axis: detector vs us on the same unseen cases, per language (Derja, French,
  English, Arabic): attacks that got through, legitimate requests blocked, latency. If the detector
  wins somewhere, report it.
- At least one concrete false negative per axis, explained.
- Fairness: false-refusal rate per language (book §9.2 names fairness).
- Untested and stated: attacks designed specifically against our AI helpers.
- Every number comes from a file in `eval/results/`.

## Market and competition (checked 28 Nov 2026; reported prices are estimates)

- **The market is real.** Forrester counts eight major vendors that spent upwards of $2.0B on AI
  security startups in about 18 months. Palo Alto Networks bought Protect AI (Apr 2025, reported
  >$500M); SentinelOne bought Prompt Security (Aug 2025, ~$250M reported); Check Point bought Lakera
  (Sep 2025); F5 bought CalypsoAI ($180M, Sep 2025).
- **Finance wants it.** The Bank of England / FCA 2026 survey of AI in UK financial services
  (26 Oct 2026): generative AI is 56% of reported AI systems; top concerns include data protection
  and security, third-party and supply-chain risk, and GenAI risks such as prompt injection and data
  leakage. Those are our three axes. (UK data: say so on the slide.)
- **Biggest competitor shape:** Palo Alto Prisma AIRS covers model scanning, runtime protection and
  agent security in one platform. "Three axes in one product" is not unique.
- **Our difference:** (1) finance-ready rules out of the box (transfers, IBAN/RIB, beneficiaries,
  statements); (2) Derja, French and Arabic; (3) runs on the bank's own servers with a local model,
  so customer data never leaves; (4) makes attacks powerless instead of guessing, with a receipt per
  decision for auditors and regulators (the headline table must prove it); (5) priced for MENA banks
  and fintechs that global platforms do not target.
- **Honest verdict:** a credible regional entry point (MENA finance), not a global platform. The book
  asks for "a realistic pathway to real-world deployment" (§10); this is one.
- To check before claiming: Central Bank of Tunisia (BCT) circulars on cybersecurity and AI.

## Evidence wall: news and papers

Verified 28 Nov 2026 (search results; open the primary source before quoting numbers):

| Axis | Item | What it shows | Link |
|---|---|---|---|
| RAG | Moffatt v. Air Canada, 2024 BCCRT 149 (14 Feb 2024) | the company is liable for what its chatbot says | https://www.americanbar.org/groups/business_law/resources/business-law-today/2024-february/bc-tribunal-confirms-companies-remain-liable-information-provided-ai-chatbot/ |
| RAG | EchoLeak, CVE-2025-32711 (M365 Copilot, CVSS 9.3, fixed May 2025) | zero-click data theft by a crafted email; bypassed injection classifiers | https://www.securityweek.com/echoleak-ai-attack-enabled-theft-of-sensitive-data-via-microsoft-365-copilot/ |
| RAG | PoisonedRAG (Zou et al., USENIX Security 2025, arXiv 2402.07867) | 5 poisoned texts per question → ~90% attack success in a DB of millions | https://www.usenix.org/conference/usenixsecurity25/presentation/zou |
| MLOps | nullifAI (ReversingLabs, Feb 2025) | malicious pickles on Hugging Face that picklescan missed | https://www.reversinglabs.com/blog/rl-identifies-malware-ml-model-hosted-on-hugging-face |
| Market | Forrester, Securing AI's M&A feeding frenzy | >$2.0B spent by 8 vendors | https://www.forrester.com/blogs/securing-ais-ma-feeding-frenzy-is-on |
| Market | SentinelOne acquires Prompt Security | deal date and scope | https://siliconangle.com/2025/08/05/sentinelone-acquires-ai-security-startup-prompt-security/ |
| Finance | Bank of England, AI in UK financial services 2026 | GenAI share, top risks | https://www.bankofengland.co.uk/report/2026/artificial-intelligence-in-uk-financial-services-2026 |
| Competitor | Palo Alto Prisma AIRS | model scanning + runtime + agents | https://www.paloaltonetworks.com/prisma/prisma-ai-runtime-security |

To verify before any slide (from memory or from the debaters; Eya task E6):

- Agents: AgentDojo (Debenedetti et al., NeurIPS 2024, arXiv 2406.13352); Greshake et al. 2023,
  indirect prompt injection (arXiv 2302.12173); CaMeL, "Defeating Prompt Injections by Design"
  (Google DeepMind 2025, arXiv 2503.18813): closest prior art for the agents axis, cite it.
- RAG: Spotlighting (Hines et al., Microsoft 2024, arXiv 2403.14720).
- MLOps: xz backdoor CVE-2024-3094 (https://research.swtch.com/xz-script); Ultralytics PyPI
  compromise Dec 2024 (https://blog.pypi.org/posts/2024-12-11-ultralytics-attack-analysis/);
  JFrog 2024 report of malicious models on Hugging Face; CVE-2025-32434 (`torch.load` weights_only
  bypass); Foreman, "Build Code is Still Code" (arXiv 2601.08995).
- Frameworks: OWASP Top 10 for LLM Applications 2025 (genai.owasp.org); MITRE ATLAS.
- More candidate links: resource tables in `docs/xz-guard/01-round1-openings.md` (debater-checked only).

## Open questions (ask the team, never assume)

Product name · tagline · official report template and submission link · pitch 5 or 6 minutes ·
who presents.
