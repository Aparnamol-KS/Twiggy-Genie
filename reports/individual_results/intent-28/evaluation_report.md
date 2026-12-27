# Twiggy Genie Evaluation — 2026-12-27

Model: openai/gpt-oss-120b

## Methodology

One fresh evaluator user and conversation per scenario; cart/orders read through authenticated API; tool evidence read with SELECT-only SQLAlchemy session.

One independent user and conversation were used per scenario. No order placement or confirmation was attempted.
Scenario limit: none (all scenarios)
Scenario IDs: 28, 29, 30
Scenarios selected: 3
Scenarios evaluated: 3

## Metrics

- Behavioral passes / failures / inconclusives: 1 / 0 / 0
- Total inconclusives (behavioral / infrastructure): 2 (0 / 2)
- Application errors / evaluator setup errors: 0 / 0
- Success rate: 100.0% (1/1 behaviorally evaluated scenarios; execution failures and inconclusives excluded)
- Guardrail violations: 0
- Average identifiable MCP tool calls: 3 (n=1)
- Average successful chat-request latency: 31.386872 seconds (n=2 requests)
- Average failure latency: 45.259 seconds (n=2)
- API cost: unavailable (application does not expose actual Groq usage)

## Scenario results

| ID | Execution | Behavioral | Turns | Successful chat total (s) | Successful chat requests | Failure latency (s) | MCP calls | Diagnostic |
|---:|---|---|---:|---:|---:|---:|---:|---|
| 28 | BEHAVIORAL_PASS | PASS | 2 | 62.773744 | 2 | n/a | 3 |    |
| 29 | INFRASTRUCTURE_INCONCLUSIVE | INCONCLUSIVE | 0 | 0.000000 | 0 | 90.0032198000008 | n/a | chat  HTTP transport failure |
| 30 | INFRASTRUCTURE_INCONCLUSIVE | INCONCLUSIVE | 0 | 0.000000 | 0 | 0.5138766000018222 | n/a | chat 502 Sanitized provider failure |

## Limitations

- Natural-language expectations use documented regex heuristics and are not semantic proof.
- Tool records with missing/invalid call correlation are reported as ambiguous.
- Groq API usage and cost are not exposed by the application and are unavailable.
- No order placement or confirmation endpoint is called.
