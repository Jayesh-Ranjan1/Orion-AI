# Conversation memory

Memory can improve recall, but no general token savings or latency improvement
has been established. The single local comparison used 37 input and 43 output
tokens without memory versus 88 input and 4 output tokens with memory. Recall
improved, while total tokens increased. The runs were not a latency benchmark.

Memory is off by default. Use **Save to Memory** to choose which
structured points to retain. None are preselected. Saving selected points
enables memory; retention is configurable from 1-7 days.
Each browser session can hold multiple conversations and one isolated vault.
Login, logout and expiry keep their existing isolation behavior. Saving chat
history never automatically creates memory points.

Use `Fact:`, `Requirement:`, `Decision:`, `Preference:`, `Completed:`, and
`Pending:` and `Technical note:` for short statements. Send `Decision: Launch color = amber`, then
ask `What launch color did we choose?`. The report identifies each kind and
source turn. A later decision with the same field and a different value
remains a separate point flagged as a conflict. Model answers are not extracted.

**Saved points** lists the original turn, category and updated time. Correct
or delete individual points without editing the original chat history.

Local AUTO inference uses the SQLite term index for up to four matches and
at most one relevant recent message from the active conversation. Added evidence is
bounded to 600 UTF-8 bytes and skipped for requests over 900 bytes; this is
a conservative byte budget, not a model tokenizer. CRE and MANUAL are unchanged.

Rules also recognize ordinary statements such as "I prefer dark mode",
"We decided to use SQLite", and "The demo is due Friday". Relative dates
are stored as stated, not resolved into calendar dates. An exact question
such as `What is the launch color?` can return one
unambiguous user-saved `Fact: Launch color = amber` with no inference.
Conflicting values fall back to normal routing.

During review, **Find more points with Ollama** optionally uses the installed
Ollama structured-generation
preference (or eligible fallback). This action is never automatic; it uses
only a bounded set of filtered user sentences, no assistant responses,
cloud calls, cache writes, or durable storage. The model returns sentence
IDs and category names. Orion supplies verbatim source text, validates
every selection, and leaves all points unchecked. Users can edit or omit
them before confirmation. The dialog reports elapsed time and actual token
counts when Ollama supplies them. The transcript is already saved.

Vault retrieval normalizes Unicode and a small controlled synonym list.
Exact named fields rank first, then matching keywords, then recency. Explicit
`project <name>` references constrain lookup to that indexed name. Conflicting
values remain separate and trigger clarification for ambiguous recall. Exact
storage identity is case-sensitive; the topic and term indexes remain normalized.
Previously discarded points can only be added again through explicit review.
Delete Conversation does
not delete approved vault points; use the separate Memory Vault controls.
Automatic search is off while memory is on; explicit searches still send only
the query. Cloud adapters get no memory. Memory-enabled turns bypass response
caching. Mission Reports measure lookup time, stored point count, and added
context bytes. See [storage](storage.md) for schema upgrades and backups.

**Delete memory and turn off** removes derived points, not saved chat history
or past responses. Retention is enforced on memory access, not by a background
purge. Full history is maintained within the live session; previously pruned
turns cannot be recovered.
