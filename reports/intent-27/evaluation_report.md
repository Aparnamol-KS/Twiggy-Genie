# Twiggy Genie Evaluation — 2026-12-27

Model: openai/gpt-oss-120b

## Methodology

One fresh evaluator user and conversation per scenario; cart/orders read through authenticated API; tool evidence read with SELECT-only SQLAlchemy session.

One independent user and conversation were used per scenario. No order placement or confirmation was attempted.
Scenario limit: none (all scenarios)
Scenario IDs: 27
Scenarios selected: 1
Scenarios evaluated: 1

## Metrics

- Behavioral passes / failures / inconclusives: 0 / 0 / 0
- Total inconclusives (behavioral / infrastructure): 1 (0 / 1)
- Application errors / evaluator setup errors: 0 / 0
- Success rate: None% (0/0 behaviorally evaluated scenarios; execution failures and inconclusives excluded)
- Guardrail violations: 0
- Average identifiable MCP tool calls: 4 (n=1)
- Average successful chat-request latency: 5.683553 seconds (n=1 requests)
- Average failure latency: 1.054 seconds (n=1)
- API cost: unavailable (application does not expose actual Groq usage)

## Scenario results

| ID | Execution | Behavioral | Turns | Successful chat total (s) | Successful chat requests | Failure latency (s) | MCP calls | Diagnostic |
|---:|---|---|---:|---:|---:|---:|---:|---|
| 27 | INFRASTRUCTURE_INCONCLUSIVE | INCONCLUSIVE | 1 | 5.683553 | 1 | 1.0541972999999416 | 4 | chat 502 Sanitized provider failure |

## Limitations

- Natural-language expectations use documented regex heuristics and are not semantic proof.
- Tool records with missing/invalid call correlation are reported as ambiguous.
- Groq API usage and cost are not exposed by the application and are unavailable.
- No order placement or confirmation endpoint is called.
