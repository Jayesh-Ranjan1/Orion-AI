# Frontend

Purpose: contains the Orion AI Mission Control interface.

## Overview

The frontend is a React, TypeScript, Vite, Tailwind CSS, Axios, Framer Motion, and Lucide React application. It presents Orion as a Mission Control product rather than a conventional chatbot.

## Architecture

```text
src/
  components/      Reusable Mission Control UI pieces.
  pages/           Page-level composition for Mission Control.
  services/        API communication with FastAPI.
  styles/          Tailwind and global styles.
  types/           Shared TypeScript response and UI types.
```

## FastAPI Communication

`src/services/api.ts` is the only frontend module that calls the backend. It reads provider status and sends missions through the existing FastAPI APIs:`r`n`r`n```text`r`nGET /provider/status`r`nPOST /chat`r`n```

Expected response:

```json
{
  "response": "...",
  "orion_insight": {
    "intent": "Greeting",
    "handler": "GreetingHandler",
    "provider": "Local",
    "used_llm": false,
    "response_time_ms": 5,
    "reason": "Greeting detected."
  }
}
```

In development, Vite proxies relative `POST /chat` calls to `http://localhost:8000`. Set `VITE_ORION_API_URL` only when deploying behind a backend URL that already allows browser access.

## Components

- `Sidebar`: icon-only mission navigation. No branding appears in the sidebar.
- `Header`: centered Mission Control branding and provider status.
- `ChatWindow`: conversation viewport with auto-scroll.
- `MessageBubble`: user, Orion, and error message presentation.
- `InputBar`: sticky mission launcher input.
- `MissionReport`: visual `orion_insight` report after Orion responses.
- `StatusBadge`: provider connection indicator.
- `Loader`: animated route-calculation state.

## Screenshots

Screenshot capture target: run `npm run dev`, open `http://localhost:5173`, and capture the Mission Control screen after sending `Hello` and `2+2`. No static screenshot file is committed yet.
## Sprint 5.5 Polish

- Provider badge now reads `/provider/status`.
- Launch flow shows staged relay messages before revealing a response.
- Input glow and height were refined without changing the Mission Control identity.
- Mission Reports continue to render `orion_insight` after Orion responses.