# Routing

Purpose: document frontend and backend routing decisions.

## Backend Message Routing

`POST /chat` now routes through the Decision Engine:

```text
POST /chat -> DecisionEngine -> Handler -> Response
```

Version 1 routes messages to one of three handlers:

- Greeting Handler
- Calculator Handler
- LLM Handler

No FastAPI router module has been introduced.
