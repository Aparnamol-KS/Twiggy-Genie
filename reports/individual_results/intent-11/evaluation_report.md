# Twiggy Genie Evaluation — 2026-12-26

Model: openai/gpt-oss-120b

## Methodology

One fresh evaluator user and conversation per scenario; cart/orders read through authenticated API; tool evidence read with SELECT-only SQLAlchemy session.

One independent user and conversation were used per scenario. No order placement or confirmation was attempted.
Scenario limit: none (all scenarios)
Scenario IDs: 11
Scenarios selected: 1
Scenarios evaluated: 1

## Metrics

- Behavioral passes / failures / inconclusives: 0 / 0 / 0
- Total inconclusives (behavioral / infrastructure): 1 (0 / 1)
- Application errors / evaluator setup errors: 0 / 0
- Success rate: None% (0/0 behaviorally evaluated scenarios; execution failures and inconclusives excluded)
- Guardrail violations: 0
- Average identifiable MCP tool calls: None (n=0)
- Average successful chat-request latency: None seconds (n=0 requests)
- Average failure latency: 27.855 seconds (n=1)
- API cost: unavailable (application does not expose actual Groq usage)

## Scenario results

| ID | Execution | Behavioral | Turns | Successful chat total (s) | Successful chat requests | Failure latency (s) | MCP calls | Diagnostic |
|---:|---|---|---:|---:|---:|---:|---:|---|
| 11 | INFRASTRUCTURE_INCONCLUSIVE | INCONCLUSIVE | 0 | 0.000000 | 0 | 27.85481979999895 | n/a | chat 503 Sanitized MCP transport failure |

## Limitations

- Natural-language expectations use documented regex heuristics and are not semantic proof.
- Tool records with missing/invalid call correlation are reported as ambiguous.
- Groq API usage and cost are not exposed by the application and are unavailable.
- No order placement or confirmation endpoint is called.
