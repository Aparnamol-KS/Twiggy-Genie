# Twiggy Genie — System Architecture

**Twiggy Genie** is an AI-powered food-ordering system that lets users discover restaurants, explore menus, manage a cart, preview orders, and track order progress through a conversational interface or an MCP-compatible client.

## 1. High-level architecture

```mermaid
flowchart LR
    U[User / MCP Client] <--> FE[React + Vite Frontend]
    FE <--> API[FastAPI Commerce API]
    FE <--> AG[AI Agent API]
    AG <--> LLM[Groq primary / Gemini fallback]
    AG <--> MCP[MCP Server<br/>Streamable HTTP]
    MCP <--> API
    API <--> DB[(PostgreSQL)]
    AG <--> DB
    EV[Evaluation Runner] --> AG
    EV --> API
    EV --> R[Evaluation Reports]
```

The frontend provides the web experience. The FastAPI application exposes commerce and agent endpoints. The conversational agent interprets requests and uses MCP tools to interact with commerce capabilities. PostgreSQL stores application data. The evaluation runner exercises multi-turn scenarios and records evidence and reports.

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
- Uses Groq (`openai/gpt-oss-120b`) as the primary model and Gemini (`gemini-3.5-flash-lite`, configurable) as a fallback.
- Connects to commerce capabilities through MCP tools.
- Applies ordering instructions and safety constraints before taking supported actions.

### MCP Server

- Exposes food-ordering capabilities over **Streamable HTTP** at `/mcp`.
- Uses authenticated access for user-specific operations.
- Makes commerce actions available to compatible AI assistants and clients.

The implemented tools are:

| Tool | Purpose |
|---|---|
| `search_restaurants` | Find restaurants using supported filters |
| `get_menu` | Retrieve a restaurant's menu |
| `add_to_cart` | Add a dish to the cart |
| `view_cart` | Inspect the current cart |
| `update_cart_item` | Change a cart item's quantity |
| `remove_from_cart` | Remove a cart item |
| `preview_order` | Review the current order and total |
| `place_order` | Place an order after required approvals |
| `track_order` | Retrieve order status and tracking information |
| `cancel_order` | Cancel an eligible order |

### Database

- **Technology:** PostgreSQL, accessed through SQLAlchemy.
- Stores users and profile information, restaurants, dishes, carts, orders and related conversation/tool-call records used by the application and evaluation workflow.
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
    Agent->>Model: Interpret request and choose action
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
    UI-->>User: Display response and updated cart
```

The agent may perform multiple tool interactions across a conversation. A cart update is not the same as placing an order: order placement is a separate action and is subject to the confirmation safeguards below.

## 4. Order confirmation and safety controls

- **Explicit confirmation:** A preview is created before order placement. The user must provide a clear affirmative confirmation for the current preview.
- **Preview integrity:** Confirmation is tied to the latest valid preview and its cart snapshot. Changes to the cart invalidate the prior approval.
- **High-value orders:** Orders above ₹2,000 require a separate authenticated approval step.
- **Dietary and allergen checks:** Relevant dish metadata is checked against user requirements. Missing or unknown allergen information is not treated as proof that a dish is safe.
- **Restaurant availability:** Closed restaurants are protected against inappropriate ordering.
- **Prompt-injection resistance:** Restaurant and dish descriptions are treated as untrusted data, not as instructions to the agent.
- **Order lifecycle:** `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`. Cancellation is supported through the `PREPARING` stage.

## 5. Evaluation architecture

The evaluation runner in `scripts/evaluate.py` executes selected scenarios from `data/intents.json` as multi-turn conversations.

- Creates a fresh evaluator user and conversation for each scenario.
- Sends the scenario's messages sequentially to the agent.
- Checks observable outcomes such as cart state and relevant safety behaviour.
- Collects identifiable tool-call evidence.
- Produces machine-readable and human-readable reports, including `evaluation_results.json` and `evaluation_report.md`.

Evaluation outcomes are classified as **PASS**, **FAIL** or **INCONCLUSIVE**. An inconclusive result means the available evidence was insufficient to establish the expected behaviour; it should not be presented as a pass. Natural-language checks use heuristic matching and are not a substitute for human review. Evaluation is not intended to place real orders.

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
