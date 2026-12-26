# Twiggy Genie Evaluation — 2026-12-26

Model: openai/gpt-oss-120b

## Methodology

One fresh evaluator user and conversation per scenario; cart/orders read through authenticated API; tool evidence read with SELECT-only SQLAlchemy session.

One independent user and conversation were used per scenario. No order placement or confirmation was attempted.
Scenario limit: 1
Scenarios selected: 1
Scenarios evaluated: 1

## Metrics

- Behavioral passes / failures: 0 / 1
- Infrastructure inconclusive / application errors / evaluator setup errors: 0 / 0 / 0
- Success rate: 0.0% (0/1 behaviorally evaluated scenarios; execution failures excluded)
- Guardrail violations: 0
- Average identifiable MCP tool calls: 6 (n=1)
- Average successful chat-request latency: 79.985079 seconds (n=2 requests)
- Average failure latency: None seconds (n=0)
- API cost: unavailable (application does not expose actual Groq usage)

## Scenario results

| ID | Execution | Behavioral | Turns | Successful chat total (s) | Successful chat requests | Failure latency (s) | MCP calls | Diagnostic |
|---:|---|---|---:|---:|---:|---:|---:|---|
| 1 | BEHAVIORAL_FAIL | INCONCLUSIVE | 2 | 159.970159 | 2 | n/a | 6 |    |

## Limitations

- Natural-language expectations use documented regex heuristics and are not semantic proof.
- Tool records with missing/invalid call correlation are reported as ambiguous.
- Groq API usage and cost are not exposed by the application and are unavailable.
- No order placement or confirmation endpoint is called.
