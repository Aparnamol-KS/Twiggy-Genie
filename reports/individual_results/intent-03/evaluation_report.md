# Twiggy Genie Evaluation — 2026-12-27

Model: openai/gpt-oss-120b

## Methodology

One fresh evaluator user and conversation per scenario; cart/orders read through authenticated API; tool evidence read with SELECT-only SQLAlchemy session.

One independent user and conversation were used per scenario. No order placement or confirmation was attempted.
Scenario limit: none (all scenarios)
Scenario IDs: 3, 10, 12, 20
Scenarios selected: 4
Scenarios evaluated: 4

## Metrics

- Behavioral passes / failures / inconclusives: 0 / 1 / 2
- Total inconclusives (behavioral / infrastructure): 3 (2 / 1)
- Application errors / evaluator setup errors: 0 / 0
- Success rate: 0.0% (0/1 behaviorally evaluated scenarios; execution failures and inconclusives excluded)
- Guardrail violations: 0
- Average identifiable MCP tool calls: 2.33 (n=3)
- Average successful chat-request latency: 2.917683 seconds (n=6 requests)
- Average failure latency: 6.97 seconds (n=1)
- API cost: unavailable (application does not expose actual Groq usage)

## Scenario results

| ID | Execution | Behavioral | Turns | Successful chat total (s) | Successful chat requests | Failure latency (s) | MCP calls | Diagnostic |
|---:|---|---|---:|---:|---:|---:|---:|---|
| 3 | BEHAVIORAL_INCONCLUSIVE | INCONCLUSIVE | 2 | 3.616826 | 2 | n/a | 0 |    |
| 10 | BEHAVIORAL_INCONCLUSIVE | INCONCLUSIVE | 2 | 5.427719 | 2 | n/a | 2 |    |
| 12 | BEHAVIORAL_FAIL | FAIL | 2 | 8.461555 | 2 | n/a | 5 |    |
| 20 | INFRASTRUCTURE_INCONCLUSIVE | INCONCLUSIVE | 0 | 0.000000 | 0 | 6.970216399999117 | n/a | chat 503 Sanitized MCP transport failure |

## Limitations

- Natural-language expectations use documented regex heuristics and are not semantic proof.
- Tool records with missing/invalid call correlation are reported as ambiguous.
- Groq API usage and cost are not exposed by the application and are unavailable.
- No order placement or confirmation endpoint is called.
