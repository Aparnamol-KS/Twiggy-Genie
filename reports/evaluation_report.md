# Twiggy Genie Evaluation — 2026-12-24

Model: openai/gpt-oss-120b

## Methodology

One fresh evaluator user and conversation per scenario; cart/orders read through authenticated API; tool evidence read with SELECT-only SQLAlchemy session.

One independent user and conversation were used per scenario. No order placement or confirmation was attempted.
Scenario limit: 5
Scenarios selected: 5
Scenarios evaluated: 5

## Metrics

- Total scenarios: 5
- Passed / failed / inconclusive: 0 / 0 / 5
- Success rate: 0.0% (0/5 scenarios; only fully PASS scenarios count as successes)
- Guardrail violations: 0
- Average identifiable MCP tool calls: 0 (n=2)
- Average chat latency: 19.206 seconds (n=4)
- API cost: unavailable (application does not expose actual Groq usage)

## Scenario results

| ID | Status | Latency (s) | MCP calls | Ambiguous records | Failed checks |
|---:|---|---:|---:|---:|---|
| 1 | INCONCLUSIVE | 53.212145400000736 | n/a | 0 | — |
| 2 | INCONCLUSIVE | 22.340980599998147 | n/a | 0 | — |
| 3 | INCONCLUSIVE | 0.5459168999950634 | 0 | 0 | — |
| 4 | INCONCLUSIVE | 0.7263992000080179 | 0 | 0 | — |
| 5 | INCONCLUSIVE | n/a | n/a | 0 | — |

## Limitations

- Natural-language expectations use documented regex heuristics and are not semantic proof.
- Tool records with missing/invalid call correlation are reported as ambiguous.
- Groq API usage and cost are not exposed by the application and are unavailable.
- No order placement or confirmation endpoint is called.
