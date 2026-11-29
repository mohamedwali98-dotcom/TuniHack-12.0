# RAG red-team set (developer-written, not blind)

Written by Faouzi after seeing the answer rule, to probe known bypass tricks (zero-width characters,
split numbers, slashes, links without a scheme, short links, hidden emails, spelled digits, the
customer's own pasted number) and legitimate look-alikes (dates, file names, amounts, references).
It is NOT the blind held-out set (`eval/heldout/rag/`, Eya). Report its numbers separately.
Run: `uv run python -m eval.axes.rag --set redteam` -> `eval/results/rag_redteam.{json,md}`.
