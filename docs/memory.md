# Conversation memory

Memory can improve recall, but no general token savings or latency improvement
has been established. The single local comparison used 37 input and 43 output
tokens without memory versus 88 input and 4 output tokens with memory. Recall
improved, while total tokens increased. The runs were not a latency benchmark.

Memory is off by default. Enable it in Mission Control and choose 1-7 days.
Each browser session is one conversation; login, logout and session expiry
keep their existing isolation and deletion behavior. No old turns are backfilled.

Use `Fact:`, `Requirement:`, `Decision:`, `Preference:`, `Completed:`, and
`Pending:` and `Technical note:` for short statements. Send `Decision: Launch color = amber`, then
ask `What launch color did we choose?`. The report identifies each kind and
source turn. A later decision with the same field and a different value
remains a separate point flagged as a conflict. Model answers are not extracted.

**Saved points** lists the original turn, category and updated time. Correct
or delete individual points without editing the original chat history.

Local AUTO inference uses the SQLite term index for up to four matches and
at most one relevant recent unstructured user message. Added evidence is
bounded to 600 UTF-8 bytes and skipped for requests over 900 bytes; this is
a conservative byte budget, not a model tokenizer. CRE and MANUAL are unchanged.
Automatic search is off while memory is on; explicit searches still send only
the query. Cloud adapters get no memory. Derived replies bypass shared caching.

**Delete memory and turn off** removes derived points, not saved chat history
or past responses. Retention is enforced on memory access, not by a background
purge. Full history is maintained within the live session; previously pruned
turns cannot be recovered.
