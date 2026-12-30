# Local visitor and administrator access

Run one backend worker, bound to loopback. Do not expose the Vite development
server, Uvicorn, or Ollama on a public interface. This configuration is not
a public deployment guide. For production use an HTTPS same-origin reverse
proxy with request size/time limits, trusted-host configuration, OS file
permissions, protected backups and shared admission control before scaling.

1. From the repository root, run `cd backend` followed by
   `..\.venv\Scripts\python.exe -m app.core.access`. Enter a new strong
   password at the hidden prompts. Put the resulting verifier in the ignored
   `backend/.env` as instructed; never put a password in a command or URL.
   With no verifier set, no administrator can log in.
2. In that file set `VISITOR_MODEL=gemma3:1b` (or another approved installed
   local model) as the legacy fallback until a local AUTO policy is saved.
   The administrator can configure task preferences and visitor eligibility.
   The adapter checks local installation and rejects cloud-backed models.
   Start Ollama on loopback. Visitor inference never selects a cloud provider,
   including when the model is missing or Ollama fails. CRE and HRE still run.
3. Cookies default to Secure. For **loopback-only HTTP development** set
   `SESSION_COOKIE_SECURE=false`. Keep the default for HTTPS.
   Start the backend: `..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000`.
4. In another terminal at the repository root, run `cd frontend`, then
   `npm run dev -- --host 127.0.0.1`. Open http://127.0.0.1:5173.
   Visitors can chat immediately. Verify a greeting, arithmetic, and
   a general question. Open the report and refresh to check history.
   A private browser window should have an empty history and receive
   HTTP 403 on `/provider/config`. Use the profile button to sign in;
   Settings / Developer Mode exposes modes and provider controls.
   Use the same button to sign out. Role transitions start a fresh history.

Sessions use random opaque tokens, stored only as digests in SQLite;
cookies are HttpOnly and SameSite=Strict. Admin sessions last eight hours;
visitor sessions last seven days. History is preserved for the active session.
Expired rows are purged on
session creation. Login and logout revoke the previous token. Clear the
browser_session rows with foreign keys enabled to revoke all sessions after
a suspected compromise. Protect the SQLite database: history is not encrypted.

Cookie-authenticated mutations require the non-simple `X-Orion-Request: 1`
header; do not enable permissive credentialed CORS. Login is limited to five
attempts per minute per peer. Chat defaults: `CHAT_REQUESTS_PER_MINUTE=30`
per peer, `CHAT_QUEUE_SIZE=3`, one active mission, `CHAT_INPUT_CHARS=4000`,
`CHAT_OUTPUT_CHARS=12000`, `CHAT_TIMEOUT_SECONDS=120`. No daily quota.
Timeouts are cooperative for async work, not a CPU sandbox for synchronous
math. Trusted proxy setup and process-level isolation are needed before
hosting untrusted traffic. Visitor AUTO uses task-based selection under a
local-only server policy.
