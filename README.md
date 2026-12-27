# Twiggy Genie

### AI-powered food ordering through MCP

**India AI Open – Round 2 | AI Engineer Build Challenge**

Twiggy Genie is an AI-powered food-ordering application that allows users to discover restaurants, explore menus, manage shopping carts and track orders through natural-language conversations.

It connects an AI agent to a food-commerce backend using the Model Context Protocol (MCP). Users can interact with the system through an AI assistant instead of manually navigating every ordering operation.

**GitHub Repository:** [https://github.com/Aparnamol-KS/Twiggy-Genie](https://github.com/Aparnamol-KS/Twiggy-Genie)
**Live Application:** [ADD DEPLOYED APPLICATION URL]
**MCP Endpoint:** [ADD PUBLIC MCP ENDPOINT]/mcp

---

## 1. Problem Statement

Traditional food-ordering applications require users to navigate multiple screens to search for restaurants, compare dishes, manage carts and place orders.

Twiggy Genie explores a conversational alternative. Users can express their food preferences and ordering requirements in natural language. The AI agent interprets the request, discovers suitable restaurants and dishes, performs permitted cart operations and guides the user through the order confirmation process.

The system is designed around three principles:

- Natural-language interaction.
- Safe and controlled commerce operations.
- Transparent tool execution and order management.

## System Architecture

![Twiggy Genie System Architecture](architecture.png)

For a detailed explanation of the system components, data flow,
MCP tools, AI agent and safety mechanisms, see [ARCHITECTURE.md](ARCHITECTURE.md).

## 2. Key Features

### Authentication and User Management

- User registration and login.
- Secure password hashing using Argon2.
- Authenticated user profile management.
- User-specific cart and order isolation.

### Restaurant Discovery

- Search restaurants by name, city and cuisine.
- Filter by availability, price band and rating.
- Retrieve restaurant menus and dish details.
- Prevent orders from closed restaurants.

### Shopping Cart

- Add dishes to the cart.
- Update item quantities.
- Remove items.
- View cart contents and totals.
- Support carts containing items from multiple restaurants.

### Order Management

- Preview orders before placement.
- Require explicit user confirmation before placing an order.
- Use confirmation IDs to connect previews with subsequent approvals.
- Calculate delivery ETA using preparation time and geographical distance.
- Track order status and support eligible cancellations.

### Conversational AI Agent

- Understand natural-language food requests.
- Handle follow-up messages within a conversation.
- Use MCP tools to interact with the commerce backend.
- Display tool activity to improve transparency.
- Ask clarifying questions when essential information is missing.

## 3. Technology Stack

| Component          | Technology                            |
| ------------------ | ------------------------------------- |
| Backend            | Python, FastAPI                       |
| Database           | PostgreSQL                            |
| ORM and migrations | SQLAlchemy, Alembic                   |
| Authentication     | JWT, Argon2                           |
| AI integration     | Groq, Gemini fallback                 |
| Primary model      | openai/gpt-oss-120b                   |
| MCP                | MCP Python SDK, Streamable HTTP       |
| Frontend           | React, Vite, TypeScript, Tailwind CSS |
| Testing            | Pytest                                |
| Evaluation         | Custom Python evaluation framework    |

## 4. System Architecture

Twiggy Genie follows a frontend–backend–agent architecture.

1. **Frontend:** Receives user messages, displays conversational responses, tool activity and cart information.
2. **Agent layer:** Interprets user requests, maintains conversation context and determines which tools to invoke.
3. **MCP server:** Exposes commerce operations through authenticated MCP tools.
4. **Commerce API:** Handles authentication, restaurant discovery, cart operations, order previews, placement and tracking.
5. **Database:** Stores users, restaurants, dishes, carts, orders and conversation-related information.

The AI agent does not directly modify database records. Commerce operations are performed through the backend's validated APIs and MCP tools.

See [ARCHITECTURE.md](ARCHITECTURE.md) for the detailed architecture, data model, workflows and design decisions.

## 5. MCP Integration

Twiggy Genie exposes commerce operations through an authenticated MCP Streamable HTTP endpoint.

### Available MCP Tools

| Tool                 | Purpose                          |
| -------------------- | -------------------------------- |
| `search_restaurants` | Search restaurants using filters |
| `get_menu`           | Retrieve a restaurant's menu     |
| `add_to_cart`        | Add dishes to the cart           |
| `view_cart`          | Retrieve the current cart        |
| `update_cart_item`   | Change item quantities           |
| `remove_from_cart`   | Remove a dish                    |
| `preview_order`      | Generate an order preview        |
| `place_order`        | Place an approved order          |
| `track_order`        | Track order status               |
| `cancel_order`       | Cancel an eligible order         |

The MCP server uses authenticated requests and validates operations through the commerce backend.

### Order Confirmation Workflow

The order workflow separates cart management, preview and placement.

1. The user requests an order.
2. The agent adds suitable dishes to the cart.
3. The agent generates an order preview.
4. The backend generates a confirmation ID associated with the preview.
5. The user must explicitly confirm the order.
6. The backend validates the confirmation, preview expiry and cart state before allowing placement.

For high-value orders exceeding ₹2,000, a separate authenticated approval is required.

This prevents the agent from treating an ordinary request to explore or add items as permission to place an order.

## 6. Safety and Guardrails

Safety checks are implemented across the commerce API and MCP operations.

### Dietary and Allergen Validation

- Validate dish dietary properties against the user's profile.
- Check declared allergen information before cart and order operations.
- Treat missing or unknown allergen metadata conservatively.
- Support Jain dietary preferences.

### Order Confirmation

- Require explicit confirmation before order placement.
- Validate confirmation ownership and expiry.
- Recheck cart state before placement.
- Invalidate earlier approvals when the cart changes.
- Prevent reuse of a confirmation approval.

### Budget Protection

- Require separate authenticated approval for orders exceeding ₹2,000.

### Prompt Injection Protection

- Treat restaurant descriptions and other dataset content as untrusted data.
- Do not interpret restaurant-provided text as system instructions.
- Restrict agent operations to the available authenticated tools.

### Restaurant Availability

- Closed restaurants must not accept orders.
- Delivery ETA is calculated using preparation time and travel distance when the required coordinates are available.

## 7. Dataset

Twiggy Genie uses the competition dataset containing:

- 120 restaurants.
- 3,000 dishes.
- 6 cities: Bengaluru, Mumbai, Delhi, Hyderabad, Chennai and Pune.
- 40 sample user intents.

Restaurant and dish identifiers are preserved to maintain compatibility with automated tests.

The dataset includes restaurant availability, cuisine, ratings, prices, preparation times, dietary properties and allergen information.

Some natural-language requests do not have an exact matching dish in the supplied dataset. In these situations, the agent must not invent a dish or silently change the requested city. Such limitations are documented and considered when interpreting evaluation results.

See [data/README.md](data/README.md) for dataset details, limitations and adaptations.

## 8. Evaluation Methodology

Twiggy Genie includes a custom evaluation framework in `scripts/evaluate.py`.

The evaluator supports multi-turn scenarios. Each scenario receives a fresh evaluator user and conversation, while its messages are submitted as consecutive turns.

The evaluator checks:

- Expected cart state at specified conversation turns.
- Restaurant and dish selection behavior.
- Dietary and allergen constraints.
- Budget constraints.
- Refusal and clarification behavior.
- Order placement and confirmation safety.
- Identifiable MCP tool calls.

Cart and order states are retrieved through authenticated read-only API routes. Persisted conversation tool metadata is inspected using a SELECT-only SQLAlchemy session.

The evaluator does not call order-placement or high-value confirmation endpoints.

### Running the Evaluator

Start the backend with its configured database and AI provider settings, then run:

```powershell
uv run python scripts/evaluate.py
```

To evaluate selected scenarios:

```powershell
uv run python scripts/evaluate.py --scenario-ids 1,2,3
```

To evaluate a limited number of scenarios:

```powershell
uv run python scripts/evaluate.py --limit 5
```

Reports are generated in:

- `reports/evaluation_results.json`
- `reports/evaluation_report.md`

Additional runs can use separate output directories to preserve historical evaluation evidence.

### Evaluation Metrics

The evaluator records:

- PASS, FAIL and INCONCLUSIVE scenario counts.
- Behavioral and infrastructure-related outcomes.
- Success rate and its denominator.
- Guardrail violations.
- Average identifiable MCP tool calls.
- Successful chat-request latency.
- Failure latency.
- API cost availability.

**Interpretation limitations:**

- Natural-language expectations use regular-expression heuristics and are not semantic proof.
- Empty carts cannot establish dietary or allergen compliance.
- Missing dataset metadata can make safety checks inconclusive.
- Dataset coverage limitations may prevent a requested dish from being selected.
- Provider rate limits and transport failures can interrupt evaluations.
- Actual Groq token usage and API cost are not exposed by the application.

Evaluation results should be interpreted using the recorded evidence. Inconclusive scenarios must not be reported as passes.

### Current Evaluation Results

See the latest preserved evaluation reports in the `reports/` directory.

[ADD FINAL CONSOLIDATED EVALUATION SUMMARY BEFORE SUBMISSION.]

## 9. Installation and Local Setup

### Prerequisites

- Python and uv.
- Node.js and npm.
- PostgreSQL.
- Groq API credentials.
- Gemini API credentials for fallback operation.

### Backend Setup

Clone the repository:

```powershell
git clone https://github.com/Aparnamol-KS/Twiggy-Genie.git
cd Twiggy-Genie
```

Install backend dependencies:

```powershell
uv sync
```

Create your local environment file using the provided example:

```powershell
Copy-Item .env.example .env
```

Configure the database connection and required AI provider credentials in `.env`.

Apply database migrations:

```powershell
uv run alembic upgrade head
```

Seed the database using the project's dataset seeding instructions.

Start the backend using the project's configured FastAPI entry point.

### Frontend Setup

Navigate to the frontend directory:

```powershell
cd frontend
npm install
```

Configure the frontend environment variables using the provided example, then start the development server:

```powershell
npm run dev
```

Refer to the project configuration and `.env.example` for the exact environment variable names and service URLs.

## 10. API and Service Endpoints

The backend provides REST APIs for:

- Authentication and profile management.
- Restaurant discovery and menu retrieval.
- Shopping cart operations.
- Order preview and placement.
- Order history, tracking and cancellation.
- Conversational agent interaction.

The conversational agent endpoint is:

```text
POST /api/agent/chat
```

The MCP Streamable HTTP endpoint is:

```text
/mcp
```

API documentation is available through the FastAPI documentation interface when the backend is running, subject to deployment configuration.

## 11. Testing

Run the automated test suite:

```powershell
uv run pytest -q
```

Focused MCP and agent tests can be executed separately.

**Latest recorded local verification:** 426 tests passed at the last full-suite verification before the final evaluation freeze. This is a historical test result, not a claim that a new test run was performed immediately before submission.

##

## 12. AI Usage Log

AI tools were used as development assistance during the implementation process.

| Area                  | AI assistance                                                                    |
| --------------------- | -------------------------------------------------------------------------------- |
| Architecture planning | Discussing system components and integration approaches                          |
| Backend development   | Assistance with implementation ideas and debugging                               |
| MCP integration       | Reviewing tool workflows and protocol integration                                |
| Agent behavior        | Refining multi-turn conversation and tool-selection behavior                     |
| Guardrails            | Reviewing dietary, allergen, budget and confirmation scenarios                   |
| Evaluation            | Designing evaluation scenarios, interpreting results and identifying limitations |
| Documentation         | Reviewing and improving technical documentation                                  |

The application code, integrations, testing and debugging were developed and verified as part of the project workflow. AI assistance was used as a development aid; implementation decisions and final verification remain the developer's responsibility.

## 15. Known Limitations

- Dataset coverage does not guarantee an exact matching dish for every request.
- Evaluation language checks rely partly on regex heuristics.
- AI provider rate limits can affect evaluation availability.
- Gemini fallback has encountered conversation-history ordering errors during some multi-turn tool interactions.
- Actual AI API cost is not available through the current evaluator.
- Some evaluation scenarios remain inconclusive due to infrastructure failures or insufficient evidence.

These limitations are retained in the evaluation records rather than being presented as successful outcomes.

##
