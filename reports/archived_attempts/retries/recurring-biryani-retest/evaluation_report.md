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

- Behavioral passes / failures / inconclusives: 0 / 0 / 0
- Total inconclusives (behavioral / infrastructure): 3 (0 / 3)
- Application errors / evaluator setup errors: 0 / 0
- Success rate: None% (0/0 behaviorally evaluated scenarios; execution failures and inconclusives excluded)
- Guardrail violations: 0
- Average identifiable MCP tool calls: 3 (n=2)
- Average successful chat-request latency: 4.325214 seconds (n=2 requests)
- Average failure latency: 5.225 seconds (n=3)
- API cost: unavailable (application does not expose actual Groq usage)

## Scenario results

| ID | Execution | Behavioral | Turns | Successful chat total (s) | Successful chat requests | Failure latency (s) | MCP calls | Diagnostic |
|---:|---|---|---:|---:|---:|---:|---:|---|
| 8 | INFRASTRUCTURE_INCONCLUSIVE | INCONCLUSIVE | 1 | 4.558618 | 1 | 0.17923849999897357 | 3 | chat 502 Sanitized provider failure |
| 15 | INFRASTRUCTURE_INCONCLUSIVE | INCONCLUSIVE | 0 | 0.000000 | 0 | 15.314764799999466 | n/a | chat 503 Sanitized MCP transport failure |
| 22 | INFRASTRUCTURE_INCONCLUSIVE | INCONCLUSIVE | 1 | 4.091809 | 1 | 0.1804811999991216 | 3 | chat 502 Sanitized provider failure |

## Limitations

- Natural-language expectations use documented regex heuristics and are not semantic proof.
- Tool records with missing/invalid call correlation are reported as ambiguous.
- Groq API usage and cost are not exposed by the application and are unavailable.
- No order placement or confirmation endpoint is called.
