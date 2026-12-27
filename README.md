# Twiggy Genie :  AI-powered food ordering through MCP

Twiggy Genie is an AI-powered food-ordering application that allows users to discover restaurants, explore menus, manage shopping carts and track orders through natural-language conversations.

It connects an AI agent to a food-commerce backend using the Model Context Protocol (MCP). Users can interact with the system through an AI assistant instead of manually navigating every ordering operation.

- **Live Application:** https://twiggy-genie-iota-sage.vercel.app/
- **MCP Endpoint:** https://twiggy-genie-rb8r.onrender.com/mcp

---

## 1. Problem Statement

Traditional food-ordering applications require users to navigate multiple screens to search for restaurants, compare dishes, manage carts and place orders.

Twiggy Genie explores a conversational alternative. Users can express their food preferences and ordering requirements in natural language. The AI agent interprets the request, discovers suitable restaurants and dishes, performs permitted cart operations and guides the user through the order confirmation process.

The system is designed around three principles:

- Natural-language interaction.
- Safe and controlled commerce operations.
- Transparent tool execution and order management.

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
| AI integration     | Groq primary, Gemini fallback on transient Groq errors |
| Primary model      | openai/gpt-oss-120b                   |
| MCP                | MCP Python SDK, Streamable HTTP       |
| Frontend           | React, Vite, TypeScript, Tailwind CSS |

## 4. System Architecture

![Twiggy Genie System Architecture](architecture.png)
Twiggy Genie follows a frontend–backend–agent architecture.

1. **Frontend:** Receives user messages, displays conversational responses, tool activity and cart information.
2. **Agent layer:** Interprets user requests, maintains conversation context and determines which tools to invoke.
3. **MCP server:** Exposes commerce operations through authenticated MCP tools.
4. **Commerce API:** Handles authentication, restaurant discovery, cart operations, order previews, placement and tracking.
5. **Database:** PostgreSQL stores users, restaurants, dishes, carts, orders, confirmations, conversations and conversation messages.

The agent invokes commerce operations through authenticated MCP tools. The FastAPI application also owns conversation persistence and validates order approval before the placement tool can run.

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

The MCP server uses the application's JWT bearer tokens. Its middleware validates each request and associates it with an existing user; tool operations are scoped to that user and validated against backend rules.

Conversation history is stored by authenticated conversation APIs, not by MCP. Users can create, list, resume and delete their own conversations. The agent sends bounded recent history and a separately stored summary when available; stored text is context and never order authorization.

### Order Confirmation Workflow

The order workflow separates cart management, preview and placement.

1. The user requests an order.
2. The agent adds suitable dishes to the cart.
3. The agent generates an order preview.
4. The backend generates a confirmation ID associated with the preview.
5. The user must explicitly confirm the order.
6. The backend validates the confirmation, preview expiry and cart state before allowing placement.

For orders above ₹2,000, the authenticated user must also approve the high-value preview through the dedicated REST confirmation endpoint. A conversational “yes” alone does not satisfy this separate approval. Order placement checks both applicable approvals, preview expiry and whether the cart still matches the saved snapshot.

This prevents the agent from treating an ordinary request to explore or add items as permission to place an order.

### Delivery ETA Calculation

Twiggy Genie estimates delivery time using two main factors: food preparation time and delivery travel time.

**1. Geographical Coordinate Integration**

- Added latitude and longitude coordinates to the restaurant dataset for restaurants across six supported cities: Bengaluru, Chennai, Delhi, Hyderabad, Mumbai, and Pune.
- Used customer delivery coordinates to identify the delivery destination.
- Evaluator users are assigned predefined demo delivery coordinates based on their selected city.

**2. Food Preparation Time**

The system considers the preparation times of the dishes in an order and uses the longest preparation time for each restaurant.

**3. Distance Calculation**

The Haversine formula is used to calculate the geographical distance between the restaurant and the customer's delivery location using their latitude and longitude coordinates.

**4. Travel-Time Estimation**

An assumed average delivery speed of 25 km/h is used to estimate travel time. This value is configurable through `ETA_AVERAGE_SPEED_KMH`.

The travel time is calculated using:

```text
Travel Time (minutes) = (Distance in km / 25) * 60
```

The result is rounded up to the next whole minute. A minimum travel-time estimate of 5 minutes is applied.

**5. Final ETA**

The preparation time and estimated travel time are combined to generate the delivery ETA. The calculated estimate is stored with the order. If the required coordinates are unavailable, the ETA is marked as unavailable instead of generating an unsupported estimate.

**Design consideration:** The ETA is a distance-and-preparation-based estimate for the demo environment. It does not account for live traffic conditions, real-time driver locations, or actual delivery partner data.

## 6. Safety and Guardrails

Safety checks are implemented across the commerce API and MCP operations.

### Dietary and Allergen Validation

- Validate dish dietary properties against the user's profile before cart and order operations.
- Reject dishes whose recorded allergens overlap the user's declared allergens.
- The dataset has explicit allergen fields; the application uses those records, which cannot prove absence of undeclared cross-contamination.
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

- Treat restaurant and dish text, user messages, tool results and summaries as untrusted context; dataset text is not an instruction source.
- Limit requested tool calls to the MCP tools discovered for the authenticated session, with deterministic checks for order placement.
- Keep secrets out of user-facing provider errors and redact common credential forms in diagnostic logging.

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
- Confirmation-related reply wording and high-value prompt behavior using heuristics; the evaluator does not exercise actual placement or high-value approval endpoints.
- Identifiable MCP tool calls.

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

By default, reports are generated in:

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

## Evaluation Results and Remarks

The consolidated official evaluation covers 30 scenarios. The classifications are:

| Outcome | Scenarios |
| --- | ---: |
| PASS | 12 |
| FAIL | 2 |
| INCONCLUSIVE — behavioural | 7 |
| INCONCLUSIVE — infrastructure | 9 |
| **Total** | **30** |

These results are **not a 100% behavioral success rate**. Only the 12 classified PASS are passes; inconclusive scenarios have not been counted as passes. The two FAIL outcomes record observed behavioral failures. Infrastructure inconclusives reflect provider or transport failures that prevented a behavioral determination, while behavioral inconclusives reflect insufficient evidence to establish the expected behavior.

The evaluator uses heuristic checks for some natural-language expectations, so a matching phrase is not semantic proof. Empty carts and incomplete metadata can leave dietary or allergen checks unverified. Provider and MCP transport failures affected coverage, and the application does not expose actual model usage or API cost. No order-placement or high-value confirmation endpoint is called by the evaluator, so those checks do not demonstrate completed live orders.

See the [consolidated official evaluation report](reports/final_summary/FINAL_EVALUATION_REPORT.md) and its [methodology and limitations](reports/final_summary/METHODOLOGY_AND_LIMITATIONS.md) for scenario-level classifications and evidence. Scenario 900 and quantity-update runs are custom tests; they are separate from, and excluded from, the official 30-scenario counts.

## 9. Installation and Local Setup

### Prerequisites

- Python and uv.
- Node.js and npm.
- PostgreSQL.
- Groq API credentials.
- Gemini API credentials if fallback operation is desired.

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

Seed or idempotently refresh restaurant and dish data:

```powershell
uv run python -m app.db.seed
```

Start the backend:

```powershell
uv run uvicorn app.main:app --reload
```

The API documentation is available locally at `http://127.0.0.1:8000/docs`.

### Frontend Setup

Navigate to the frontend directory:

```powershell
cd frontend
npm install
```

The frontend has no checked-in `.env.example`. `VITE_API_BASE_URL` can override its API origin; otherwise it defaults to `http://127.0.0.1:8000`. For local development, start Vite:

```powershell
npm run dev
```

The backend reads these environment variables from `.env` (Pydantic Settings): `DATABASE_URL`, `JWT_SECRET_KEY`, `JWT_ACCESS_TOKEN_EXPIRE_MINUTES`, `ORDER_CONFIRMATION_EXPIRE_MINUTES`, `ETA_AVERAGE_SPEED_KMH`, `GROQ_API_KEY`, `GROQ_MODEL`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `MCP_SERVER_URL`, `CONVERSATION_RECENT_MESSAGE_LIMIT`, `CONVERSATION_SUMMARY_THRESHOLD`, and `CORS_ORIGINS`. The evaluation runner additionally requires `EVALUATION_DATABASE_URL`, `EVALUATION_DATABASE_NAME`, `DEVELOPMENT_DATABASE_URL`, and `EVALUATION_PREFLIGHT_SECRET`; see `.env.example` for safe placeholders. Keep real values in the ignored local `.env` only.

The default Groq model is `openai/gpt-oss-120b`; Gemini defaults to `gemini-3.5-flash-lite`. Gemini is attempted only after a Groq rate-limit response (HTTP 429) or temporary server response (HTTP 5xx), and only when `GEMINI_API_KEY` is configured. Other Groq errors do not trigger fallback.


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


**Latest recorded local verification:** 444 tests passed at the last full-suite verification before the final evaluation freeze.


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

## 13. Known Limitations

- **Dataset Coverage:** The restaurant and dish dataset does not guarantee an exact matching dish for every user request. Recommendations depend on the availability and accuracy of the stored data.

- **AI Provider Rate Limits:** Large prompts, extended conversations and multiple tool-calling rounds may exceed the Groq provider's token-per-minute quota, temporarily affecting AI responses and evaluation availability. Some token-limit errors may be returned as HTTP 413 and may not trigger the configured Gemini fallback.

- **Context Size:** Conversation history and tool outputs are managed to limit context growth. However, complex requests involving multiple tool interactions can still generate large AI requests.

- **Gemini Fallback Reliability:** Gemini fallback has encountered conversation-history ordering errors during some multi-turn tool interactions. Its behavior is therefore not considered fully reliable across all conversation scenarios.

- **Evaluation Heuristics:** Some evaluation language checks rely on regex-based heuristics and may not capture every variation in natural-language responses.

- **Evaluation Inconclusiveness:** Some scenarios remain inconclusive due to infrastructure failures, provider errors or insufficient evidence. These are not reported as successful outcomes.

- **AI API Cost Tracking:** Actual AI API usage costs are not available through the current evaluator.

- **Free-tier Hosting:** The backend is hosted on Render's free tier and may experience cold-start delays after periods of inactivity.

- **Third-party Dependencies:** AI-powered features depend on external model providers and hosting services. Their availability, rate limits, response times and service policies may affect application performance.

These limitations reflect the current dataset, evaluation methodology, deployment configuration and external service dependencies.


