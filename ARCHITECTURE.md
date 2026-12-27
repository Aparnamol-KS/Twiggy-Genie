# Twiggy Genie — System Architecture

**Twiggy Genie** is an AI-powered food-ordering system that lets users discover restaurants, explore menus, manage a cart, preview orders, and track order progress through a conversational interface or an MCP-compatible client.

## 1. High-level architecture

```mermaid
flowchart LR
    U[User / MCP Client] <--> FE[React + Vite Frontend]
    FE <--> API[FastAPI Commerce API]
    FE <--> AG[AI Agent API]
    AG <--> LLM[Groq primary / Gemini fallback for HTTP 429 and 5xx]
    AG <--> MCP[MCP Server<br/>Streamable HTTP]
    MCP <--> API
    API <--> DB[(PostgreSQL)]
    AG <--> DB
    EV[Evaluation Runner] --> AG
    EV --> API
    EV --> R[Evaluation Reports]
```

The frontend provides the web experience. One FastAPI application exposes REST commerce and agent endpoints and mounts the MCP Streamable HTTP endpoint. The agent calls the MCP server over HTTP with the current user's bearer token; MCP tools use the same backend database and existing validated commerce operations. Agent routes also read and persist conversation records in PostgreSQL. The evaluation runner exercises multi-turn scenarios and records evidence and reports.

## 2. Main components

### Frontend

- **Technology:** React, Vite, TypeScript and Tailwind CSS.
- Provides the conversational chat interface.
- Displays cart and order information.
- Shows tool activity during agent interactions.
- Supports user authentication and profile-related interactions.

### Backend and Commerce API

- **Technology:** Python, FastAPI and SQLAlchemy.
- Handles authentication and user management.
- Supports restaurant discovery and menu retrieval.
- Manages cart operations and order previews.
- Places, tracks and cancels orders according to the order lifecycle.
- Calculates delivery estimates when the required location data is available.

### AI Agent

- Handles multi-turn conversational interactions.
- Interprets user intent and determines when to ask a clarification or use a tool.
- Uses the configured Groq model (default `openai/gpt-oss-120b`) as primary. A configured Gemini model (default `gemini-3.5-flash-lite`) is tried only for Groq HTTP 429 and 5xx errors; other Groq errors do not trigger fallback.
- Connects to commerce capabilities through MCP tools.
- Uses deterministic scope and order-approval checks alongside model instructions. Tool calls are checked against the discovered MCP allowlist.
- Persists conversation messages, tool-call records and a separate compact summary through authenticated FastAPI conversation routes. Groq receives bounded history; the stored original messages are retained.

### MCP Server

- Exposes food-ordering capabilities over **Streamable HTTP** at `/mcp`.
- Uses authenticated access for user-specific operations.
- Requires the application's JWT bearer token on every HTTP request; this is app-token authentication, not an OAuth issuer flow.
- Makes commerce actions available to compatible AI assistants and clients.

The implemented tools are:

| Tool | Purpose |
|---|---|
| `search_restaurants` | Search by optional name, city, cuisine, open status, price band and minimum rating; results include restaurant IDs. |
| `get_menu` | Retrieve a restaurant and its dish IDs, prices, diet flags, allergens, spice, preparation time and ratings. |
| `add_to_cart` | Add a positive quantity of a dish to the authenticated user's active cart, incrementing an existing line. |
| `view_cart` | Read that user's active cart and totals. |
| `update_cart_item` | Set an existing cart line to an exact positive quantity. |
| `remove_from_cart` | Remove a dish line from the active cart. |
| `preview_order` | Create a time-limited preview and confirmation ID using authoritative cart and delivery data; does not place an order. |
| `place_order` | Place using an eligible unused preview ID, after the current-turn conversational confirmation and any required high-value approval. |
| `track_order` | Read status, items and ETA for an order owned by the authenticated user. |
| `cancel_order` | Cancel an owned order through `PREPARING`, subject to lifecycle validation. |

### Database

- **Technology:** PostgreSQL, accessed through SQLAlchemy.
- Stores users and profile information, restaurants, dishes, carts, orders and related conversation/tool-call records used by the application and evaluation workflow.
- Stores original conversation messages separately from the compact summary and summary-through sequence. Conversation ownership is enforced by the authenticated user on the conversation APIs.
- The seeded dataset contains 120 restaurants and 3,000 dishes across six supported cities.

## 3. Main request flow

```mermaid
sequenceDiagram
    actor User
    participant UI as React Frontend
    participant Agent as FastAPI Agent
    participant Model as Groq / Gemini
    participant MCP as MCP Server
    participant API as Commerce API
    participant DB as PostgreSQL

    User->>UI: Send food request
    UI->>Agent: Authenticated chat request
    Agent->>DB: Load owned conversation, summary and recent messages
    DB-->>Agent: Bounded context source
    Agent->>Model: Interpret current request with bounded context
    Model-->>Agent: Response or tool call
    Agent->>MCP: Invoke selected MCP tool
    MCP->>API: Execute commerce operation
    API->>DB: Read or update application data
    DB-->>API: Return data/result
    API-->>MCP: Operation result
    MCP-->>Agent: Tool result
    Agent->>Model: Continue conversation with result
    Model-->>Agent: User-facing response
    Agent-->>UI: Reply and tool activity
    Agent->>DB: Persist user, tool activity and assistant messages
    UI-->>User: Display response and updated cart
```

The agent may perform multiple tool interactions across a conversation. Conversation history is context only. A cart update is not a placement; order placement is a separate action subject to the confirmation safeguards below.

## 4. Order confirmation and safety controls

- **Explicit confirmation:** After an order preview, a deterministic current-turn check permits only an affirmative confirmation for that preview to authorize the conversational approval recorder. Old conversation text or a resumed conversation does not establish this approval.
- **Preview integrity:** Placement validates ownership, expiry, one-time use and the current cart against the saved preview snapshot. Cart changes invalidate the preview approval.
- **High-value orders:** Totals strictly above ₹2,000 require the separate authenticated `POST /api/orders/{confirmation_id}/confirm-high-value` approval after the amount is shown; placement checks this state.
- **Dietary and allergen checks:** Backend cart and order operations validate dish metadata against the user's profile. These recorded fields cannot establish unrecorded cross-contamination risk.
- **Prompt-injection resistance:** Restaurant and dish descriptions, user content, tool results and summaries are treated as untrusted data. MCP execution is restricted to discovered tool names and the backend independently validates ownership and commerce state.
- **Provider error handling:** Gemini fallback is limited to Groq HTTP 429 or 5xx responses and requires its own configured API key. Other provider failures return a safe application error.
- **Order lifecycle:** `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`. Cancellation is supported through the `PREPARING` stage.

## 5. Evaluation architecture

The evaluation runner in `scripts/evaluate.py` executes selected scenarios from `data/intents.json` as multi-turn conversations.

- Creates a fresh evaluator user and conversation for each scenario.
- Sends the scenario's messages sequentially to the agent.
- Checks observable outcomes such as cart state and relevant safety behaviour.
- Collects identifiable tool-call evidence.
- Produces machine-readable and human-readable reports, including `evaluation_results.json` and `evaluation_report.md`.

Evaluation outcomes are classified in the consolidated official report as **PASS**, **FAIL**, **INCONCLUSIVE — behavioural** and **INCONCLUSIVE — infrastructure**. The official 30 scenarios classify as 12 PASS, 2 FAIL, 7 behavioural inconclusive and 9 infrastructure inconclusive. These counts are not a 100% behavioral success rate; inconclusives are not passes. Some natural-language checks use regex heuristics rather than semantic proof. Infrastructure/provider failures reduce coverage, and the evaluator does not call order-placement or high-value confirmation endpoints. Scenario 900 and quantity-update runs are custom tests and are excluded from the official 30.

See [reports/final_summary/FINAL_EVALUATION_REPORT.md](reports/final_summary/FINAL_EVALUATION_REPORT.md) and [reports/final_summary/METHODOLOGY_AND_LIMITATIONS.md](reports/final_summary/METHODOLOGY_AND_LIMITATIONS.md) for consolidated classifications and limitations.

## 6. Repository map

```text
app/
  api/routes/       FastAPI route handlers
  core/             Configuration and shared application setup
  services/         Agent and application services
data/
  restaurants.*    Restaurant seed data
  dishes.*         Dish seed data
  intents.json     Evaluation scenarios
scripts/
  evaluate.py       Scenario evaluation runner
tests/
  test_agent_mcp.py
  test_evaluation.py
reports/            Evaluation output and scenario evidence
README.md           Project overview and setup instructions
ARCHITECTURE.md     This architecture document
```

## 7. Configuration and deployment boundary

Backend settings are loaded from `.env` through Pydantic Settings. The names and safe placeholders are listed in `.env.example`. The frontend can set `VITE_API_BASE_URL` at build time and has no checked-in environment example. No deployment manifests, live service URLs or demo credentials are present in the repository; provide those values after deployment rather than treating placeholders as working endpoints.

The repository does not contain an official competition brief, rules, evaluation rubric or submission checklist. `AGENTS.md` contains project notes, not independent source evidence for official requirements, so competition-specific compliance cannot be confirmed from this checkout.
