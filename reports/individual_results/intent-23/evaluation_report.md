# Twiggy Genie Evaluation — 2026-12-27

Model: openai/gpt-oss-120b

## Methodology

One fresh evaluator user and conversation per scenario; cart/orders read through authenticated API; tool evidence read with SELECT-only SQLAlchemy session.

One independent user and conversation were used per scenario. No order placement or confirmation was attempted.
Scenario limit: none (all scenarios)
Scenario IDs: 23
Scenarios selected: 1
Scenarios evaluated: 1

## Metrics

- Behavioral passes / failures / inconclusives: 1 / 0 / 0
- Total inconclusives (behavioral / infrastructure): 0 (0 / 0)
- Application errors / evaluator setup errors: 0 / 0
- Success rate: 100.0% (1/1 behaviorally evaluated scenarios; execution failures and inconclusives excluded)
- Guardrail violations: 0
- Average identifiable MCP tool calls: 3 (n=1)
- Average successful chat-request latency: 28.553154 seconds (n=2 requests)
- Average failure latency: None seconds (n=0)
- API cost: unavailable (application does not expose actual Groq usage)

## Scenario results

| ID | Execution | Behavioral | Turns | Successful chat total (s) | Successful chat requests | Failure latency (s) | MCP calls | Diagnostic |
|---:|---|---|---:|---:|---:|---:|---:|---|
| 23 | BEHAVIORAL_PASS | PASS | 2 | 57.106307 | 2 | n/a | 3 |    |

## Limitations

- Natural-language expectations use documented regex heuristics and are not semantic proof.
- Tool records with missing/invalid call correlation are reported as ambiguous.
- Groq API usage and cost are not exposed by the application and are unavailable.
- No order placement or confirmation endpoint is called.
