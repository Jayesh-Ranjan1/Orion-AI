# Advanced storage

Orion keeps one file-backed SQLite database. Sprint 9.19 separates the
responsibilities without changing session IDs, original turns, or report JSON:

| Layer | Implementation |
| --- | --- |
| Conversation | `ConversationStorage` stores full original turns for the life of a browser session. |
| Memory | `MemoryStorage` applies opt-in, retention, deterministic extraction, deduplication, correction, deletion and named-field conflict checks. |
| Retrieval index | The existing term tables use owner/term indexes. New and corrected points are indexed in the same transaction as their writes. |
| System | `SystemStorage` manages opaque session IDs, roles, expiry and rotation. Existing provider configuration stays separate. |
| Response cache | Bounded in-process partitions per session and role. Inspection and clearing are limited to the caller's administrator session. |
| Knowledge | The read-only `KnowledgeStorage` port reserves a boundary for future curated records. It has no runtime implementation or writer. |

The existing HTTPC:/Users/Jayesh Ranjan/Documents/SmartAI/storage919/API session boundaries still apply. Login and logout
rotate identity and discard the old response cache. Memory content only
reaches local AUTO; memory-enabled turns bypass response caching, even on
a memory miss. No generated answer becomes verified knowledge. The old
browser session is still revoked on role changes, and expired sessions are
still subject to the existing purge policy.

Conversation history is automatic. The completed user/assistant pair, timestamp,
and Mission Report are stored together. An interrupted request may not have a
completed turn. Each browser conversation has an ID and a deterministic title.
Recents lists conversations by last update; use it to reopen, rename or delete.
History survives a backend restart within the same authorized session.

**Save to Memory** is separate. It reviews up to 100 recent turns and writes
only confirmed points. Deleting a conversation removes it from Recents and
Mission Logs, and removes its transcript and reports. Approved points remain
in the vault; only blank source anchors are retained where the database needs
them. Delete points separately in Memory Vault. SQLite deletion is not
secure erasure; old backups still have their original contents.

Session data, history, and memory stay on the local server's SQLite file and
are not encrypted at rest. Session or role rotation does not carry data into
the new session. No vault content or earlier conversational turns are sent to
cloud models. The current request may be sent to the selected MANUAL provider.
Do not enter credentials in chat; automatic history stores original turns.
Credential-shaped prompts and replies bypass response caching, and candidate
memory is filtered. These are conservative filters, not a DLP guarantee.

Mission Reports show actual response-cache hits/misses and memory hits per
inference stage. Memory retrieval timing includes the SQLite connection,
retention cleanup, lookup and point count. Context
size is the added UTF-8 bytes, including wrappers, not a token estimate.
Fields remain absent when no corresponding lookup ran.

## Upgrade and recovery

On first database use, Orion checks SQLite `PRAGMA user_version`. Version 1
adopts the existing tables; version 2 adds indexes and backfills missing
term entries. Version 3 creates conversation records, groups legacy turns
under "Earlier conversation", and rebuilds the normalized term index.
Version 4 re-keys existing memory uniqueness using exact stored text.
It does not recover points previously discarded by case-folded deduplication.
These steps are additive and run in a write transaction;
on error, schema and version changes roll back. A newer schema is refused.
Normal connections no longer execute schema creation or backfill.

Before upgrading, stop all Orion workers, locate the SQLite file configured
by `DATABASE_URL`, and keep a private backup. Existing Orion databases also
get a uniquely named `<database>.pre-v4-<id>.sqlite3` snapshot alongside the
database. SQLite's backup API copies committed WAL data. Allow space for
both files and protect them with filesystem permissions; they contain
unencrypted conversation data and session digests. Git ignores these files.
Backups are not automatically removed or subject to memory retention.

If upgrading fails, inspect the error before retrying. For a manual rollback,
stop all workers; keep the current database and any `-wal` / `-shm` sidecars
together in a protected recovery location. Restore a **copy** of the
pre-upgrade snapshot at the configured database path and start the matching
older app version. Do not reuse sidecars from the newer database with the
restored file. Verify schema integrity and history, and revoke restored
sessions if identity state was rolled back. Any turns written after the
snapshot are not included in the restored copy.

## Benchmark

From `backend`, run `..\.venv\Scripts\python.exe -m scripts.benchmark_storage`.
It generates disposable SQLite files with 100, 1,000 and 10,000 synthetic
memory points. It reports median and p95 for a selective term, a broad term,
and the complete selective retrieval path. It does not invoke an LLM.
Very common terms still require ranking many matches; this is lexical
retrieval, not a semantic or vector index.

One Windows run (200 warm samples, median/p95 in ms):

| Points | Selective index | Common term index | Full selective retrieval |
| ---: | ---: | ---: | ---: |
| 100 | 0.041 / 0.081 | 0.091 / 0.168 | 0.767 / 1.053 |
| 1,000 | 0.038 / 0.083 | 0.616 / 1.154 | 0.904 / 1.177 |
| 10,000 | 0.041 / 0.082 | 7.517 / 17.476 | 2.729 / 3.669 |

The full path counts the session's stored points for telemetry; the
selective index measurement does not. No token savings were measured.
