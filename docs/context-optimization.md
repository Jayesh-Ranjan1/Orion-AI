# Context optimization

The local AUTO handler uses deterministic classification before assembling
provider context. Independent questions and standalone complex tasks do not
load transcripts. Explicit recall requests consult the vault. Conversation
follow-ups can also select from up to 100 recent turns in the active
conversation. Earlier assistant text is eligible only when explicitly
referenced. Cloud and MANUAL provider prompt construction is unchanged.

The optimizer ranks keyword overlap and recency, deduplicates exact text,
and selects whole excerpts. Case, indentation, numbers, formulas, and
quotations are not rewritten. Only approved vault points enter the vault
retrieval path; extractable user statements in history are not substituted
for unapproved or expired points. Credential-like excerpts are filtered.
The original transcript is unaffected.

Local profiles share a 2048-token context window with separate output reserves
of 256-384 tokens, a template allowance, and conservative byte limits on
evidence. Long inputs may receive a request to split them; they are not
silently truncated. This policy does not use per-model tokenizers. Context
that does not fit is omitted whole. Exact conflicting facts produce a
clarification with no model call, rather than choosing a winner.

Context-dependent requests bypass response caching. Cacheable requests
remain keyed by exact or safely normalized prompt, browser session, role,
conversation, and local model identity/digest and settings. Mission Reports
include selection method, candidate and selected context bytes, preparation
time, approximate input token counts labeled as estimates, and actual
provider counts when available. Measured per-request savings stay unknown
without a paired baseline; Orion does not make an extra inference to measure it.

## Paired benchmark

Run `..\.venv\Scripts\python.exe -m scripts.benchmark_context` from
`backend` with `llama3.2:3b` already installed in loopback Ollama. No model is
downloaded. Both arms use the same model, request, evidence format, and
generation settings. The baseline submits all eligible excerpts; the
optimized arm selects excerpts. Preparation includes SQLite reads and
selection; no extraction model or summarizer was invoked.

| Turns | Input tokens, all / selected | Output tokens | Preparation ms, all / selected | Total ms, all / selected | Exact answer |
| ---: | ---: | ---: | ---: | ---: | --- |
| 10 | 279 / 147 | 5 / 5 | 5.800 / 3.871 | 2809.5 / 1312.2 | Both |
| 50 | 1159 / 147 | 5 / 5 | 3.382 / 6.910 | 8519.4 / 951.3 | Both |
| 100 | 1026 / 147 | 82 / 5 | 4.877 / 7.555 | 13436.4 / 1253.5 | Selected only |

The expected identifier was present in both submitted prompts for all three
pairs. The 100-turn baseline exceeds the nominal context window, so the
reported evaluated tokens need not represent the full submitted text. This
is not an apples-to-apples quality result for two inputs that both fit.
These are single warm synthetic pairs, not production latency statistics
or evidence of general answer quality.
