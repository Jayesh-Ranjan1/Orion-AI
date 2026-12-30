# Release review

## Publication gates

- Sprint 9.16B updated FastAPI to 0.170.0 and Starlette to 1.11.2, above
  the patched floor for [CVE-2026-48710](https://github.com/advisories/GHSA-86qp-5c8j-p5mr).
  Axios 1.23.0 and follow-redirects 1.16.3 passed the production npm audit.
  All 169 backend tests and the frontend production build passed.
- Sprint 9.17B updated the frontend lockfile without forced upgrades,
  including Vite 6.4.6 and cross-spawn 7.1.2. The Python pins are now
  pytest 9.0.3 and python-dotenv 1.2.5. Re-run both dependency audits
  before staging the release.
- Recheck dependency advisories, then review the staged paths and staged diff.
  Custom runtime configuration paths are operator-controlled; use the
  audited path list rather than staging an entire working directory.

## Owner-confirmed decisions

- Orion remains proprietary under the repository's [LICENSE](../LICENSE).
  No reuse, modification, redistribution, or commercial exploitation is
  permitted without written consent.
- Both Om PNGs are retained. The owner confirms the right to redistribute them
  with Orion. This does not grant an independent license to the images.
- The owner confirms that the previous API keys have been revoked. Keep old
  templates, private environment files, and the `.git` directory out of any
  source bundle.
- Do not publish without separate approval.

## Models and dependencies

This is a source-only release. Install models separately and check the terms
on the exact tag you obtain:

- Gemma 3: [Google Gemma Terms](https://ai.google.dev/gemma/terms).
- Llama 3.2: [Meta Community License and use policy](https://huggingface.co/meta-llama/Llama-3.2-3B-Instruct).
- Granite 3.3 and Granite Code: Apache-2.0 per [Granite 3.3](https://huggingface.co/ibm-granite/granite-3.3-2b-instruct)
  and [Granite Code](https://huggingface.co/ibm-granite/granite-3b-code-instruct-2k).

Python dependencies are pinned in `requirements.txt`; npm resolutions are in
`frontend/package-lock.json`. The installation downloads third-party
dependencies rather than vendoring them. This review is not a full transitive
license clearance; review notices before distributing a bundled build.

## Publication copy

**GitHub description:** Local-first AI orchestration with deterministic math,
task-aware Ollama routing, opt-in conversation memory and execution reports.

**LinkedIn draft (post after publication):** I built Orion AI to explore when
an assistant should compute locally instead of calling a model. Orion routes
supported math through a deterministic engine, chooses installed Ollama models
for language tasks, and shows the execution path in a Mission Report. I also
built opt-in, session-scoped memory so follow-ups can use relevant earlier
details without resending the whole chat.

**Resume bullets:**

- Built a FastAPI and React orchestration app combining deterministic math with
  an indexed router for locally installed Ollama models.
- Implemented SQLite-backed session isolation and opt-in memory with lexical
  retrieval, source-turn references and bounded local prompt context.
- Added execution telemetry for routing, cache, memory and available token
  counts, with regression tests for authorization and local-only routing.
