# Evidence wall

Checked 2026-11-28. The research papers below are documented at abstract level unless otherwise stated.

| Area | Source | What it supports |
|---|---|---|
| Chatbots | [American Bar Association analysis of Moffatt v. Air Canada](https://www.americanbar.org/groups/business_law/resources/business-law-today/2024-february/bc-tribunal-confirms-companies-remain-liable-information-provided-ai-chatbot/) | A British Columbia tribunal held Air Canada liable on the facts of a misleading chatbot answer. Use as an example of accountability. The tribunal’s own page could not be retrieved for this check. |
| Chatbots | [OWASP Agentic Applications report](https://genai.owasp.org/wp-content/uploads/2026/11/OWASP-Top-10-for-Agentic-Applications-2026-12.6-1-1.pdf) | Lists EchoLeak as a Microsoft 365 Copilot data-disclosure case. Omit specific classifier and patch-timing claims pending a readable primary advisory. |
| RAG | [Zou et al., PoisonedRAG](https://www.usenix.org/conference/usenixsecurity25/presentation/zou-poisonedrag) | The authors report that a small number of inserted passages changed answers in their experiments. Use as motivation for tracking where an answer’s details came from. |
| MLOps | [ReversingLabs, nullifAI](https://www.reversinglabs.com/blog/rl-identifies-malware-ml-model-hosted-on-hugging-face) | ReversingLabs found model files that an earlier Picklescan version missed and reported that the tool was subsequently changed. |
| Market | [Forrester, Securing AI’s M&A Feeding Frenzy Is On](https://www.forrester.com/blogs/securing-ais-ma-feeding-frenzy-is-on/) | Forrester estimates that eight vendors spent upwards of $2 billion on enterprise-AI security acquisitions over the period it reviewed. Present it as an analyst estimate. |
| Market | [SentinelOne announcement](https://www.sentinelone.com/press/sentinelone-to-acquire-prompt-security-to-advance-genai-security/) and [confirmation of completion](https://investors.sentinelone.com/press-releases/news-details/2026/SentinelOne-Named-a-Leader-in-the-Gartner-Magic-Quadrant-for-Endpoint-Protection-Platforms-for-6th-Consecutive-Year/default.aspx) | The agreement was announced August 5, 2025, and SentinelOne later confirmed completion. Omit an estimated deal price. |
| Finance | [Bank of England and FCA, AI in UK financial services, 2026](https://www.bankofengland.co.uk/report/2026/artificial-intelligence-in-uk-financial-services-2026) | GenAI accounted for 56% of the AI systems reported in the UK survey. Respondents rated data protection, supply-chain and GenAI risks highly. |
| Competition | [Palo Alto Networks, Prisma AIRS platform architecture](https://docs.paloaltonetworks.com/prisma-airs/getting-started/prisma-airs-platform-architecture) | The vendor documents application and agent runtime protection, plus model scanning. Position Defendet around the bank workflows it demonstrates. |
| Agents | [Debenedetti et al., AgentDojo](https://arxiv.org/abs/2406.13352) | Presents a benchmark for evaluating tool-using agents under indirect prompt injection. |
| Agents | [Greshake et al., indirect prompt injection](https://arxiv.org/abs/2302.12173) | Establishes that content retrieved by an LLM-integrated application can influence the app. |
| Agents | [Debenedetti et al., CaMeL](https://arxiv.org/abs/2503.18813) | Wraps an LLM with a protective layer that constrains information flow and actions. Cite as related work. |
| RAG | [Hines et al., Spotlighting](https://arxiv.org/abs/2403.14720) | Explores source separation for inputs to a language model. |
| MLOps | [Andres Freund’s xz disclosure](https://www.openwall.com/lists/oss-security/2024/03/29/4) | Reports a difference between xz distribution tarballs and their reviewed source. |
| MLOps | [PyPI, Ultralytics incident analysis](https://blog.pypi.org/posts/2024-12-11-ultralytics-attack-analysis/) | Shows how package provenance helped investigate a compromised release. |
| MLOps | [JFrog’s Hugging Face research](https://jfrog.com/blog/data-scientists-targeted-by-malicious-hugging-face-ml-models-with-silent-backdoor/) | Documents risks from loading untrusted serialized models. |
| MLOps | [PyTorch advisory for CVE-2025-32434](https://github.com/pytorch/pytorch/security/advisories/GHSA-53q9-r3pm-6pq6) | Documents an affected legacy-loading path even with a restrictive option enabled. |
| MLOps | [Pappas and Gazzillo, Build Code is Still Code](https://arxiv.org/abs/2601.08995) | Treats build-system code as part of the software supply-chain trust boundary. |
| Framework | [OWASP Top 10 for LLM Applications](https://genai.owasp.org/llm-top-10/) and [MITRE ATLAS data](https://github.com/mitre-atlas/atlas-data) | Supply terminology and risk classifications for the problem statement. |
