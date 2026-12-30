# Decision Engine

Purpose: route each incoming user message to the cheapest appropriate response path.

Sprint 6 supports:

- Greeting Handler: returns simple greetings locally.
- Calculator Handler: evaluates safe arithmetic locally, including natural-language math prompts.
- Local Knowledge Handler: answers predefined Orion and Mission Control questions locally.
- LLM Handler: forwards only unresolved general requests to `ChatService`.

Priority order:

1. Local Processing
2. Cache (future)
3. Knowledge Base (future)
4. Search (future)
5. LLM

Current local routing order:

1. Greeting
2. Calculator
3. Local Knowledge
4. LLM fallback

The Decision Engine does not know which LLM provider is active. Provider selection remains in the LLM factory.

## Natural Language Calculator

Purpose: detect math requests inside ordinary sentences and extract a normalized expression before calling the calculator handler.

Examples:

- `What's 58 * 4?` -> `58*4`
- `How much is 48 x 12?` -> `48*12`
- `Find the value of 8^4.` -> `8**4`

The detector classifies and extracts only. The calculator handler performs the safe arithmetic evaluation.

## Execution Logging

Purpose: make routing decisions visible without coupling the engine to providers.

The coordinator logs:

- Incoming request received.
- Detected intent.
- Selected handler class.
- Provider used.
- Whether the selected handler calls an LLM.
- Response time in milliseconds.

Handlers expose a `calls_llm` flag so logging remains generic and future handlers can describe their behavior without changing the Decision Engine.