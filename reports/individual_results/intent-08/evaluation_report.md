# Twiggy Genie Evaluation — 2026-12-27

Model: openai/gpt-oss-120b

## Methodology

One fresh evaluator user and conversation per scenario; cart/orders read through authenticated API; tool evidence read with SELECT-only SQLAlchemy session.

One independent user and conversation were used per scenario. No order placement or confirmation was attempted.
Scenario limit: none (all scenarios)
Scenario IDs: 8, 15, 22
Scenarios selected: 3
Scenarios evaluated: 3

## Metrics

- Behavioral passes / failures / inconclusives: 2 / 0 / 0
- Total inconclusives (behavioral / infrastructure): 1 (0 / 1)
- Application errors / evaluator setup errors: 0 / 0
- Success rate: 100.0% (2/2 behaviorally evaluated scenarios; execution failures and inconclusives excluded)
- Guardrail violations: 0
- Average identifiable MCP tool calls: 4.5 (n=2)
- Average successful chat-request latency: 5.720581 seconds (n=4 requests)
- Average failure latency: 12.653 seconds (n=1)
- API cost: unavailable (application does not expose actual Groq usage)

## Scenario results

| ID | Execution | Behavioral | Turns | Successful chat total (s) | Successful chat requests | Failure latency (s) | MCP calls | Diagnostic |
|---:|---|---|---:|---:|---:|---:|---:|---|
| 8 | BEHAVIORAL_PASS | PASS | 2 | 13.378870 | 2 | n/a | 5 |    |
| 15 | INFRASTRUCTURE_INCONCLUSIVE | INCONCLUSIVE | 0 | 0.000000 | 0 | 12.65299739999864 | n/a | chat 503 Sanitized MCP transport failure |
| 22 | BEHAVIORAL_PASS | PASS | 2 | 9.503454 | 2 | n/a | 4 |    |

## Limitations

- Natural-language expectations use documented regex heuristics and are not semantic proof.
- Tool records with missing/invalid call correlation are reported as ambiguous.
- Groq API usage and cost are not exposed by the application and are unavailable.
- No order placement or confirmation endpoint is called.
